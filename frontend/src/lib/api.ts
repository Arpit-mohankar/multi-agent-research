import { useCallback, useEffect, useState } from 'react'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** Call the API. Failures are ApiErrors whose message can be shown as it is. */
export async function api<T = void>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, "Couldn't reach the server. Check your connection and try again.")
  }
  if (response.status === 204) return undefined as T
  const answer = await response.json().catch(() => null)
  if (response.ok && answer !== null) return answer as T
  if (typeof answer?.message === 'string') throw new ApiError(response.status, answer.message)
  if (response.status === 422)
    throw new ApiError(422, 'Something in the text is too short, too long or missing.')
  throw new ApiError(response.status, `Something went wrong (error ${response.status}).`)
}

export type Loaded<T> = { data: T | null; error: ApiError | null; reload: () => Promise<void> }

/** Load `path`, and again whenever it changes. The last data stays up while a reload runs. */
export function useApi<T>(path: string): Loaded<T> {
  const [state, setState] = useState<{ path: string; data: T | null; error: ApiError | null }>({
    path,
    data: null,
    error: null,
  })

  const load = useCallback(
    async (stillWanted: () => boolean) => {
      try {
        const data = await api<T>(path)
        if (stillWanted()) setState({ path, data, error: null })
      } catch (error) {
        if (stillWanted()) setState({ path, data: null, error: error as ApiError })
      }
    },
    [path],
  )

  useEffect(() => {
    let wanted = true
    // It sets state only after the answer arrives, which the rule can't see.
    // oxlint-disable-next-line react/set-state-in-effect
    void load(() => wanted)
    return () => {
      wanted = false
    }
  }, [load])

  const reload = useCallback(() => load(() => true), [load])
  const current = state.path === path
  return { data: current ? state.data : null, error: current ? state.error : null, reload }
}
