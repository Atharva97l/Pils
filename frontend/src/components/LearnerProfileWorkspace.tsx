import { useCallback, useEffect, useState, type FormEvent } from 'react'
import './LearnerProfileWorkspace.css'
import { apiBaseUrl } from '../lib/api'

type ExperienceLevel = 'beginner' | 'intermediate' | 'advanced'
type ExplanationDepth = 'brief' | 'balanced' | 'detailed'
type LearningPace = 'relaxed' | 'steady' | 'intensive'
type ContentFormat = 'text' | 'video' | 'audio' | 'interactive' | 'examples'

type LearnerProfile = {
  user_id: string
  background: string | null
  experience_level: ExperienceLevel | null
  preferences: {
    explanation_depth: ExplanationDepth | null
    learning_pace: LearningPace | null
    content_formats: ContentFormat[]
  }
  created_at: string | null
  updated_at: string | null
}

type ProfileDraft = Omit<LearnerProfile, 'user_id' | 'created_at' | 'updated_at'>

const emptyProfile: ProfileDraft = {
  background: null,
  experience_level: null,
  preferences: { explanation_depth: null, learning_pace: null, content_formats: [] },
}

async function profileRequest<T>(path: string, token: string, init?: RequestInit): Promise<T> {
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
    } catch { /* Retain the HTTP status when the error is not JSON. */ }
    throw new Error(message)
  }
  return response.json() as Promise<T>
}

function LearnerProfileWorkspace({ accessToken }: { accessToken: string }) {
  const [profile, setProfile] = useState<ProfileDraft>(emptyProfile)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saveMessage, setSaveMessage] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const loadProfile = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const saved = await profileRequest<LearnerProfile>('/learner/profile', accessToken)
      setProfile({
        background: saved.background,
        experience_level: saved.experience_level,
        preferences: saved.preferences,
      })
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : 'Could not load your profile.')
    } finally {
      setLoading(false)
    }
  }, [accessToken])

  useEffect(() => {
    let active = true
    void profileRequest<LearnerProfile>('/learner/profile', accessToken)
      .then(saved => {
        if (active) {
          setProfile({
            background: saved.background,
            experience_level: saved.experience_level,
            preferences: saved.preferences,
          })
        }
      })
      .catch(error => {
        if (active) setLoadError(error instanceof Error ? error.message : 'Could not load your profile.')
      })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [accessToken])

  const updatePreference = <K extends keyof ProfileDraft['preferences']>(
    key: K,
    value: ProfileDraft['preferences'][K],
  ) => {
    setProfile(current => ({
      ...current,
      preferences: { ...current.preferences, [key]: value },
    }))
    setSaveMessage(null)
    setSaveError(null)
  }

  const toggleFormat = (format: ContentFormat) => {
    const selected = profile.preferences.content_formats
    updatePreference(
      'content_formats',
      selected.includes(format) ? selected.filter(item => item !== format) : [...selected, format],
    )
  }

  const saveProfile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setSaving(true)
    setSaveMessage(null)
    setSaveError(null)
    try {
      const saved = await profileRequest<LearnerProfile>('/learner/profile', accessToken, {
        method: 'PUT',
        body: JSON.stringify(profile),
      })
      setProfile({
        background: saved.background,
        experience_level: saved.experience_level,
        preferences: saved.preferences,
      })
      setSaveMessage('Your learner profile is saved.')
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : 'Could not save your profile.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="learner-profile" aria-labelledby="learner-profile-heading">
      <div className="learner-profile-heading">
        <div>
          <p className="eyebrow">A SPACE THAT FITS YOU</p>
          <h2 id="learner-profile-heading">Learner profile</h2>
          <p className="learner-profile-intro">Shape the way PILS explains, guides, and supports your learning.</p>
        </div>
        <span className="learner-profile-mark" aria-hidden="true">✳</span>
      </div>

      {loading ? (
        <div className="profile-state" role="status"><span className="profile-spinner" />Loading your profile…</div>
      ) : loadError ? (
        <div className="profile-state profile-load-error" role="alert">
          <span>{loadError}</span>
          <button className="profile-retry" type="button" onClick={() => void loadProfile()}>Try again</button>
        </div>
      ) : (
        <form className="profile-form" onSubmit={saveProfile}>
          <div className="profile-form-grid">
            <div className="profile-background-field">
              <label htmlFor="learner-background">Your background</label>
              <textarea
                id="learner-background"
                rows={5}
                maxLength={2000}
                value={profile.background ?? ''}
                onChange={event => {
                  setProfile(current => ({ ...current, background: event.target.value || null }))
                  setSaveMessage(null)
                  setSaveError(null)
                }}
                placeholder="Share a little about what you know or what you are working toward."
              />
              <span className="profile-field-hint">Optional · {profile.background?.length ?? 0}/2000</span>
            </div>

            <div className="profile-select-fields">
              <label htmlFor="learner-experience">Experience level</label>
              <select
                id="learner-experience"
                value={profile.experience_level ?? ''}
                onChange={event => {
                  setProfile(current => ({
                    ...current,
                    experience_level: (event.target.value || null) as ExperienceLevel | null,
                  }))
                  setSaveMessage(null)
                  setSaveError(null)
                }}
              >
                <option value="">Choose if you like</option>
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced</option>
              </select>

              <label htmlFor="explanation-depth">Explanation depth</label>
              <select
                id="explanation-depth"
                value={profile.preferences.explanation_depth ?? ''}
                onChange={event => updatePreference('explanation_depth', (event.target.value || null) as ExplanationDepth | null)}
              >
                <option value="">No preference</option>
                <option value="brief">Brief and focused</option>
                <option value="balanced">Balanced detail</option>
                <option value="detailed">Step by step</option>
              </select>

              <label htmlFor="learning-pace">Learning pace</label>
              <select
                id="learning-pace"
                value={profile.preferences.learning_pace ?? ''}
                onChange={event => updatePreference('learning_pace', (event.target.value || null) as LearningPace | null)}
              >
                <option value="">No preference</option>
                <option value="relaxed">Relaxed</option>
                <option value="steady">Steady</option>
                <option value="intensive">Intensive</option>
              </select>
            </div>
          </div>

          <fieldset className="profile-formats">
            <legend>Preferred content formats <span>Choose any that work for you</span></legend>
            <div className="format-options">
              {([
                ['text', 'Reading'],
                ['video', 'Video'],
                ['audio', 'Audio'],
                ['interactive', 'Interactive'],
                ['examples', 'Worked examples'],
              ] as const).map(([value, label]) => (
                <label className="format-option" key={value}>
                  <input
                    type="checkbox"
                    checked={profile.preferences.content_formats.includes(value)}
                    onChange={() => toggleFormat(value)}
                  />
                  <span className="format-check" aria-hidden="true" />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="profile-form-footer">
            <div aria-live="polite">
              {saveMessage && <span className="profile-save-success" role="status">{saveMessage}</span>}
              {saveError && <span className="profile-save-error" role="alert">{saveError}</span>}
            </div>
            <button className="profile-save-button" type="submit" disabled={saving}>
              {saving ? 'Saving…' : 'Save profile'}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

export default LearnerProfileWorkspace
