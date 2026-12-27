import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import {
  FakeEvents,
  followUp,
  nothing,
  open,
  problem,
  question,
  report,
  serve,
  signedOut,
  site,
  step,
} from '@/test/helpers'

test('live steps connect again after an error page, where the browser gives up', async () => {
  vi.stubGlobal('EventSource', FakeEvents)
  let status: 'running' | 'failed' = 'running'
  serve({ 'GET /api/questions/q1': () => question({ status, problem: 'It was restarted.' }) })
  open('/questions/q1')
  await screen.findByText('Finding evidence', { selector: 'mark' })
  const first = FakeEvents.last
  first.readyState = FakeEvents.CLOSED
  act(() => first.send('error'))
  await waitFor(() => expect(FakeEvents.last).not.toBe(first), { timeout: 4000 })
  status = 'failed'
  act(() => FakeEvents.last.send('end', { status }))
  await screen.findByText(/It was restarted/)
})

test('live steps appear once, and the report follows when they end', async () => {
  vi.stubGlobal('EventSource', FakeEvents)
  let status: 'running' | 'done' = 'running'
  serve({ 'GET /api/questions/q1': () => question({ status }) })
  open('/questions/q1')
  await screen.findByText('Finding evidence', { selector: 'mark' })
  const events = FakeEvents.last
  expect(events.url).toBe('/api/questions/q1/events')
  const read = step(1, 'Research agent 1', 'Read 5 pages, kept 2 quotes, rejected 0')
  act(() => {
    events.send('step', read)
    events.send('step', read)
  })
  expect(screen.getAllByText(read.text)).toHaveLength(1)
  expect(screen.getByText('First verdict', { selector: 'mark' })).toBeInTheDocument()
  act(() => events.send('error'))
  expect(screen.getByText('The connection was lost. Trying again.')).toBeInTheDocument()
  act(() => events.send('open'))
  expect(screen.queryByText('The connection was lost. Trying again.')).toBeNull()
  status = 'done'
  act(() => events.send('end'))
  expect(events.close).toHaveBeenCalled() // at once, or the browser would connect again
  await screen.findByText('It is mostly true.')
})

test('the report shows the verdicts and both sides, and a number opens its quote', async () => {
  serve({ 'GET /api/questions/q1': question() })
  open('/questions/q1')
  await screen.findByText('It is mostly true.')
  expect(screen.getByText('Mixed')).toBeInTheDocument()
  expect(screen.getByText('Holds up')).toBeInTheDocument()
  const support = screen.getByRole('region', { name: 'For claim 1' })
  expect(within(support).getByText('quote one')).toBeInTheDocument()
  expect(
    within(screen.getByRole('region', { name: 'Against claim 1' })).getByText('quote two'),
  ).toBeInTheDocument()
  expect(screen.getByText('Nothing was found that speaks against it.')).toBeInTheDocument()
  await userEvent.click(screen.getAllByRole('button', { name: 'Evidence 2: data.gov.in' })[0])
  const box = await screen.findByRole('dialog')
  expect(within(box).getByText('quote two')).toBeInTheDocument()
  expect(within(box).getByRole('link')).toHaveAttribute('rel', 'noopener')
})

test.each([
  ['They agree [1, 2].', 'They agree.12'],
  ['They agree, [1], [2]. More follows.', 'They agree.12 More follows.'],
  ['One says so [1], but not all.', 'One says so,1 but not all.'],
  ['A number that is not in the evidence [9].', 'A number that is not in the evidence.'],
])('references in the text "%s" become links', async (reason, shown) => {
  const verdicts = [{ ...report.judgement!.verdicts[0], reason }]
  const changed = { ...report, judgement: { ...report.judgement!, verdicts } }
  serve({ 'GET /api/questions/q1': question({ report: changed }) })
  open('/questions/q1')
  await screen.findByText('It is mostly true.')
  const text = document.querySelector('#claim-1 p')!.textContent!.replaceAll('\u2060', '')
  expect(text).toBe(shown)
})

test('a table row is shown with its column names', async () => {
  const row = {
    ...report.evidence[0],
    table_heading: '|Year|Potholes|Distraction|',
    quote: '|2026|100|1,51,526|',
  }
  serve({ 'GET /api/questions/q1': question({ report: { ...report, evidence: [row] } }) })
  open('/questions/q1')
  await screen.findByText('Table columns: Year · Potholes · Distraction')
  expect(screen.getByText('2026 · 100 · 1,51,526')).toBeInTheDocument()
})

test('what is missing is said, not hidden', async () => {
  const cut = {
    ...report,
    judgement: { ...report.judgement!, conclusion: '' },
    notes: ['Stopped at the time limit, so the evidence is incomplete.'],
  }
  serve({ 'GET /api/questions/q1': question({ report: cut }) })
  open('/questions/q1')
  await screen.findByText(/Stopped at the time limit/)
  expect(screen.getByText(/conclusion is left out/)).toBeInTheDocument()
})

test.each([
  ['refused', 'This is private.', "This can't be researched"],
  ['failed', 'The server was restarted.', 'This stopped before it was finished'],
  ['expired', '', 'This plan has expired'],
] as const)('a %s question says why', async (status, why, title) => {
  serve({ 'GET /api/questions/q1': question({ status, problem: why }) })
  open('/questions/q1')
  await screen.findByText(title)
  if (why) expect(screen.getByText(why)).toBeInTheDocument()
})

