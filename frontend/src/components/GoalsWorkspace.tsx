import { useCallback, useEffect, useState, type FormEvent } from 'react'
import './GoalsWorkspace.css'
import { apiBaseUrl } from '../lib/api'

type GoalStatus = 'active' | 'completed' | 'paused'
type Goal = {
  id: string
  title: string
  description: string | null
  target_date: string | null
  status: GoalStatus
  created_at: string
  updated_at: string
}

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json() as { detail?: string }
      if (body.detail) message = body.detail
    } catch { /* Use the status based message for non-JSON errors. */ }
    throw new Error(message)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

function GoalsWorkspace({ accessToken }: { accessToken: string }) {
  const [goals, setGoals] = useState<Goal[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [targetDate, setTargetDate] = useState('')

  const loadGoals = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      setGoals(await request<Goal[]>('/goals', accessToken))
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : 'Could not load your goals.')
    } finally {
      setLoading(false)
    }
  }, [accessToken])

  useEffect(() => {
    let active = true
    void request<Goal[]>('/goals', accessToken)
      .then(data => { if (active) setGoals(data) })
      .catch(error => {
        if (active) setLoadError(error instanceof Error ? error.message : 'Could not load your goals.')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [accessToken])

  const resetForm = () => {
    setEditingId(null)
    setTitle('')
    setDescription('')
    setTargetDate('')
  }

  const beginEdit = (goal: Goal) => {
    setEditingId(goal.id)
    setTitle(goal.title)
    setDescription(goal.description ?? '')
    setTargetDate(goal.target_date ?? '')
    setNotice(null)
  }

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setSaving(true)
    setNotice(null)
    const payload = { title: title.trim(), description: description.trim() || null, target_date: targetDate || null }
    try {
      if (editingId) {
        const updated = await request<Goal>(`/goals/${editingId}`, accessToken, {
          method: 'PATCH', body: JSON.stringify(payload),
        })
        setGoals(current => current.map(goal => goal.id === editingId ? updated : goal))
        setNotice('Your learning goal has been updated.')
      } else {
        const created = await request<Goal>('/goals', accessToken, {
          method: 'POST', body: JSON.stringify(payload),
        })
        setGoals(current => [created, ...current])
        setNotice('Your new learning goal is ready.')
      }
      resetForm()
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not save your goal.')
    } finally {
      setSaving(false)
    }
  }

  const changeStatus = async (goal: Goal, status: GoalStatus) => {
    setNotice(null)
    try {
      const updated = await request<Goal>(`/goals/${goal.id}`, accessToken, {
        method: 'PATCH', body: JSON.stringify({ status }),
      })
      setGoals(current => current.map(item => item.id === goal.id ? updated : item))
      setNotice('Goal status updated.')
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not update the goal status.')
    }
  }

  const removeGoal = async (goal: Goal) => {
    if (!window.confirm(`Delete “${goal.title}”? This cannot be undone.`)) return
    setNotice(null)
    try {
      await request<void>(`/goals/${goal.id}`, accessToken, { method: 'DELETE' })
      setGoals(current => current.filter(item => item.id !== goal.id))
      if (editingId === goal.id) resetForm()
      setNotice('Learning goal deleted.')
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not delete the goal.')
    }
  }

  const activeCount = goals.filter(goal => goal.status === 'active').length

  return (
    <section className="goals-workspace" aria-labelledby="goals-heading">
      <div className="goals-heading-row">
        <div>
          <p className="eyebrow">YOUR LEARNING PATH</p>
          <h2 id="goals-heading">Learning goals</h2>
          <p className="goals-subtitle">Give your curiosity a direction, one goal at a time.</p>
        </div>
        <div className="goal-count"><strong>{activeCount}</strong><span>active {activeCount === 1 ? 'goal' : 'goals'}</span></div>
      </div>

      <div className="goals-layout">
        <form className="goal-form" onSubmit={submit}>
          <div className="form-heading">
            <span className="form-icon">{editingId ? '✎' : '+'}</span>
            <div><h3>{editingId ? 'Edit your goal' : 'Set a new goal'}</h3><p>Small steps add up to real progress.</p></div>
          </div>
          <label htmlFor="goal-title">Goal title</label>
          <input id="goal-title" required maxLength={200} value={title} onChange={event => setTitle(event.target.value)} placeholder="e.g. Learn the foundations of Python" />
          <label htmlFor="goal-description">A little more detail <span>Optional</span></label>
          <textarea id="goal-description" rows={3} value={description} onChange={event => setDescription(event.target.value)} placeholder="What would you like to understand or make?" />
          <label htmlFor="goal-date">Target date <span>Optional</span></label>
          <input id="goal-date" type="date" value={targetDate} onChange={event => setTargetDate(event.target.value)} />
          <div className="form-actions">
            {editingId && <button className="text-button" type="button" onClick={resetForm}>Cancel</button>}
            <button className="save-goal-button" type="submit" disabled={saving}>{saving ? 'Saving…' : editingId ? 'Save changes' : 'Create goal'}</button>
          </div>
        </form>

        <div className="goal-list" aria-live="polite">
          <div className="goal-list-heading"><h3>Your goals</h3><span>{goals.length} total</span></div>
          {notice && <p className="goal-notice" role="status">{notice}</p>}
          {loading ? <div className="goal-state"><span className="goal-spinner" />Loading your goals…</div>
            : loadError ? <div className="goal-state goal-error" role="alert"><p>{loadError}</p><button className="text-button" type="button" onClick={() => void loadGoals()}>Try again</button></div>
              : goals.length === 0 ? <div className="goal-state empty-goals"><span className="empty-symbol">✳</span><strong>Your path starts here.</strong><p>Create a learning goal and make time for what matters to you.</p></div>
                : <div className="goal-cards">{goals.map(goal => (
                  <article className={`goal-card status-${goal.status}`} key={goal.id}>
                    <div className="goal-card-top">
                      <span className={`goal-status-dot ${goal.status}`} />
                      <select aria-label={`Status for ${goal.title}`} value={goal.status} onChange={event => void changeStatus(goal, event.target.value as GoalStatus)}>
                        <option value="active">Active</option><option value="paused">Paused</option><option value="completed">Completed</option>
                      </select>
                      <button className="icon-button" type="button" aria-label={`Edit ${goal.title}`} onClick={() => beginEdit(goal)}>✎</button>
                      <button className="icon-button delete-button" type="button" aria-label={`Delete ${goal.title}`} onClick={() => void removeGoal(goal)}>×</button>
                    </div>
                    <h4>{goal.title}</h4>
                    {goal.description && <p className="goal-description">{goal.description}</p>}
                    <div className="goal-card-footer">
                      <span>{goal.target_date ? `Target ${new Date(`${goal.target_date}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}` : 'No target date'}</span>
                      <span>Added {new Date(goal.created_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</span>
                    </div>
                  </article>
                ))}</div>}
        </div>
      </div>
    </section>
  )
}

export default GoalsWorkspace
