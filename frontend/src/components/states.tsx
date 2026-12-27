import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { Button } from '@/components/ui/button'
import type { ApiError } from '@/lib/api'

export function Loading() {
  return (
    <p role="status" className="page working py-16 text-soft">
      Loading
    </p>
  )
}

export function Message({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="page py-16">
      <title>{title}</title>
      <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
      <div className="mt-3 max-w-prose space-y-5">{children}</div>
    </div>
  )
}

export function NothingHere() {
  return (
    <Message title="Nothing here">
      <p>The address is wrong, or it belongs to someone else.</p>
      <Button asChild variant="outline">
        <Link to="/">Go to the home page</Link>
      </Button>
    </Message>
  )
}

export function LoadError({ error, retry }: { error: ApiError; retry: () => void }) {
  const here = useLocation()
  if (error.status === 401)
    return (
      <Message title="Sign in to see this">
        <p>Questions are private. If this one is yours, sign in to open it.</p>
        <Button asChild>
          <Link to={`/sign-in?next=${encodeURIComponent(here.pathname)}`}>Sign in</Link>
        </Button>
      </Message>
    )
  if (error.status === 404 || error.status === 422) return <NothingHere />
  return (
    <Message title="That didn't load">
      <p>{error.message}</p>
      <Button onClick={retry}>Try again</Button>
    </Message>
  )
}

export function Crashed() {
  return (
    <Message title="This page broke">
      <p>Reload it. If it happens again, the fault is on our side.</p>
    </Message>
  )
}

export function Problem({ children }: { children: string }) {
  return (
    <p role="alert" className="mt-3 font-semibold text-bad empty:hidden">
      {children}
    </p>
  )
}
