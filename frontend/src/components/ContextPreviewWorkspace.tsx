import { useState } from 'react'
import { apiBaseUrl } from '../lib/api'
import './LearningHistoryWorkspace.css'

type Packet = {
  generated_at: string
  purpose: string | null
  profile: { background: string | null; experience_level: string | null; preferences: Record<string, unknown> } | null
  active_goals: { id: string; title: string; description: string | null; target_date: string | null; created_at: string; updated_at: string }[]
  recent_learning: { id: string; title: string; started_at: string; summary: string | null; notes: string | null; source: 'manual' | 'PILS' }[]
  sources: { source_type: string; source_id: string; observed_at: string }[]
  metadata: { session_count: number; goal_count: number; character_count: number; omitted: string[] }
}

function ContextPreviewWorkspace({ accessToken }: { accessToken: string }) {
  const [packet, setPacket] = useState<Packet | null>(null)
  const [purpose, setPurpose] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const generate = async () => {
    setLoading(true); setError(null); setNotice(null); setPacket(null)
    try {
      const response = await fetch(`${apiBaseUrl}/context/retrieve`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${accessToken}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ purpose: purpose.trim() || null, sections: ['profile', 'active_goals', 'recent_learning'], max_recent_sessions: 5 }),
      })
      if (!response.ok) {
        let message = `Request failed (${response.status})`
        try { const body = await response.json() as { detail?: string }; if (body.detail) message = body.detail } catch { /* keep status */ }
        throw new Error(message)
      }
      setPacket(await response.json() as Packet)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not generate learner context.')
    } finally { setLoading(false) }
  }

  const copy = async () => {
    if (!packet) return
    try { await navigator.clipboard.writeText(JSON.stringify(packet, null, 2)); setNotice('Context packet copied.') }
    catch { setNotice('Clipboard access is unavailable in this browser.') }
  }

  const preferenceLabels = packet?.profile?.preferences
    ? Object.entries(packet.profile.preferences).filter(([, value]) => value !== null && !(Array.isArray(value) && value.length === 0))
    : []

  return <section className="context-workspace" aria-labelledby="context-heading">
    <div className="context-heading"><div><p className="eyebrow">WHAT PILS CAN REMEMBER</p><h2 id="context-heading">Context preview</h2><p>Generate a small, source-linked snapshot of your saved learning information.</p></div><button className="context-generate" type="button" onClick={() => void generate()} disabled={loading}>{loading ? 'Generating…' : 'Generate Learner Context'}</button></div>
    <div className="context-purpose"><label htmlFor="context-purpose">What are you preparing for? <span>Optional</span></label><input id="context-purpose" maxLength={300} value={purpose} onChange={event => setPurpose(event.target.value)} placeholder="e.g. Plan a short review for my current goal" /></div>
    {notice && <p className="history-notice" role="status">{notice}</p>}
    {error && <p className="context-state error" role="alert">{error}</p>}
    {!packet && !error && <div className="context-state">Generate a packet to inspect the profile, active goals, and recent sessions currently saved for your account.</div>}
    {packet && <div className="context-results">
      <div className="context-generated">Generated {new Date(packet.generated_at).toLocaleString()}{packet.purpose ? ` · Purpose: ${packet.purpose}` : ''}</div>
      <div className="context-meta"><span>{packet.metadata.goal_count} active goals</span><span>{packet.metadata.session_count} recent sessions</span><span>{packet.metadata.character_count.toLocaleString()} characters</span></div>
      <article className="context-card"><h3>Learner profile</h3>{packet.profile ? <><p><strong>Experience:</strong> {packet.profile.experience_level ?? 'Not set'}</p><p><strong>Background:</strong> {packet.profile.background || 'No background saved yet.'}</p><p><strong>Preferences:</strong> {preferenceLabels.length ? preferenceLabels.map(([key, value]) => `${key.replaceAll('_', ' ')}: ${Array.isArray(value) ? value.join(', ') : String(value)}`).join(' · ') : 'No preferences selected.'}</p></> : <p>No profile has been saved yet.</p>}</article>
      <article className="context-card"><h3>Active learning goals</h3>{packet.active_goals.length ? <ul>{packet.active_goals.map(goal => <li key={goal.id}><span className="context-goal-title">{goal.title}</span>{goal.description && <> — {goal.description}</>}{goal.target_date && <> · target {new Date(`${goal.target_date}T00:00:00`).toLocaleDateString()}</>}</li>)}</ul> : <p>No active goals yet.</p>}</article>
      <article className="context-card"><h3>Recent learning</h3>{packet.recent_learning.length ? <ul>{packet.recent_learning.map(item => <li key={item.id}><span className="context-goal-title">{item.title}</span> · {new Date(item.started_at).toLocaleDateString()}{item.summary && <> — {item.summary}</>}{item.notes && <p>{item.notes}</p>}</li>)}</ul> : <p>No learning sessions yet.</p>}</article>
      <article className="context-card"><h3>Sources</h3>{packet.sources.length ? <div className="context-sources">{packet.sources.map(source => <span className="context-source" key={`${source.source_type}-${source.source_id}`}>{source.source_type.replaceAll('_', ' ')} · {source.source_id.slice(0, 8)} · {new Date(source.observed_at).toLocaleDateString()}</span>)}</div> : <p>No saved sources were selected.</p>}{packet.metadata.omitted.length > 0 && <p>Bounded or omitted content: {packet.metadata.omitted.join(', ')}</p>}</article>
      <details className="context-raw"><summary>Inspect serialized context packet</summary><button type="button" onClick={() => void copy()}>Copy JSON</button><pre>{JSON.stringify(packet, null, 2)}</pre></details>
    </div>}
  </section>
}

export default ContextPreviewWorkspace
