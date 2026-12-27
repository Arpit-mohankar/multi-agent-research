import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import { SessionProvider } from '@/lib/session'
import type { Evidence, Question, Report, Site, Step } from '@/lib/types'
import { routes } from '@/routes'

/** Answers fetch from a table of "METHOD /path". A function is called for each request. */
export function serve(answers: Record<string, unknown>) {
  const calls: { key: string; body: unknown }[] = []
  const table: Record<string, unknown> = {
    'GET /api/site': site,
    'GET /api/me': signedIn,
    ...answers,
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string, init?: RequestInit) => {
      const key = `${init?.method ?? 'GET'} ${path}`
      calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined })
      const found = table[key]
      const answer = typeof found === 'function' ? found() : found
      if (answer instanceof Response) return answer.clone()
      return answer === undefined
        ? problem(404, 'There is no such question.')
        : Response.json(answer)
    }),
  )
  return calls
}

export const problem = (status: number, message: string) =>
  Response.json({ code: 'x', message }, { status })
export const nothing = () => new Response(null, { status: 204 })
export const signedOut = () => problem(401, 'Please sign in.')

export function open(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <SessionProvider>
      <RouterProvider router={router} />
    </SessionProvider>,
  )
  return router
}

/** Stands in for the browser's EventSource; the test sends the events. */
export class FakeEvents extends EventTarget {
  static CLOSED = 2
  static all: FakeEvents[] = []
  static get last() {
    return FakeEvents.all[FakeEvents.all.length - 1]
  }
  url: string
  readyState = 1
  close = vi.fn()
  constructor(url: string) {
    super()
    this.url = url
    FakeEvents.all.push(this)
  }
  send(type: string, data: object = {}) {
    this.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(data) }))
  }
}

export const site: Site = {
  google_client_id: '',
  dev_login: true,
  contact_email: 'help@example.org',
  tracing: false,
  questions_per_user: 5,
  examples: [],
}

export const signedIn = { name: 'Asha', email: 'asha@example.org', questions_left: 3 }

const claim = (name: string) => ({
  text: `Claim ${name}`,
  search_for: `for ${name}`,
  search_against: `against ${name}`,
})

export const plan = {
  question: 'Is it true?',
  kind: 'open' as const,
  findings: [claim('A'), claim('B')],
  left_out: [{ ...claim('C'), topic: 'Children' }],
}

const evidence = (finding: number, supports: boolean, quote: string): Evidence => ({
  finding,
  supports,
  point: `Shows ${quote}`,
  quote,
  url: 'https://www.data.gov.in/x',
  title: `Page with ${quote}`,
  published: '2025-03-01',
  score: 4,
})

export const report: Report = {
  question: 'Is it true?',
  plan,
  answer: [{ text: 'Fraud leads.', evidence: [1, 2] }],
  details: { '0': [{ text: 'It rose in 2023.', evidence: [1] }] },
  judgement: {
    conclusion: 'It is mostly true.',
    confidence: 'medium',
    verdicts: [
      { finding: 0, verdict: 'mixed', confidence: 'high', reason: 'Sources disagree [1, 2].' },
      { finding: 1, verdict: 'holds_up', confidence: 'low', reason: 'One source says so [3].' },
    ],
  },
  evidence: [
    evidence(0, true, 'quote one'),
    evidence(0, false, 'quote two'),
    evidence(1, true, 'quote three'),
  ],
  would_change: 'Newer figures.',
  notes: [],
}

const used = { searches: 4, ai_calls: 9, seconds: 33.4, cost_usd: '0.00671' }

export function question(changes: Partial<Question> = {}): Question {
  return {
    id: 'q1',
    text: 'Is it true?',
    status: 'done',
    parent_id: null,
    created_at: '2026-12-27T10:00:00Z',
    problem: '',
    plan,
    report: changes.status && changes.status !== 'done' ? null : report,
    used,
    follow_ups: [],
    follow_ups_left: 5,
    is_shared: false,
    ...changes,
  }
}

export function followUp(changes: object = {}) {
  return {
    id: 'f1',
    text: 'And in 2024?',
    status: 'done' as const,
    problem: '',
    report: { ...report, judgement: null, answer: [{ text: 'It fell.', evidence: [2] }] },
    used: { ...used, searches: 0 },
    created_at: '2026-12-27T10:05:00Z',
    ...changes,
  }
}

export const step = (
  id: number,
  who: string,
  text: string,
  details: Step['details'] = {},
): Step => ({
  id,
  follow_up_id: null,
  seconds: id,
  who,
  text,
  details,
})
