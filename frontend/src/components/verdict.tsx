import { cn } from 'cn'
import { Check, CircleHelp, Minus, X } from 'lucide-react'
import type { Confidence, VerdictName } from '@/lib/types'

const VERDICTS = {
  holds_up: { word: 'Holds up', color: 'text-ok', Icon: Check },
  mixed: { word: 'Mixed', color: 'text-warn', Icon: Minus },
  does_not_hold_up: { word: 'Does not hold up', color: 'text-bad', Icon: X },
  not_enough_evidence: { word: 'Not enough evidence', color: 'text-soft', Icon: CircleHelp },
} as const

export function Verdict({ name, confidence }: { name: VerdictName; confidence?: Confidence }) {
  const { word, color, Icon } = VERDICTS[name]
  return (
    <span className="inline-flex flex-wrap items-baseline gap-x-2">
      <span
        className={cn('inline-flex items-baseline gap-1 font-semibold whitespace-nowrap', color)}
      >
        <Icon aria-hidden className="size-[1.05em] self-center" strokeWidth={3} />
        {word}
      </span>
      {confidence && <span className="text-sm text-soft">{confidence} confidence</span>}
    </span>
  )
}