test('share a report and copy the link', async () => {
  let is_shared = false
  const calls = serve({
    'GET /api/questions/q1': () => question({ is_shared }),
    'PUT /api/questions/q1/share': () => {
      is_shared = true
      return nothing()
    },
  })
  open('/questions/q1')
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Share' }))
  await user.click(screen.getByRole('switch'))
  await user.click(await screen.findByRole('button', { name: 'Copy the link' }))
  await screen.findByText('Copied')
  expect(await navigator.clipboard.readText()).toBe(`${window.location.origin}/shared/q1`)
  expect(calls.find((c) => c.key.startsWith('PUT'))?.body).toEqual({ shared: true })
})

test('a shared report has nothing only its owner may do', async () => {
  serve({
    'GET /api/me': signedOut,
    'GET /api/shared/q1': { id: 'q1', text: 'Is it true?', created_at: '2026-12-27', report },
  })
  open('/shared/q1')
  await screen.findByText('It is mostly true.')
  expect(screen.getByText('Children')).toBeInTheDocument()
  for (const name of ['Share', 'Ask', 'Save as PDF'])
    expect(screen.queryByRole('button', { name })).toBeNull()
  expect(screen.queryByText('Dig deeper into this')).toBeNull()
  expect(screen.queryByText('Ask about this report')).toBeNull()
})

test('ask a follow-up and see its answer when it is ready', async () => {
  let rows: ReturnType<typeof followUp>[] = []
  const calls = serve({
    'GET /api/questions/q1': () => question({ follow_ups: rows, follow_ups_left: 5 - rows.length }),
    'POST /api/questions/q1/follow-ups': () => {
      rows = [followUp({ status: 'running', report: null })]
      return { id: 'f1' }
    },
  })
  open('/questions/q1')
  const user = userEvent.setup()
  await user.type(
    await screen.findByLabelText(/The answer comes from the evidence/),
    'And in 2024?',
  )
  await user.click(screen.getByRole('button', { name: 'Ask' }))
  await screen.findByText('Looking for the answer')
  expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled()
  expect(screen.getByText('4 follow-ups left')).toBeInTheDocument()
  rows = [followUp()]
  await screen.findByText('It fell.', {}, { timeout: 3000 })
  expect(screen.getByText('Answered from the evidence of this report.')).toBeInTheDocument()
  expect(calls.find((c) => c.key.startsWith('POST'))?.body).toEqual({ text: 'And in 2024?' })
  const asked = calls.length
  await new Promise((done) => setTimeout(done, 1700))
  expect(calls).toHaveLength(asked) // it stopped asking
})

test('no form when all follow-ups are used', async () => {
  serve({ 'GET /api/questions/q1': question({ follow_ups_left: 0 }) })
  open('/questions/q1')
  await screen.findByText('You have asked all follow-ups for this report.')
  expect(screen.queryByRole('button', { name: 'Ask' })).toBeNull()
})

test('the audit page shows what was kept, rejected and removed, and why', async () => {
  serve({
    'GET /api/questions/q1': question({ follow_ups: [followUp()] }),
    'GET /api/questions/q1/steps': [
      step(1, 'Research agent 1', 'Read 5 pages', {
        kept: [{ quote: 'quote one', url: 'https://data.gov.in/x', supports: true, score: 4 }],
        rejected: [{ quote: 'made up', reason: 'not on the page' }],
      }),
      step(2, 'Sentence check', 'Kept 1', {
        removed: [{ sentence: 'Too much.', reason: 'too certain' }],
      }),
      { ...step(3, 'Skeptic agent 1', 'Read 5 pages'), follow_up_id: 'f1' },
    ],
  })
  open('/questions/q1/steps')
  await screen.findByText('4 web searches, 9 AI calls, 33 s of work, $0.0067')
  expect(screen.getByRole('region', { name: 'The claims' })).toHaveTextContent(
    'Claim 1Claim AMixed',
  )
  expect(screen.getByText('Research agent, claim 1:')).toBeInTheDocument()
  expect(screen.getByText('Skeptic agent:')).toBeInTheDocument() // a follow-up has one claim only
  expect(screen.getByText('Rejected, not on the page')).toBeInTheDocument()
  expect(screen.getByText('Removed, too certain')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Follow-up: And in 2024?' })).toBeInTheDocument()
})

test('history, and pages that are private, missing or broken', async () => {
  serve({
    'GET /api/questions': [question(), question({ id: 'q2', text: 'Deeper?', parent_id: 'q1' })],
  })
  const router = open('/questions')
  await screen.findByText('Digs deeper into: Is it true?')
  await act(() => router.navigate('/questions/unknown'))
  await screen.findByText('Nothing here')
  serve({ 'GET /api/questions/q1': problem(401, 'Please sign in.') })
  await act(() => router.navigate('/questions/q1'))
  expect(await screen.findByRole('link', { name: 'Sign in' })).toHaveAttribute(
    'href',
    '/sign-in?next=%2Fquestions%2Fq1',
  )
  serve({ 'GET /api/shared/q1': new Response('<html>', { status: 502 }) })
  await act(() => router.navigate('/shared/q1'))
  await screen.findByText('Something went wrong (error 502).')
})

test('the privacy page names LangSmith only when it is used', async () => {
  serve({})
  const router = open('/privacy')
  await screen.findAllByText('help@example.org')
  expect(screen.queryByText('LangSmith')).toBeNull()
  router.dispose()
  serve({ 'GET /api/site': { ...site, tracing: true } })
  open('/privacy')
  await waitFor(() => expect(screen.getByText('LangSmith')).toBeInTheDocument())
})
