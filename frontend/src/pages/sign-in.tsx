import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { Loading, Problem } from '@/components/states'
import { Button } from '@/components/ui/button'
import { api, type ApiError } from '@/lib/api'
import { localPath } from '@/lib/format'
import { useSession } from '@/lib/session'

type Google = {
  accounts: {
    id: {
      initialize: (options: {
        client_id: string
        callback: (answer: { credential: string }) => void
      }) => void
      renderButton: (place: HTMLElement, options: Record<string, unknown>) => void
    }
  }
}
declare global {
  interface Window {
    google?: Google
  }
}

const SCRIPT = 'https://accounts.google.com/gsi/client'

export function SignInPage() {
  const { site, user, known, reload } = useSession()
  const [params] = useSearchParams()
  const [error, setError] = useState('')

  if (user) return <Navigate to={localPath(params.get('next'))} replace />
  if (!site || !known) return <Loading />

  const signIn = async (path: string, body?: unknown) => {
    setError('')
    try {
      await api(path, 'POST', body)
      await reload()
    } catch (e) {
      setError((e as ApiError).message)
    }
  }

  return (
    <div className="page pt-10 lg:pt-16">
      <title>Sign in</title>
      <h1 className="text-[2rem] leading-tight font-bold tracking-tight">Sign in</h1>
      <p className="mt-3 max-w-prose">
        You need an account because every question costs us money. Your questions stay private
        unless you share a report.
      </p>
      <div className="mt-6 flex flex-col items-start gap-3">
        {site.google_client_id && (
          <GoogleButton
            clientId={site.google_client_id}
            onToken={(credential) => void signIn('/api/login', { credential })}
            onError={setError}
          />
        )}
        {site.dev_login && (
          <Button variant="outline" onClick={() => void signIn('/api/dev-login')}>
            Sign in as developer
          </Button>
        )}
        {!site.google_client_id && !site.dev_login && <p>Signing in is not set up yet.</p>}
      </div>
      <Problem>{error}</Problem>
      <p className="mt-6 max-w-prose text-sm text-soft">
        By signing in you agree to the{' '}
        <Link to="/terms" className="link">
          terms
        </Link>{' '}
        and the{' '}
        <Link to="/privacy" className="link">
          privacy policy
        </Link>
        .
      </p>
    </div>
  )
}

/** Google draws its own button. Its script is loaded only on this page. */
function GoogleButton({
  clientId,
  onToken,
  onError,
}: {
  clientId: string
  onToken: (credential: string) => void
  onError: (message: string) => void
}) {
  const place = useRef<HTMLDivElement>(null)
  const handlers = useRef({ onToken, onError })
  useEffect(() => {
    handlers.current = { onToken, onError }
  })

  useEffect(() => {
    const draw = () => {
      if (!window.google || !place.current) return
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: ({ credential }) => handlers.current.onToken(credential),
      })
      window.google.accounts.id.renderButton(place.current, { size: 'large', shape: 'rectangular' })
    }
    if (window.google) return draw()
    const script = document.createElement('script')
    script.src = SCRIPT
    script.async = true
    script.onload = draw
    script.onerror = () => {
      script.remove()
      handlers.current.onError("Google's sign-in button didn't load. Reload the page to try again.")
    }
    document.head.append(script)
    return () => {
      script.onload = null
    }
  }, [clientId])

  return <div ref={place} className="min-h-11" />
}
