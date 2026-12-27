import { expect, test } from 'vitest'
import { plan, step } from '@/test/helpers'
import { localPath, readableQuote, safeUrl, seconds } from './format'
import { removeFinding, swap } from './plan'
import { STAGES, stageOf } from './progress'

test('signing in only sends you back to a page of this site', () => {
  expect(localPath('/questions/1?a=b')).toBe('/questions/1?a=b')
  for (const bad of [
    'https://evil.example',
    '//evil.example',
    '/\\evil.example',
    'javascript:x',
    '',
    null,
  ])
    expect(localPath(bad)).toBe('/')
})

test('only web addresses become links', () => {
  expect(safeUrl('https://data.gov.in')).toBe('https://data.gov.in')
  expect(safeUrl('javascript:alert(1)')).toBeUndefined()
})

test('a table row is shown as cells', () => {
  expect(readableQuote('| Kerala | 3295 |')).toBe('Kerala · 3295')
  expect(readableQuote('a | b')).toBe('a | b')
})

test('times', () => {
  expect(seconds(33.4)).toBe('33 s')
  expect(seconds(75)).toBe('1 min 15 s')
})

test('swapping keeps the number of claims and can be undone', () => {
  const swapped = swap(plan, 1, 0)
  expect(swapped.findings.map((f) => f.text)).toEqual(['Claim A', 'Claim C'])
  expect(swapped.findings[1]).not.toHaveProperty('topic')
  expect(swapped.left_out.map((t) => t.topic)).toEqual(['Claim B'])
  expect(swap(swapped, 1, 0).findings).toEqual(plan.findings)
})

test('a removed claim is listed as left out', () => {
  const smaller = removeFinding(plan, 0)
  expect(smaller.findings.map((f) => f.text)).toEqual(['Claim B'])
  expect(smaller.left_out.map((t) => t.topic)).toEqual(['Children', 'Claim A'])
})

test('the stage follows the steps, with and without a second look', () => {
  const verdicts = { verdicts: [] }
  const seen = (steps: ReturnType<typeof step>[]) => STAGES[stageOf(steps)]
  const start = [step(1, 'Lead agent', 'Suggested'), step(2, 'Research agent 1', 'Searched: x')]
  expect(seen(start)).toBe('Finding evidence')
  const read = [...start, step(3, 'Research agent 1', 'Read 5 pages, kept 2 quotes')]
  expect(seen(read)).toBe('First verdict')
  const judged = [...read, step(4, 'Judge', 'Verdicts: claim 1 mixed', verdicts)]
  expect(seen(judged)).toBe('Writing')
  const again = [...judged, step(5, 'Judge', 'Asked for a second look at claim 1')]
  expect(seen(again)).toBe('Second look')
  expect(seen([...again, step(6, 'Skeptic agent 1', 'Read 5 pages, kept 0')])).toBe('Second look')
  expect(seen([...again, step(6, 'Judge', 'Nothing new was found')])).toBe('Writing')
  expect(seen([...judged, step(6, 'Writer', 'Wrote 9 sentences')])).toBe('Checking every sentence')
})
