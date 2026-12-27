import { createContext, useContext, type ReactNode } from 'react'
import { useApi } from './api'
import type { Site, User } from './types'

type Session = {
  site: Site | null
  user: User | null
  /** False until we know whether someone is signed in. */
  known: boolean
  reload: () => Promise<void>
}

const SessionContext = createContext<Session>({
  site: null,
  user: null,
  known: false,
  reload: async () => {},
})

export function SessionProvider({ children }: { children: ReactNode }) {
  const site = useApi<Site>('/api/site')
  const me = useApi<User>('/api/me')
  const known = me.data !== null || me.error?.status === 401
  return (
    <SessionContext value={{ site: site.data, user: me.data, known, reload: me.reload }}>
      {children}
    </SessionContext>
  )
}

// oxlint-disable-next-line react/only-export-components
export const useSession = () => useContext(SessionContext)
