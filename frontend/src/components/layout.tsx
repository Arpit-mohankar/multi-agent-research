import { ChevronDown } from 'lucide-react'
import { Link, Outlet, ScrollRestoration, useNavigate } from 'react-router'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { api } from '@/lib/api'
import { useSession } from '@/lib/session'

export function Layout() {
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-paper focus:p-3"
      >
        Skip to the content
      </a>
      <Header />
      <main id="main" className="flex-1">
        <Outlet />
      </main>
      <Footer />
      <ScrollRestoration />
    </div>
  )
}

function Header() {
  const { user, known, reload } = useSession()
  const navigate = useNavigate()
  const signOut = async () => {
    await api('/api/logout', 'POST').catch(() => {})
    await reload()
    navigate('/')
  }
  return (
    <header className="border-b border-ink print:hidden">
      <div className="page flex h-14 items-center gap-6">
        <Link to="/" className="mr-auto leading-tight font-bold tracking-tight">
          Multi Agent AI Research
        </Link>
        {user && (
          <>
            <Link to="/questions" className="hidden text-sm hover:underline sm:block">
              Your questions
            </Link>
            <DropdownMenu modal={false}>
              <DropdownMenuTrigger className="flex h-9 items-center gap-1.5 rounded-md text-sm font-semibold">
                <span className="max-w-32 truncate">{user.name || user.email}</span>
                <ChevronDown aria-hidden className="size-4" />
              </DropdownMenuTrigger>
              <DropdownMenuContent>
                <DropdownMenuItem asChild className="sm:hidden">
                  <Link to="/questions">Your questions</Link>
                </DropdownMenuItem>
                <DropdownMenuItem onSelect={() => void signOut()}>Sign out</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        )}
        {known && !user && (
          <Link to="/sign-in" className="text-sm font-semibold hover:underline">
            Sign in
          </Link>
        )}
      </div>
    </header>
  )
}

function Footer() {
  return (
    <footer className="mt-20 border-t border-rule text-sm text-soft print:hidden">
      <div className="page flex flex-wrap gap-x-6 gap-y-2 py-6">
        <p className="mr-auto max-w-prose">
          The agents can be wrong. Open the sources before you rely on an answer.
        </p>
        <Link to="/privacy" className="hover:underline">
          Privacy
        </Link>
        <Link to="/terms" className="hover:underline">
          Terms
        </Link>
      </div>
    </footer>
  )
}
