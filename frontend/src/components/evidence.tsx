import { cn } from 'cn'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { readableQuote, safeUrl, site, sourceLine } from '@/lib/format'
import type { Evidence, Sentence } from '@/lib/types'

function Quote({ item }: { item: Pick<Evidence, 'quote' | 'table_heading'> }) {
  return (
    <>
      {item.table_heading && (
        <span className="mb-1 block text-sm text-soft wrap-anywhere">
          Table columns: {readableQuote(item.table_heading)}
        </span>
      )}
      <q className="font-serif leading-normal wrap-anywhere">
        <mark>{readableQuote(item.quote)}</mark>
      </q>
    </>
  )
}

/** The [n] after a sentence. Opens the exact words it relies on. */
function Cite({ number, item }: { number: number; item: Evidence }) {
  return (
    <Popover>
      <PopoverTrigger
        aria-label={`Evidence ${number}: ${site(item.url)}`}
        className="ml-0.5 rounded-xs px-1 align-[0.3em] font-sans text-xs leading-none font-semibold hover:bg-mark hover:text-mark-ink data-[state=open]:bg-mark data-[state=open]:text-mark-ink"
      >
        {number}
      </PopoverTrigger>
      <PopoverContent aria-label={`Evidence ${number}`}>
        <Quote item={item} />
        <p className="mt-2 text-soft">{sourceLine(item)}</p>
        <a
          href={safeUrl(item.url)}
          target="_blank"
          rel="noopener"
          className="link mt-2 inline-block"
        >
          Open the source
        </a>
      </PopoverContent>
    </Popover>
  )
}

function Cites({ numbers, evidence }: { numbers: number[]; evidence: Evidence[] }) {
  const known = numbers.filter((number) => evidence[number - 1])
  if (known.length === 0) return null
  return (
    <span className="whitespace-nowrap">
      {'\u2060' /* keeps the numbers on the line of the word before them */}
      {known.map((number) => (
        <Cite key={number} number={number} item={evidence[number - 1]} />
      ))}
    </span>
  )
}

/** The judge writes its references into the text, like "Two studies agree [2, 3]." */
export function JudgeText({ text, evidence }: { text: string; evidence: Evidence[] }) {
  // "yes, [1], [2]." becomes "yes.[1, 2]"
  const tidy = text.replace(
    /,?\s*(\[\d+(?:, ?\d+)*\](?:,?\s*\[\d+(?:, ?\d+)*\])*)([.,;:]?)/g,
    (_, found: string, end: string) => `${end}[${found.match(/\d+/g)!.join(', ')}]`,
  )
  return tidy.split(/\s*(\[\d+(?:, ?\d+)*\])/).map((part, i) => {
    const numbers = i % 2 ? part.slice(1, -1).split(',').map(Number) : []
    return numbers.length ? <Cites key={i} numbers={numbers} evidence={evidence} /> : part
  })
}

export function Sentences({ items, evidence }: { items: Sentence[]; evidence: Evidence[] }) {
  return items.map((sentence, i) => (
    <span key={i}>
      {i > 0 && ' '}
      <JudgeText text={sentence.text} evidence={evidence} />
      <Cites
        numbers={sentence.evidence.filter((n) => !sentence.text.includes(`[${n}]`))}
        evidence={evidence}
      />
    </span>
  ))
}

function Item({ number, item }: { number: number; item: Evidence }) {
  return (
    <li className="grid grid-cols-[1.5rem_minmax(0,1fr)] border-b border-rule py-3 text-[0.9375rem] break-inside-avoid">
      <span className="text-sm font-semibold">{number}</span>
      <div>
        <Quote item={item} />
        <p className="mt-1.5">{item.point}</p>
        <p className="mt-1 text-sm break-words text-soft">
          <a href={safeUrl(item.url)} target="_blank" rel="noopener" className="link">
            {item.title}
          </a>
          , {sourceLine(item)}
          {item.score === 1 && (
            <span className="text-warn">, not on our list of known sources</span>
          )}
          {item.title !== item.url && <span className="hidden print:block">{item.url}</span>}
        </p>
      </div>
    </li>
  )
}

/** Everything found about one finding, the two sides next to each other. */
export function BothSides({ finding, evidence }: { finding: number; evidence: Evidence[] }) {
  const items = evidence
    .map((item, i) => ({ item, number: i + 1 }))
    .filter(({ item }) => item.finding === finding)
  const support = items.filter(({ item }) => item.supports)
  const against = items.filter(({ item }) => !item.supports)
  if (items.length === 0) return <p className="mt-4 text-soft">No usable evidence was found.</p>
  const both = support.length > 0 && against.length > 0
  return (
    <div
      className={cn(
        'mt-6 grid gap-x-10 gap-y-6 print:block print:space-y-4',
        both && 'md:grid-cols-2',
      )}
    >
      {support.length > 0 && <Side title="For" claim={finding + 1} items={support} wide={!both} />}
      {against.length > 0 && (
        <Side title="Against" claim={finding + 1} items={against} wide={!both} />
      )}
      {!both && (
        <p className="text-soft">
          Nothing was found that speaks {support.length > 0 ? 'against' : 'for'} it.
        </p>
      )}
    </div>
  )
}

/** Alone, a side uses the whole width: its quotes then stand next to each other. */
function Side({
  title,
  claim,
  items,
  wide,
}: {
  title: string
  claim: number
  items: { item: Evidence; number: number }[]
  wide: boolean
}) {
  return (
    <section aria-label={`${title} claim ${claim}`}>
      <h3 className="border-b-2 border-ink pb-1.5 font-bold break-after-avoid">
        {title} <span className="font-normal text-soft">{items.length}</span>
      </h3>
      <ul className={cn(wide && 'gap-x-10 md:grid md:grid-cols-2 print:block')}>
        {items.map(({ item, number }) => (
          <Item key={number} number={number} item={item} />
        ))}
      </ul>
    </section>
  )
}

export function CitedEvidence({ evidence, cited }: { evidence: Evidence[]; cited: Set<number> }) {
  return (
    <ul>
      {evidence.map((item, i) =>
        cited.has(i + 1) ? <Item key={i} number={i + 1} item={item} /> : null,
      )}
    </ul>
  )
}
