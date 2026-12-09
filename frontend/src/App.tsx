import { useEffect, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import './App.css'
import { supabase, supabaseConfigured } from './lib/supabase'
import { apiBaseUrl } from './lib/api'
import GoalsWorkspace from './components/GoalsWorkspace'
import LearnerProfileWorkspace from './components/LearnerProfileWorkspace'
import LearningHistoryWorkspace from './components/LearningHistoryWorkspace'
import ContextPreviewWorkspace from './components/ContextPreviewWorkspace'
import AssistantWorkspace from './components/AssistantWorkspace'
import CompanionWorkspace from './components/CompanionWorkspace'
import CompanionAuthorization from './components/CompanionAuthorization'

type HealthState = 'checking' | 'online' | 'offline'
type WorkspaceTab = 'profile' | 'goals' | 'history' | 'context' | 'assistant' | 'companion'

const appName = import.meta.env.VITE_APP_NAME || 'PILS'

function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [authLoading, setAuthLoading] = useState(supabaseConfigured)
  const [working, setWorking] = useState(false)
  const [authError, setAuthError] = useState<string | null>(null)
  const [apiState, setApiState] = useState<HealthState>('checking')
  const [databaseState, setDatabaseState] = useState<HealthState>('checking')
  const [workspaceTab, setWorkspaceTab] = useState<WorkspaceTab>('goals')

  useEffect(() => {
    const client = supabase
    if (!client) return

    let active = true
    const { data: { subscription } } = client.auth.onAuthStateChange((_event, nextSession) => {
      if (active) setSession(nextSession)
    })

    const initializeAuth = async () => {
      const callbackUrl = new URL(window.location.href)
      const code = callbackUrl.searchParams.get('code')
      const returnToCandidate = callbackUrl.searchParams.get('returnTo')
      const returnTo = returnToCandidate?.startsWith('/') && !returnToCandidate.startsWith('//')
        ? returnToCandidate
        : null
      const callbackError = callbackUrl.searchParams.get('error_description')
        ?? callbackUrl.searchParams.get('error')
      const isCallback = callbackUrl.pathname === '/auth/callback'

      if (isCallback) window.history.replaceState({}, document.title, '/')

      if (callbackError) {
        if (active) {
          setAuthError(callbackError)
          setAuthLoading(false)
        }
        return
      }

      if (code) {
        const { data, error } = await client.auth.exchangeCodeForSession(code)
        if (active) {
          if (error) setAuthError(error.message)
          else setSession(data.session)
          setAuthLoading(false)
          if (!error && returnTo) window.location.replace(returnTo)
        }
        return
      }

      const { data, error } = await client.auth.getSession()
      if (active) {
        if (error) setAuthError(error.message)
        setSession(data.session)
        setAuthLoading(false)
      }
    }

    void initializeAuth().catch((error: unknown) => {
      if (!active) return
      setAuthError(error instanceof Error ? error.message : 'Could not restore your session.')
      setAuthLoading(false)
    })

    return () => {
      active = false
      subscription.unsubscribe()
    }
  }, [])

  useEffect(() => {
    const checkServices = async () => {
      try {
        const [apiResponse, dbResponse] = await Promise.all([
          fetch(`${apiBaseUrl}/health`),
          fetch(`${apiBaseUrl}/health/db`),
        ])
        setApiState(apiResponse.ok ? 'online' : 'offline')
        setDatabaseState(dbResponse.ok ? 'online' : 'offline')
      } catch {
        setApiState('offline')
        setDatabaseState('offline')
      }
    }
    void checkServices()
  }, [])

  const signInWithGoogle = async () => {
    if (!supabase) return
    setWorking(true)
    setAuthError(null)
    const { error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: {
        redirectTo: `${window.location.origin}/auth/callback?returnTo=${encodeURIComponent(`${window.location.pathname}${window.location.search}`)}`,
      },
    })
    if (error) {
      setAuthError(error.message)
      setWorking(false)
    }
  }

  const signOut = async () => {
    if (!supabase) return
    setWorking(true)
    setAuthError(null)
    const { error } = await supabase.auth.signOut()
    if (error) setAuthError(error.message)
    setWorking(false)
  }

  const metadata = session?.user.user_metadata ?? {}
  const name = String(metadata.full_name ?? metadata.name ?? session?.user.email ?? 'Learner')
  const avatar = typeof metadata.avatar_url === 'string' ? metadata.avatar_url : null

  if (window.location.pathname === '/companion/authorize') {
    return <CompanionAuthorization
      accessToken={session?.access_token ?? null}
      authLoading={authLoading}
      onSignIn={signInWithGoogle}
    />
  }

  return (
    <main className="workspace">
      <header className="topbar">
        <a className="brand" href="/" aria-label="PILS home">
          <span className="brand-mark">P</span>
          <span>{appName}</span>
        </a>
        <div className="topbar-label"><span className="live-dot" /> Personal learning workspace</div>
        {session ? (
          <button className="profile-button" type="button" onClick={signOut} title="Sign out">
            {name.slice(0, 1).toUpperCase()}
          </button>
        ) : <span className="profile-placeholder" aria-hidden="true" />}
      </header>

      <section className="welcome">
        <p className="eyebrow">YOUR KNOWLEDGE, IN MOTION</p>
        <h1>{session ? <>Welcome back, <span>{name.split(' ')[0]}.</span></> : <>Make room to <span>learn.</span></>}</h1>
        <p className="intro">A personal space to turn curiosity into lasting understanding.</p>

        {authLoading ? (
          <div className="auth-message" role="status">Restoring your session…</div>
        ) : session ? (
          <div className="signed-in-card">
            {avatar ? <img className="avatar" src={avatar} alt="" referrerPolicy="no-referrer" /> : <div className="avatar avatar-fallback">{name.slice(0, 1).toUpperCase()}</div>}
            <div className="profile-copy">
              <strong>{name}</strong>
              <span>{session.user.email}</span>
            </div>
            <button className="secondary-button" type="button" onClick={signOut} disabled={working}>
              {working ? 'Signing out…' : 'Sign out'}
            </button>
          </div>
        ) : (
          <>
            <button className="start-button" type="button" onClick={signInWithGoogle} disabled={!supabaseConfigured || working}>
              <GoogleMark />
              {working ? 'Connecting to Google…' : 'Continue with Google'}
            </button>
            {!supabaseConfigured && <p className="coming-soon">Add VITE_SUPABASE_PUBLISHABLE_KEY to frontend/.env.local to enable sign-in.</p>}
          </>
        )}

        {authError && <p className="auth-error" role="alert">{authError}</p>}
      </section>

      <section className="status-panel" aria-label="Application status">
        <div>
          <p className="eyebrow">SYSTEM STATUS</p>
          <h2>Your workspace is {apiState === 'online' ? 'ready' : apiState === 'offline' ? 'waiting' : 'connecting'}.</h2>
          <p className="status-copy">Service checks update automatically when this page opens.</p>
        </div>
        <div className="status-list">
          <StatusItem label="PILS API" state={apiState} />
          <StatusItem label="Learning database" state={databaseState} />
        </div>
      </section>

      {session && !authLoading && <nav className="workspace-nav" aria-label="Learning workspace">
        {([['profile', 'Learner profile'], ['goals', 'Learning goals'], ['history', 'Learning history'], ['context', 'Context preview'], ['assistant', 'AI assistant'], ['companion', 'Integrations']] as const).map(([tab, label]) =>
          <button key={tab} type="button" className={workspaceTab === tab ? 'active' : ''} aria-current={workspaceTab === tab ? 'page' : undefined} onClick={() => setWorkspaceTab(tab)}>{label}</button>)}
      </nav>}
      {session && !authLoading && workspaceTab === 'profile' && <LearnerProfileWorkspace accessToken={session.access_token} />}
      {session && !authLoading && workspaceTab === 'goals' && <GoalsWorkspace accessToken={session.access_token} />}
      {session && !authLoading && workspaceTab === 'history' && <LearningHistoryWorkspace accessToken={session.access_token} />}
      {session && !authLoading && workspaceTab === 'context' && <ContextPreviewWorkspace accessToken={session.access_token} />}
      {session && !authLoading && workspaceTab === 'assistant' && <AssistantWorkspace accessToken={session.access_token} />}
      {session && !authLoading && workspaceTab === 'companion' && <CompanionWorkspace accessToken={session.access_token} />}

      <footer><span>Built for the way you learn.</span><span>{appName} <b>·</b> 0.1.0</span></footer>
    </main>
  )
}

function GoogleMark() {
  return <span className="google-mark" aria-hidden="true">G</span>
}

function StatusItem({ label, state }: { label: string; state: HealthState }) {
  const labelByState = { checking: 'Checking', online: 'Connected', offline: 'Unavailable' }
  return (
    <div className="status-item">
      <span className={`status-indicator ${state}`} />
      <span className="status-label">{label}</span>
      <span className="status-value">{labelByState[state]}</span>
    </div>
  )
}

export default App
