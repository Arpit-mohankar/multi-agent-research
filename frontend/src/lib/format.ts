import type { Evidence, Status } from './types'

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

export const longDate = (iso: string) =>
  new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })

export const site = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

/** Only web addresses become links: these come from search results. */
export const safeUrl = (url: string) => (/^https?:\/\//i.test(url) ? url : undefined)

/** Rows of a web page's table arrive as "| 5 | Kerala |": show the cells separated by dots. */
export function readableQuote(quote: string): string {
  if (!/\|.*\|/s.test(quote)) return quote
  return quote
    .split('|')
    .map((cell) => cell.trim())
    .filter((cell) => cell && !/^:?-+:?$/.test(cell))
    .join(' · ')
}

/** Short enough for a column. */
export const seconds = (value: number) =>
  value < 60
    ? `${Math.round(value)} s`
    : `${Math.floor(value / 60)} min ${Math.round(value % 60)} s`

export const STATUS_WORDS: Record<Status, string> = {
  planning: 'Making the plan',
  waiting: 'Waiting for your approval',
  running: 'Researching',
  done: 'Finished',
  refused: "Can't be researched",
  failed: 'Failed',
  cancelled: 'Cancelled',
  expired: 'Expired',
}

/** "Research agent 2" works on claim 2. A follow-up tests one claim, so its number says nothing. */
export const agentName = (who: string, isFollowUp = false) =>
  who.replace(/ (\d)$/, isFollowUp ? '' : ', claim $1')

/** The site and the date, under a quote. */
export const sourceLine = (item: Evidence) =>
  [site(item.url), item.published ? longDate(item.published) : 'no date'].join(', ')

/** Where a sign-in may send you back to: only pages of this site. */
export const localPath = (path: string | null) => (path && /^\/(?![/\\])/.test(path) ? path : '/')
