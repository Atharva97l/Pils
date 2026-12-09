import { useState, type FormEvent } from 'react'
import { apiBaseUrl } from '../lib/api'
import './AssistantWorkspace.css'

type Source = { source_type: string; source_id: string; observed_at: string; label: string }
type AssistantResult = {
  answer: string
  generated_at: string
  provider: string
  model: string
  context_sources: Source[]
  context_metadata: { session_count: number; goal_count: number; character_count: number; omitted: string[] }
}

const examples = [
  'Create a study plan based on my current goals.',
  'What should I revise based on my recent learning?',
  'Explain a topic at my current experience level.',
  'Identify what I should focus on next.',
  'Create a revision strategy for my active goals.',
]

function AssistantWorkspace({ accessToken }: { accessToken: string }) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<AssistantResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setLoading(true); setError(null); setNotice(null); setAnswer(null)
    try {
      const response = await fetch(`${apiBaseUrl}/assistant/respond`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${accessToken}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: question.trim() }),
      })
      if (!response.ok) {
        let message = `Request failed (${response.status})`
        try { const body = await response.json() as { detail?: string }; if (body.detail) message = body.detail } catch { /* retain status */ }
        throw new Error(message)
      }
      setAnswer(await response.json() as AssistantResult)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'PILS could not answer right now.')
    } finally { setLoading(false) }
  }

  const copy = async () => {
    if (!answer) return
    try { await navigator.clipboard.writeText(answer.answer); setNotice('Response copied.') }
    catch { setNotice('Clipboard access is unavailable in this browser.') }
  }

  return <section className="assistant-workspace" aria-labelledby="assistant-heading">
    <div className="assistant-heading"><div><p className="eyebrow">THINK IT THROUGH WITH PILS</p><h2 id="assistant-heading">AI study assistant</h2><p>Ask a question and PILS will use the learning context you have saved.</p></div><span className="assistant-mark" aria-hidden="true">✳</span></div>
    <form className="assistant-form" onSubmit={submit}>
      <label htmlFor="assistant-question">What would you like help with?</label>
      <textarea id="assistant-question" required minLength={1} maxLength={4000} rows={4} value={question} onChange={event => setQuestion(event.target.value)} placeholder="Ask PILS to help you learn, plan, or review…" />
      <div className="assistant-form-footer"><span>{question.length}/4000</span><button type="submit" disabled={loading || !question.trim()}>{loading ? 'Thinking…' : 'Ask PILS'}</button></div>
    </form>
    <div className="assistant-examples"><p>Try asking</p><div>{examples.map(example => <button key={example} type="button" onClick={() => { setQuestion(example); setError(null) }}>{example}</button>)}</div></div>
    {loading && <div className="assistant-state" role="status"><span className="assistant-spinner" />PILS is reviewing your saved context and preparing an answer…</div>}
    {error && <div className="assistant-state assistant-error" role="alert">{error}</div>}
    {notice && <p className="assistant-notice" role="status">{notice}</p>}
    {answer && <article className="assistant-answer" aria-live="polite">
      <div className="assistant-answer-heading"><div><p className="eyebrow">YOUR STUDY RESPONSE</p><h3>PILS says</h3></div><button type="button" onClick={() => void copy()}>Copy response</button></div>
      <div className="assistant-answer-body">{answer.answer}</div>
      <div className="assistant-answer-meta"><span>{answer.provider} · {answer.model}</span><time dateTime={answer.generated_at}>{new Date(answer.generated_at).toLocaleString()}</time></div>
      <section className="assistant-context-used" aria-label="Context used"><h4>Context used</h4>{answer.context_sources.length ? <ul>{answer.context_sources.map(source => <li key={`${source.source_type}-${source.source_id}`}><span>{source.label}</span><small>{source.source_type.replaceAll('_', ' ')} · {new Date(source.observed_at).toLocaleDateString()}</small></li>)}</ul> : <p>No saved learner context was available for this answer.</p>}<p className="assistant-context-count">{answer.context_metadata.goal_count} goals · {answer.context_metadata.session_count} sessions · {answer.context_metadata.character_count.toLocaleString()} context characters{answer.context_metadata.omitted.length ? ` · bounded: ${answer.context_metadata.omitted.join(', ')}` : ''}</p></section>
    </article>}
  </section>
}

export default AssistantWorkspace
