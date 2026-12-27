import { useEffect, useState } from 'react'
import { Problem } from '@/components/states'
import { Button } from '@/components/ui/button'
import { agentName, seconds } from '@/lib/format'
import { STAGES, stageOf, useSteps } from '@/lib/progress'
import type { Question } from '@/lib/types'
import { useCancel } from '@/lib/use-cancel'
import { Page } from '@/components/page'

export function Working({ question, reload }: { question: Question; reload: () => Promise<void> }) {
  const { steps, lost } = useSteps(question.id, () => void reload())
  const { cancel, cancelling, error } = useCancel(question, reload)
  const planning = question.status === 'planning'
  const stage = stageOf(steps)
  return (
    <Page title={`Working: ${question.text}`}>
      <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight">{question.text}</h1>
      {planning ? (
        <p role="status" className="mt-5 text-lg">
          <mark className="working">Making a plan</mark>
          <span className="ml-3 text-base text-soft">About 10 seconds</span>
        </p>
      ) : (
        <>
          <ol className="mt-6 flex flex-wrap gap-x-6 gap-y-2" aria-label="Stages">
            {STAGES.map((name, i) => (
              <li key={name} aria-current={i === stage ? 'step' : undefined}>
                {i === stage ? (
                  <mark className="working font-semibold">{name}</mark>
                ) : (
                  <span className={i < stage ? '' : 'text-soft'}>{name}</span>
                )}
              </li>
            ))}
          </ol>
          <p role="status" className="sr-only">
            {STAGES[stage]}
          </p>
        </>
      )}
      <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3">
        <Button variant="outline" size="sm" onClick={() => void cancel()} disabled={cancelling}>
          {cancelling ? 'Stopping' : 'Cancel'}
        </Button>
        <p className="text-sm text-soft">
          {!planning && <Elapsed />}
          You can close this page. It carries on, and you find it under “Your questions”.
        </p>
      </div>
      <Problem>{error}</Problem>
      {lost && (
        <p role="status" className="mt-3 font-semibold text-warn">
          The connection was lost. Trying again.
        </p>
      )}
      <ol className="mt-8" aria-label="Steps so far">
        {steps.map((step) => (
          <li
            key={step.id}
            className="grid grid-cols-[3rem_minmax(0,1fr)] gap-x-3 border-t border-rule py-2 text-[0.9375rem] sm:grid-cols-[3rem_13rem_minmax(0,1fr)]"
          >
            <span className="text-soft tabular-nums">{seconds(step.seconds)}</span>
            <span className="font-semibold">{agentName(step.who)}</span>
            <span className="col-start-2 break-words sm:col-start-3">{step.text}</span>
          </li>
        ))}
      </ol>
    </Page>
  )
}

function Elapsed() {
  const [start] = useState(() => Date.now())
  const [now, setNow] = useState(start)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  return <>{seconds((now - start) / 1000)}, usually under a minute. </>
}
