"""PILS Companion OAuth, MCP, ownership, and persistence integration tests."""

import asyncio
import base64
import hashlib
import secrets
import sys
import unittest
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import app.services.companion_oauth as companion_oauth  # noqa: E402
import app.mcp_server as mcp_module  # noqa: E402
from app.core.auth import get_current_user_id  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.connection import SessionLocal, engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.companion_oauth import CompanionOAuthToken  # noqa: E402
from app.models.learner_knowledge_observation import LearnerKnowledgeObservation  # noqa: E402
from app.models.learning_session import LearningSession  # noqa: E402
from app.schemas.companion import ProficiencyEstimate, SaveLearningSummaryInput  # noqa: E402


class CompanionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.connection = engine.connect()
        cls.outer_transaction = cls.connection.begin()
        cls.owner_id = cls.connection.scalar(select(Base.metadata.tables["auth.users"].c.id).limit(1))
        if cls.owner_id is None:
            cls.outer_transaction.rollback()
            cls.connection.close()
            raise unittest.SkipTest("No Supabase Auth user exists for the integration test")
        cls.other_id = uuid4()

        def transaction_session():
            return Session(bind=cls.connection, join_transaction_mode="create_savepoint")

        def test_db_dependency():
            session = transaction_session()
            try:
                yield session
            finally:
                session.close()

        cls._old_oauth_session_factory = companion_oauth.SessionLocal
        cls._old_mcp_session_factory = mcp_module.SessionLocal
        companion_oauth.SessionLocal = transaction_session
        mcp_module.SessionLocal = transaction_session
        cls.test_db_dependency = test_db_dependency
        app.dependency_overrides[get_current_user_id] = lambda: cls.owner_id
        app.dependency_overrides[get_db] = test_db_dependency
        cls.client = TestClient(app, base_url="http://localhost:8001")

    @classmethod
    def tearDownClass(cls) -> None:
        app.dependency_overrides.clear()
        companion_oauth.SessionLocal = cls._old_oauth_session_factory
        mcp_module.SessionLocal = cls._old_mcp_session_factory
        if cls.outer_transaction.is_active:
            cls.outer_transaction.rollback()
        cls.connection.close()

    def test_schema_rejects_unproven_mastery_and_malformed_capture(self) -> None:
        with self.assertRaises(ValueError):
            ProficiencyEstimate(
                topic="Linear algebra", estimated_level="proficient", confidence=0.9,
                evidence="The assistant explained eigenvectors", evidence_type="introduced_by_assistant",
            )
        with self.assertRaises(ValueError):
            SaveLearningSummaryInput.model_validate({
                "title": " ", "session_date": date.today(), "summary": "No title",
            })
        with self.assertRaises(ValueError):
            SaveLearningSummaryInput.model_validate({
                "title": "Bad capture", "session_date": date.today(), "summary": "OK", "user_id": str(self.owner_id),
            })

    def test_real_oauth_pkce_mcp_read_write_persistence_and_revoke(self) -> None:
        metadata = self.client.get("/.well-known/oauth-authorization-server")
        self.assertEqual(metadata.status_code, 200, metadata.text)
        metadata_json = metadata.json()
        self.assertIn("S256", metadata_json["code_challenge_methods_supported"])
        self.assertEqual(metadata_json["token_endpoint_auth_methods_supported"], ["none"])
        self.assertIn("offline_access", metadata_json["scopes_supported"])
        self.assertTrue(metadata_json["authorization_response_iss_parameter_supported"])
        resource = self.client.get("/.well-known/oauth-protected-resource/mcp")
        self.assertEqual(resource.status_code, 200, resource.text)
        unauthenticated_mcp = self.client.post("/mcp", json={})
        self.assertEqual(unauthenticated_mcp.status_code, 401)
        self.assertIn("resource_metadata=", unauthenticated_mcp.headers.get("www-authenticate", ""))
        self.assertIn("oauth-protected-resource/mcp", unauthenticated_mcp.headers.get("www-authenticate", ""))

        verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        redirect_uri = "https://chatgpt.com/connector/oauth/test"
        registration = self.client.post("/register", json={
            "client_name": "PILS Companion test client",
            "redirect_uris": [redirect_uri],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
            "scope": "pils:context:read pils:learning:write",
        })
        self.assertEqual(registration.status_code, 201, registration.text)
        client_id = registration.json()["client_id"]

        authorize = self.client.get("/authorize", params={
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "response_mode": "query",
            "state": "test-state",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "scope": "pils:context:read pils:learning:write",
            "resource": companion_oauth.mcp_endpoint(),
        }, follow_redirects=False)
        self.assertIn(authorize.status_code, {302, 303})
        pending = parse_qs(urlsplit(authorize.headers["location"]).query)["request_id"][0]
        details = self.client.get(f"/api/companion/oauth/requests/{pending}")
        self.assertEqual(details.status_code, 200, details.text)
        self.assertEqual(len([item for item in details.json()["permissions"] if item]), 2)

        approved = self.client.post("/api/companion/oauth/approve", json={"request_id": pending})
        self.assertEqual(approved.status_code, 200, approved.text)
        callback = urlsplit(approved.json()["redirect_url"])
        code = parse_qs(callback.query)["code"][0]
        self.assertEqual(parse_qs(callback.query)["state"], ["test-state"])
        self.assertEqual(parse_qs(callback.query)["iss"], [companion_oauth.oauth_issuer()])
        token_response = self.client.post("/token", data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
            "resource": companion_oauth.mcp_endpoint(),
        })
        self.assertEqual(token_response.status_code, 200, token_response.text)
        access_token = token_response.json()["access_token"]
        replayed_code = self.client.post("/token", data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
            "resource": companion_oauth.mcp_endpoint(),
        })
        self.assertEqual(replayed_code.status_code, 400)

        # Drive the actual registered MCP tools through the official Python SDK client.
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client

        validated = asyncio.run(companion_oauth.oauth_provider.load_access_token(access_token))
        self.assertIsNotNone(validated)

        async def use_mcp_client():
            import httpx2

            @asynccontextmanager
            async def test_streamable_transport():
                async with httpx2.AsyncClient(
                    transport=httpx2.ASGITransport(app=app),
                    base_url="http://localhost:8001",
                    headers={"Authorization": f"Bearer {access_token}"},
                ) as http_client:
                    async with streamable_http_client(
                        "http://localhost:8001/mcp", http_client=http_client
                    ) as streams:
                        yield streams

            async with mcp_module.server.session_manager.run():
                async with Client(test_streamable_transport()) as mcp_client:
                    tools = await mcp_client.list_tools()
                    self.assertEqual({tool.name for tool in tools.tools}, {"get_learner_context", "save_learning_summary"})
                    scopes = {
                        tool.name: tool.model_dump(mode="json", by_alias=True)["_meta"]["securitySchemes"][0]["scopes"]
                        for tool in tools.tools
                    }
                    self.assertEqual(scopes["get_learner_context"], ["pils:context:read"])
                    self.assertEqual(scopes["save_learning_summary"], ["pils:learning:write"])
                    context_result = await mcp_client.call_tool("get_learner_context", {
                        "purpose": "Check my current learning context",
                        "max_recent_sessions": 4,
                    })
                    self.assertFalse(context_result.is_error)
                    saved = await mcp_client.call_tool("save_learning_summary", {
                        "title": "Temporary MCP integration test",
                        "session_date": date.today().isoformat(),
                        "summary": "Reviewed derivatives and independently solved a chain rule example.",
                        "topics_studied": ["Derivatives", "Chain rule"],
                        "concepts_introduced": ["Chain rule"],
                        "concepts_demonstrated": ["Chain rule"],
                        "problems_attempted": ["Differentiate a composite function"],
                        "problems_solved": ["Applied the chain rule independently"],
                        "difficulty_areas": ["Choosing the inner function"],
                        "misconceptions": [],
                        "open_questions": ["When does the product rule apply instead?"],
                        "recommended_next_steps": ["Practice mixed differentiation problems"],
                        "proficiency_estimates": [{
                            "topic": "Chain rule", "estimated_level": "developing", "confidence": 0.8,
                            "evidence": "Learner independently differentiated a composite function.",
                            "evidence_type": "learner_solved_independently",
                        }],
                        "idempotency_key": "mcp-test-key-20261209",
                    })
                    self.assertFalse(saved.is_error)
                    duplicate = await mcp_client.call_tool("save_learning_summary", {
                        "title": "Temporary MCP integration test",
                        "session_date": date.today().isoformat(),
                        "summary": "Reviewed derivatives and independently solved a chain rule example.",
                        "topics_studied": ["Derivatives", "Chain rule"],
                        "concepts_introduced": ["Chain rule"],
                        "concepts_demonstrated": ["Chain rule"],
                        "problems_attempted": ["Differentiate a composite function"],
                        "problems_solved": ["Applied the chain rule independently"],
                        "difficulty_areas": ["Choosing the inner function"],
                        "misconceptions": [],
                        "open_questions": ["When does the product rule apply instead?"],
                        "recommended_next_steps": ["Practice mixed differentiation problems"],
                        "proficiency_estimates": [{
                            "topic": "Chain rule", "estimated_level": "developing", "confidence": 0.8,
                            "evidence": "Learner independently differentiated a composite function.",
                            "evidence_type": "learner_solved_independently",
                        }],
                        "idempotency_key": "mcp-test-key-20261209",
                    })
                    self.assertFalse(duplicate.is_error)
                    self.assertTrue(duplicate.structured_content["duplicate"])
                    self.assertEqual(
                        duplicate.structured_content["session_id"],
                        saved.structured_content["session_id"],
                    )
                    spoofed = await mcp_client.call_tool("save_learning_summary", {
                        "title": "Must be rejected", "session_date": date.today().isoformat(),
                        "summary": "Try to select another user", "user_id": str(self.other_id),
                    })
                    self.assertTrue(spoofed.is_error)
                    updated_context = await mcp_client.call_tool("get_learner_context", {
                        "purpose": "Check the saved topic and its evidence",
                        "context_sections": ["knowledge_observations"],
                        "max_recent_sessions": 0,
                    })
                    self.assertFalse(updated_context.is_error)
                    self.assertTrue(any(
                        observation["topic"] == "Chain rule"
                        for observation in updated_context.structured_content["knowledge_observations"]
                    ))
                    session_context = await mcp_client.call_tool("get_learner_context", {
                        "purpose": "Check saved recommended topics",
                        "context_sections": ["recent_learning"],
                        "max_recent_sessions": 5,
                    })
                    self.assertTrue(any(
                        "Practice mixed differentiation problems" in session["recommended_next_steps"]
                        for session in session_context.structured_content["recent_learning"]
                    ))
                    return saved

        result = asyncio.run(use_mcp_client())
        self.assertTrue(result.content)

        verification_session = Session(bind=self.connection, join_transaction_mode="create_savepoint")
        sessions = list(verification_session.scalars(select(LearningSession).where(
            LearningSession.user_id == self.owner_id,
            LearningSession.source == "chatgpt",
            LearningSession.title == "Temporary MCP integration test",
        )))
        self.assertEqual(len(sessions), 1)
        observations = list(verification_session.scalars(select(LearnerKnowledgeObservation).where(
            LearnerKnowledgeObservation.user_id == self.owner_id,
            LearnerKnowledgeObservation.source_session_id == sessions[0].id,
        )))
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0].source, "chatgpt")
        self.assertEqual(observations[0].evidence_type, "learner_solved_independently")
        verification_session.close()

        app.dependency_overrides.pop(get_current_user_id, None)
        self.assertEqual(self.client.get("/api/companion/status").status_code, 401)
        app.dependency_overrides[get_current_user_id] = lambda: self.owner_id

        status = self.client.get("/api/companion/status")
        self.assertEqual(status.status_code, 200, status.text)
        self.assertGreaterEqual(status.json()["learning_summaries_saved"], 1)
        self.assertEqual(status.json()["authentication_status"], "connected")
        app.dependency_overrides[get_current_user_id] = lambda: self.other_id
        other_status = self.client.get("/api/companion/status")
        self.assertEqual(other_status.status_code, 200)
        self.assertEqual(other_status.json()["authentication_status"], "not_connected")
        self.assertEqual(other_status.json()["learning_summaries_saved"], 0)
        app.dependency_overrides[get_current_user_id] = lambda: self.owner_id
        refreshed = self.client.post("/token", data={
            "grant_type": "refresh_token",
            "client_id": client_id,
            "refresh_token": token_response.json()["refresh_token"],
            "resource": companion_oauth.mcp_endpoint(),
        })
        self.assertEqual(refreshed.status_code, 200, refreshed.text)
        self.assertIsNone(asyncio.run(companion_oauth.oauth_provider.load_access_token(access_token)))
        refreshed_access = refreshed.json()["access_token"]
        self.assertIsNotNone(asyncio.run(companion_oauth.oauth_provider.load_access_token(refreshed_access)))
        self.client.delete("/api/companion/connection")
        self.assertIsNone(asyncio.run(companion_oauth.oauth_provider.load_access_token(refreshed_access)))


if __name__ == "__main__":
    unittest.main()
