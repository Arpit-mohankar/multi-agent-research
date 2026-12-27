import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import {
  FakeEvents,
  nothing,
  open,
  plan,
  problem,
  question,
  serve,
  signedIn,
  signedOut,
  site,
} from '@/test/helpers'

const LONG = 'Is creatine safe for adults?'

test('ask a question and go to its page', async () => {
  vi.stubGlobal('EventSource', FakeEvents)
  const calls = serve({
    'POST /api/questions': { id: 'q1' },
    'GET /api/questions/q1': question({ status: 'planning' }),
  })
  const router = open('/')
  const user = userEvent.setup()
  await screen.findByText(/3 questions left/)
  await user.type(screen.getByLabelText('Your question'), 'short')
  await user.click(screen.getByRole('button', { name: 'Make a plan' }))
  expect(screen.getByRole('alert')).toHaveTextContent('at least 10 characters')
  await user.clear(screen.getByLabelText('Your question'))
  await user.type(screen.getByLabelText('Your question'), LONG)
  await user.click(screen.getByRole('button', { name: 'Make a plan' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/questions/q1'))
  expect(calls.filter((c) => c.key === 'POST /api/questions')).toEqual([
    { key: 'POST /api/questions', body: { text: LONG, parent_id: null } },
  ])
})

test('a question typed before signing in is still there afterwards', async () => {
  let me: unknown = signedOut
  serve({
    'GET /api/me': () => (typeof me === 'function' ? me() : me),
    'POST /api/dev-login': () => {
      me = signedIn
      return nothing()
    },
  })
  open('/')
  const user = userEvent.setup()
  const button = await screen.findByRole('button', { name: 'Sign in and make a plan' })
  await user.type(screen.getByLabelText('Your question'), LONG)
  await user.click(button)
  await user.click(await screen.findByRole('button', { name: 'Sign in as developer' }))
  await screen.findByRole('button', { name: 'Make a plan' })
  expect(screen.getByLabelText('Your question')).toHaveValue(LONG)
})

test('signing in never leaves the site', async () => {
  serve({})
  const router = open('/sign-in?next=//evil.example')
  await waitFor(() => expect(router.state.location.pathname).toBe('/'))
})

test('the developer button is only there when the server offers it', async () => {
  serve({ 'GET /api/me': signedOut, 'GET /api/site': { ...site, dev_login: false } })
  open('/sign-in')
  await screen.findByText('Signing in is not set up yet.')
  expect(screen.queryByText('Sign in as developer')).toBeNull()
})

test('nobody can ask without questions left, and a refusal is shown', async () => {
  serve({ 'GET /api/me': { ...signedIn, questions_left: 0 } })
  open('/')
  await screen.findByText('You have used all your questions.')
  expect(screen.getByRole('button', { name: 'Make a plan' })).toBeDisabled()
})

test('what the server refuses is shown and the text stays', async () => {
  serve({ 'POST /api/questions': problem(429, 'The site is busy. Please try again in an hour.') })
  open(`/?${new URLSearchParams({ about: 'q0', question: LONG })}`)
  await userEvent.click(await screen.findByRole('button', { name: 'Make a plan' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('The site is busy')
  expect(screen.getByLabelText('Your next question')).toHaveValue(LONG)
})

test('dig deeper links the new question to the first', async () => {
  const calls = serve({ 'POST /api/questions': problem(500, 'x') })
  open(`/?${new URLSearchParams({ about: 'q0', question: LONG })}`)
  await userEvent.click(await screen.findByRole('button', { name: 'Make a plan' }))
  expect(calls.find((c) => c.key === 'POST /api/questions')?.body).toEqual({
    text: LONG,
    parent_id: 'q0',
  })
})

function waiting() {
  vi.stubGlobal('EventSource', FakeEvents)
  let status: 'waiting' | 'running' | 'cancelled' = 'waiting'
  return serve({
    'GET /api/questions/q1': () => question({ status }),
    'POST /api/questions/q1/approve': () => {
      status = 'running'
      return {}
    },
    'POST /api/questions/q1/cancel': () => {
      status = 'cancelled'
      return nothing()
    },
  })
}
const APPROVE = 'POST /api/questions/q1/approve'

test('an unchanged plan is approved as it is', async () => {
  const calls = waiting()
  open('/questions/q1')
  await userEvent.click(await screen.findByRole('button', { name: 'Start research' }))
  await screen.findByText('Finding evidence', { selector: 'mark' })
  expect(calls.filter((c) => c.key === APPROVE)).toEqual([{ key: APPROVE, body: undefined }])
})

test('edit, swap and remove, then start with that plan', async () => {
  const calls = waiting()
  open('/questions/q1')
  const user = userEvent.setup()
  const first = await screen.findByLabelText('Claim 1')
  await user.clear(first)
  await user.click(screen.getByRole('button', { name: 'Start research' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Write a full statement')
  await user.type(first, 'My own claim')
  await user.click(screen.getAllByRole('button', { name: 'Swap' })[1])
  await user.click(await screen.findByRole('menuitem', { name: 'Children' }))
  expect(screen.getByLabelText('Claim 2')).toHaveValue('Claim C')
  await user.click(screen.getAllByRole('button', { name: 'Remove' })[1])
  expect(screen.queryByRole('button', { name: 'Remove' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Start research' }))
  await screen.findByText('Finding evidence', { selector: 'mark' })
  const body = calls.find((c) => c.key === APPROVE)!.body as typeof plan
  expect(body.findings).toEqual([{ ...plan.findings[0], text: 'My own claim' }])
  expect(body.left_out.map((t) => t.topic)).toEqual(['Claim B', 'Claim C'])
})

test('cancel a plan', async () => {
  const calls = waiting()
  open('/questions/q1')
  await screen.findByText(/A cancelled plan still counts/)
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  await screen.findByText('You cancelled this question')
  expect(calls.some((c) => c.key === APPROVE)).toBe(false)
  const again = within(screen.getByRole('main')).getByRole('link', {
    name: 'Change it and ask again',
  })
  expect(again).toHaveAttribute('href', '/?question=Is+it+true%3F')
})
