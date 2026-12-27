import { useEffect, useRef, useState } from 'react'
import type { Step } from './types'

export const STAGES = [
  'Finding evidence',
  'First verdict',
  'Second look',
  'Writing',
  'Checking every sentence',
] as const

/** What is being worked on now: every step is reported when it is done. */
export function stageOf(steps: Step[]): number {
  let stage = 0
  for (const step of steps) {
    if (step.who.startsWith('Research agent') && step.text.startsWith('Read')) stage = 1
    else if (step.text.startsWith('Asked for a second look')) stage = 2
    else if (step.details.verdicts || step.text.startsWith('Nothing new')) stage = 3
    else if (step.who === 'Writer') stage = 4
  }
  return stage
}

const RETRY_AFTER = 3000

/** Follow the live steps. `onEnd` is called once nothing is running any more. */
export function useSteps(questionId: string, onEnd: () => void) {
  const [steps, setSteps] = useState<Step[]>([])
  const [lost, setLost] = useState(false)
  const end = useRef(onEnd)
  useEffect(() => {
    end.current = onEnd
  })

  useEffect(() => {
    let source: EventSource
    let retry: ReturnType<typeof setTimeout>
    const connect = () => {
      source = new EventSource(`/api/questions/${questionId}/events`)
      source.addEventListener('step', (message) => {
        const step = JSON.parse((message as MessageEvent<string>).data) as Step
        setLost(false)
        setSteps((old) => (old.some((s) => s.id === step.id) ? old : [...old, step]))
      })
      source.addEventListener('end', () => {
        source.close()
        end.current()
      })
      source.addEventListener('error', () => {
        setLost(true)
        // The browser reconnects after a dropped connection, but gives up after an error page, which
        // Nginx sends while the API restarts.
        if (source.readyState === EventSource.CLOSED) retry = setTimeout(connect, RETRY_AFTER)
      })
      source.addEventListener('open', () => setLost(false))
    }
    connect()
    return () => {
      clearTimeout(retry)
      source.close()
    }
  }, [questionId])

  return { steps, lost }
}
