import { useState } from 'react'
import { Problem } from '@/components/states'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { api, type ApiError } from '@/lib/api'
import { removeFinding, swap } from '@/lib/plan'
import type { Finding, Plan, Question } from '@/lib/types'
import { useCancel } from '@/lib/use-cancel'
import { Page } from '@/components/page'

export function PlanEditor({
  question,
  reload,
}: {
  question: Question
  reload: () => Promise<void>
}) {
  const first = question.plan!
  const [plan, setPlan] = useState<Plan>(first)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')
  const stop = useCancel(question, reload)
  const changed = plan !== first

  const start = async () => {
    if (plan.findings.some((f) => f.text.trim().length < 5))
      return setError('Write a full statement for each claim.')
    if (
      plan.findings.some(
        (f) => f.search_for.trim().length < 2 || f.search_against.trim().length < 2,
      )
    )
      return setError('Each claim needs both searches.')
    setStarting(true)
    setError('')
    try {
      const body = { findings: plan.findings, left_out: plan.left_out }
      await api(`/api/questions/${question.id}/approve`, 'POST', changed ? body : undefined)
      await reload()
    } catch (e) {
      setError((e as ApiError).message)
      setStarting(false)
    }
  }

  return (
    <Page title={`Plan: ${question.text}`}>
      <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight">{question.text}</h1>
      <p className="mt-3 max-w-prose">
        {plan.kind === 'choice'
          ? 'Testing these claims should settle the decision.'
          : 'These claims together should answer the question.'}{' '}
        They are guesses, and some may turn out wrong. Change what you like, then start.
      </p>

      <ol className="mt-8">
        {plan.findings.map((finding, i) => (
          <Claim
            key={i}
            number={i + 1}
            plan={plan}
            finding={finding}
            onChange={(changes) =>
              setPlan({
                ...plan,
                findings: plan.findings.map((f, n) => (n === i ? { ...f, ...changes } : f)),
              })
            }
            onSwap={(topic) => setPlan(swap(plan, i, topic))}
            onRemove={() => setPlan(removeFinding(plan, i))}
          />
        ))}
      </ol>

      {plan.left_out.length > 0 && (
        <p className="border-t border-ink pt-4">
          <span className="font-semibold">Left out:</span>{' '}
          {plan.left_out.map((topic) => topic.topic.replace(/\.$/, '')).join('; ')}.{' '}
          <span className="text-soft">The report will say so.</span>
        </p>
      )}

      <div className="mt-8 flex flex-wrap items-center gap-3">
        <Button onClick={() => void start()} disabled={starting || stop.cancelling}>
          {starting ? 'Starting' : 'Start research'}
        </Button>
        <Button
          variant="outline"
          onClick={() => void stop.cancel()}
          disabled={starting || stop.cancelling}
        >
          Cancel
        </Button>
        {changed && !starting && (
          <Button variant="quiet" onClick={() => setPlan(first)}>
            Undo my changes
          </Button>
        )}
      </div>
      <p className="mt-3 text-sm text-soft">
        A cancelled plan still counts as one of your questions, because its search is already paid
        for. A plan waits 24 hours.
      </p>
      <Problem>{error || stop.error}</Problem>
    </Page>
  )
}

function Claim({
  number,
  plan,
  finding,
  onChange,
  onSwap,
  onRemove,
}: {
  number: number
  plan: Plan
  finding: Finding
  onChange: (changes: Partial<Finding>) => void
  onSwap: (topic: number) => void
  onRemove: () => void
}) {
  const id = `claim-${number}`
  return (
    <li className="border-t border-ink py-5">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <label htmlFor={id} className="font-bold">
          Claim {number}
        </label>
        <div className="flex gap-1">
          {plan.left_out.length > 0 && (
            <DropdownMenu modal={false}>
              <DropdownMenuTrigger asChild>
                <Button variant="quiet" size="sm">
                  Swap
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent className="max-w-80">
                {plan.left_out.map((topic, i) => (
                  <DropdownMenuItem key={topic.topic} onSelect={() => onSwap(i)}>
                    {topic.topic}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
          {plan.findings.length > 1 && (
            <Button variant="quiet" size="sm" onClick={onRemove}>
              Remove
            </Button>
          )}
        </div>
      </div>
      <Textarea
        id={id}
        rows={2}
        maxLength={600}
        value={finding.text}
        onChange={(e) => onChange({ text: e.target.value })}
        className="mt-1.5 font-serif text-lg leading-snug"
      />
      <details className="mt-3">
        <summary className="text-sm text-soft hover:text-ink">
          Searches. If you change the claim, change these too.
        </summary>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <label className="text-sm font-semibold">
            For it
            <Input
              className="mt-1 font-normal"
              maxLength={380}
              value={finding.search_for}
              onChange={(e) => onChange({ search_for: e.target.value })}
            />
          </label>
          <label className="text-sm font-semibold">
            Against it
            <Input
              className="mt-1 font-normal"
              maxLength={380}
              value={finding.search_against}
              onChange={(e) => onChange({ search_against: e.target.value })}
            />
          </label>
        </div>
      </details>
    </li>
  )
}
