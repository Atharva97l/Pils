import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { apiBaseUrl } from '../lib/api'
import './LearningHistoryWorkspace.css'

type LearningSession = {
  id: string
  title: string
  started_at: string
  ended_at: string | null
  summary: string | null
  notes: string | null
  source: 'manual' | 'PILS'
  created_at: string
  updated_at: string
}
type SessionPage = { items: LearningSession[]; limit: number; offset: number; has_more: boolean }

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: { Authorization: `Bearer ${token}`, ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
  })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try { const body = await response.json() as { detail?: string }; if (body.detail) message = body.detail } catch { /* retain status message */ }
    throw new Error(message)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

const localDateTime = (value: string) => {
  const date = new Date(value)
  const offset = date.getTimezoneOffset() * 60000
  return new Date(date.getTime() - offset).toISOString().slice(0, 16)
}

function LearningHistoryWorkspace({ accessToken }: { accessToken: string }) {
  const [items, setItems] = useState<LearningSession[]>([])
  const [offset, setOffset] = useState(0)
  const [hasMore, setHasMore] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [viewing, setViewing] = useState<LearningSession | null>(null)
  const [title, setTitle] = useState('')
  const [startedAt, setStartedAt] = useState(localDateTime(new Date().toISOString()))
  const [summary, setSummary] = useState('')
  const [notes, setNotes] = useState('')

  const load = useCallback(async (nextOffset = 0) => {
    setLoading(true); setError(null)
    try {
      const page = await request<SessionPage>(`/learning/sessions?limit=20&offset=${nextOffset}`, accessToken)
      setItems(page.items); setOffset(page.offset); setHasMore(page.has_more)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not load learning history.') }
    finally { setLoading(false) }
  }, [accessToken])

  useEffect(() => {
    const timer = window.setTimeout(() => { void load() }, 0)
    return () => window.clearTimeout(timer)
  }, [load])

  const reset = () => {
    setEditingId(null); setTitle(''); setStartedAt(localDateTime(new Date().toISOString())); setSummary(''); setNotes('')
  }

  const edit = (item: LearningSession) => {
    setEditingId(item.id); setViewing(null); setTitle(item.title); setStartedAt(localDateTime(item.started_at))
    setSummary(item.summary ?? ''); setNotes(item.notes ?? ''); setNotice(null)
    document.getElementById('session-title')?.focus()
  }

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setSaving(true); setNotice(null); setError(null)
    const payload = { title: title.trim(), started_at: new Date(startedAt).toISOString(), summary: summary.trim() || null, notes: notes.trim() || null }
    try {
      if (editingId) {
        const updated = await request<LearningSession>(`/learning/sessions/${editingId}`, accessToken, { method: 'PATCH', body: JSON.stringify(payload) })
        setItems(current => current.map(item => item.id === editingId ? updated : item)); setNotice('Learning session updated.')
      } else {
        await request<LearningSession>('/learning/sessions', accessToken, { method: 'POST', body: JSON.stringify(payload) })
        setNotice('Learning session recorded.')
        await load(0)
      }
      reset()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not save this session.') }
    finally { setSaving(false) }
  }

  const remove = async (item: LearningSession) => {
    if (!window.confirm(`Delete “${item.title}”? This cannot be undone.`)) return
    setError(null); setNotice(null)
    try {
      await request<void>(`/learning/sessions/${item.id}`, accessToken, { method: 'DELETE' })
      setViewing(null); setNotice('Learning session deleted.'); await load(offset)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not delete this session.') }
  }

  return <section className="history-workspace" aria-labelledby="history-heading">
    <div className="history-heading"><div><p className="eyebrow">WHAT YOU HAVE EXPLORED</p><h2 id="history-heading">Learning history</h2><p>Keep a record of the ideas and skills you spend time with.</p></div><div className="history-count"><strong>{items.length}</strong><span>on this page</span></div></div>
    <div className="history-layout">
      <form className="history-form" onSubmit={submit}>
        <div className="history-form-heading"><span>{editingId ? '✎' : '+'}</span><div><h3>{editingId ? 'Edit session' : 'Record a session'}</h3><p>Log what you actually spent time learning.</p></div></div>
        <label htmlFor="session-title">Session title</label><input id="session-title" required maxLength={200} value={title} onChange={e => setTitle(e.target.value)} placeholder="e.g. Practiced Python functions" />
        <label htmlFor="session-start">Date and time</label><input id="session-start" type="datetime-local" required value={startedAt} onChange={e => setStartedAt(e.target.value)} />
        <label htmlFor="session-summary">Summary <span>Optional</span></label><textarea id="session-summary" rows={3} maxLength={4000} value={summary} onChange={e => setSummary(e.target.value)} placeholder="What did you cover?" />
        <label htmlFor="session-notes">Notes <span>Optional</span></label><textarea id="session-notes" rows={5} maxLength={20000} value={notes} onChange={e => setNotes(e.target.value)} placeholder="Key ideas, questions, or resources to revisit" />
        <div className="history-form-footer">{editingId && <button type="button" className="history-secondary" onClick={reset}>Cancel</button>}<button className="history-primary" disabled={saving}>{saving ? 'Saving…' : editingId ? 'Save changes' : 'Record session'}</button></div>
      </form>
      <div className="history-list" aria-live="polite">
        <div className="history-list-heading"><h3>Recent sessions</h3><button type="button" onClick={() => void load(offset)} disabled={loading}>Refresh</button></div>
        {notice && <p className="history-notice" role="status">{notice}</p>}{error && <p className="history-error" role="alert">{error}</p>}
        {loading ? <p className="history-state">Loading your learning history…</p> : items.length === 0 ? <div className="history-empty"><span>✳</span><strong>Your learning story starts here.</strong><p>Record a session after you study something new.</p></div> : <div className="session-cards">{items.map(item => <article className="session-card" key={item.id}>
          <div className="session-card-top"><time dateTime={item.started_at}>{new Date(item.started_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}</time><span>{item.source === 'manual' ? 'Learner recorded' : 'PILS recorded'}</span></div>
          <h4>{item.title}</h4>{item.summary && <p>{item.summary}</p>}
          <div className="session-actions"><button type="button" onClick={() => setViewing(item)}>View details</button><button type="button" onClick={() => edit(item)}>Edit</button><button type="button" onClick={() => void remove(item)}>Delete</button></div>
        </article>)}</div>}
        {!loading && (offset > 0 || hasMore) && <div className="history-pagination"><button type="button" disabled={offset === 0} onClick={() => void load(Math.max(0, offset - 20))}>Newer</button><span>Page {Math.floor(offset / 20) + 1}</span><button type="button" disabled={!hasMore} onClick={() => void load(offset + 20)}>Older</button></div>}
      </div>
    </div>
    {viewing && <div className="session-modal-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) setViewing(null) }}><section className="session-modal" role="dialog" aria-modal="true" aria-labelledby="session-modal-title"><button className="session-modal-close" type="button" aria-label="Close details" onClick={() => setViewing(null)}>×</button><p className="eyebrow">LEARNING SESSION</p><h3 id="session-modal-title">{viewing.title}</h3><time dateTime={viewing.started_at}>{new Date(viewing.started_at).toLocaleString()}</time>{viewing.summary && <><h4>Summary</h4><p>{viewing.summary}</p></>}{viewing.notes && <><h4>Notes</h4><p className="session-modal-notes">{viewing.notes}</p></>}<div className="session-actions"><button type="button" onClick={() => edit(viewing)}>Edit session</button><button type="button" onClick={() => void remove(viewing)}>Delete session</button></div></section></div>}
  </section>
}

export default LearningHistoryWorkspace
