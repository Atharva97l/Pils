import { useCallback, useEffect, useState } from 'react'
import { apiBaseUrl } from '../lib/api'
import './CompanionWorkspace.css'

type CompanionStatus = {
  server_status: 'available'
  mcp_endpoint: string
  transport: 'streamable-http'
  authentication: 'oauth-2.1'
  authentication_status: 'connected' | 'not_connected'
  last_successful_tool_request: string | null
  learning_summaries_saved: number
  revocable: boolean
}

function errorText(body: unknown, fallback: string) {
  if (body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string') return body.detail
  return fallback
}

export default function CompanionWorkspace({ accessToken }: { accessToken: string }) {
  const [status, setStatus] = useState<CompanionStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const loadStatus = useCallback(async () => {
    await Promise.resolve()
    setLoading(true)
    setError(null)
    try {
      const response = await fetch(`${apiBaseUrl}/companion/status`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      })
      const body = await response.json()
      if (!response.ok) throw new Error(errorText(body, 'Could not load PILS Companion status.'))
      setStatus(body as CompanionStatus)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not connect to the PILS API.')
    } finally {
      setLoading(false)
    }
  }, [accessToken])

  useEffect(() => {
    const timer = window.setTimeout(() => { void loadStatus() }, 0)
    return () => window.clearTimeout(timer)
  }, [loadStatus])

  const revoke = async () => {
    setWorking(true)
    setError(null)
    setNotice(null)
    try {
      const response = await fetch(`${apiBaseUrl}/companion/connection`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${accessToken}` },
      })
      if (!response.ok) {
        const body = await response.json().catch(() => null)
        throw new Error(errorText(body, 'Could not revoke the ChatGPT connection.'))
      }
      setNotice('PILS Companion access has been revoked. ChatGPT will need to reconnect.')
      await loadStatus()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not revoke the ChatGPT connection.')
    } finally {
      setWorking(false)
    }
  }

  const copyEndpoint = async () => {
    if (!status) return
    setError(null)
    try {
      await navigator.clipboard.writeText(status.mcp_endpoint)
      setNotice('MCP endpoint copied. Paste it into ChatGPT custom MCP settings.')
    } catch {
      setError('The browser could not copy the endpoint. Select and copy the URL above.')
    }
  }

  return (
    <section className="companion-workspace" aria-labelledby="companion-heading">
      <header className="companion-heading">
        <div>
          <p className="eyebrow">SETTINGS · INTEGRATIONS</p>
          <h2 id="companion-heading">PILS Companion</h2>
          <p>Give ChatGPT a permissioned connection to your learning context. You decide when it saves a study session.</p>
        </div>
        <span className={`companion-state ${status?.authentication_status === 'connected' ? 'connected' : ''}`}>
          <i />{loading ? 'Checking' : status?.authentication_status === 'connected' ? 'Connected' : 'Not connected'}
        </span>
      </header>

      {error && <p className="companion-alert error" role="alert">{error}</p>}
      {notice && <p className="companion-alert success" role="status">{notice}</p>}

      {loading ? <p className="companion-loading" role="status">Loading integration status…</p> : status && <>
        <div className="companion-stats">
          <article><span>MCP server</span><strong>{status.server_status === 'available' ? 'Available · Streamable HTTP' : 'Unavailable'}</strong></article>
          <article><span>Sign in</span><strong>OAuth 2.1 · per-user</strong></article>
          <article><span>Learning summaries</span><strong>{status.learning_summaries_saved}</strong></article>
          <article><span>Last tool request</span><strong>{status.last_successful_tool_request ? new Date(status.last_successful_tool_request).toLocaleString() : 'No requests yet'}</strong></article>
        </div>

        <div className="companion-endpoint">
          <label htmlFor="companion-endpoint">Connection endpoint</label>
          <code id="companion-endpoint">{status.mcp_endpoint}</code>
          <button className="companion-copy" type="button" onClick={() => void copyEndpoint()}>Copy endpoint</button>
        </div>

        <div className="companion-instructions">
          <h3>Connect from ChatGPT</h3>
          <ol>
            <li>In ChatGPT on the web, open <strong>Settings → Apps</strong> and add a custom MCP server.</li>
            <li>Paste the endpoint above. It must be reachable over HTTPS, or through a ChatGPT supported Secure MCP Tunnel.</li>
            <li>Choose OAuth when prompted, sign in to PILS, and approve the requested read and learning-save permissions.</li>
          </ol>
          <p>Custom MCP connections depend on your ChatGPT plan and workspace permissions. PILS will show “Connected” only after OAuth completes and a tool request succeeds.</p>
        </div>

        {status.authentication_status === 'connected' && <button className="companion-revoke" type="button" onClick={() => void revoke()} disabled={working}>
          {working ? 'Revoking…' : 'Revoke ChatGPT access'}
        </button>}
      </>}
    </section>
  )
}
