import { useEffect, useState } from 'react'
import { apiBaseUrl } from '../lib/api'
import './CompanionWorkspace.css'

type RequestDetails = { client_name: string; scopes: string[]; permissions: (string | null)[] }

function responseError(body: unknown) {
  if (body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string') return body.detail
  return 'Could not complete PILS Companion authorization.'
}

export default function CompanionAuthorization({
  accessToken,
  authLoading,
  onSignIn,
}: {
  accessToken: string | null
  authLoading: boolean
  onSignIn: () => void
}) {
  const requestId = new URLSearchParams(window.location.search).get('request_id')
  const [details, setDetails] = useState<RequestDetails | null>(null)
  const [loading, setLoading] = useState(Boolean(accessToken && requestId))
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<string | null>(() => requestId ? null : 'This authorization link is missing its request ID. Restart the ChatGPT connection.')

  useEffect(() => {
    if (!accessToken || !requestId) return
    let active = true
    void fetch(`${apiBaseUrl}/companion/oauth/requests/${encodeURIComponent(requestId)}`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    }).then(async response => {
      const body = await response.json()
      if (!response.ok) throw new Error(responseError(body))
      if (active) setDetails(body as RequestDetails)
    }).catch(reason => {
      if (active) setError(reason instanceof Error ? reason.message : 'Could not load the permission request.')
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [accessToken, requestId])

  const authorize = async () => {
    if (!accessToken || !requestId) return
    setWorking(true)
    setError(null)
    try {
      const response = await fetch(`${apiBaseUrl}/companion/oauth/approve`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${accessToken}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ request_id: requestId }),
      })
      const body = await response.json()
      if (!response.ok || typeof body.redirect_url !== 'string') throw new Error(responseError(body))
      window.location.assign(body.redirect_url)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not approve this connection.')
      setWorking(false)
    }
  }

  const deny = () => {
    if (!requestId) return
    window.location.assign(`${apiBaseUrl}/companion/oauth/deny?request_id=${encodeURIComponent(requestId)}`)
  }

  return (
    <main className="companion-auth-shell">
      <section className="companion-auth-card">
        <span className="brand-mark">P</span>
        <p className="eyebrow">SECURE CONNECTION</p>
        <h1>Connect PILS Companion</h1>
        {authLoading ? <p role="status">Restoring your PILS session…</p> : !accessToken ? <>
          <p>Sign in to PILS to review and approve this ChatGPT connection.</p>
          <p className="companion-auth-hint">Return here after Google sign in to finish connecting.</p>
          <button className="companion-approve" type="button" onClick={onSignIn}>Continue with Google</button>
        </> : loading ? <p role="status">Loading permission request…</p> : details ? <>
          <p><strong>{details.client_name}</strong> is requesting access to your PILS account.</p>
          <ul className="companion-permissions">{details.permissions.filter((item): item is string => Boolean(item)).map(item => <li key={item}>{item}</li>)}</ul>
          <p className="companion-auth-hint">Access is tied to your PILS account, can be revoked in Settings → Integrations, and does not give ChatGPT access to your password or Supabase credentials.</p>
          <div className="companion-auth-actions">
            <button className="companion-approve" type="button" onClick={() => void authorize()} disabled={working}>{working ? 'Connecting…' : 'Approve connection'}</button>
            <button className="companion-deny" type="button" onClick={deny} disabled={working}>Deny</button>
          </div>
        </> : <p role="alert">{error ?? 'Could not load this request.'}</p>}
        {error && details && <p className="companion-alert error" role="alert">{error}</p>}
      </section>
    </main>
  )
}
