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

/** Follow the live steps. `onEnd` is called once nothing is running any more. */
export function useSteps(questionId: string, onEnd: () => void) {
  const [steps, setSteps] = useState<Step[]>([])
  const [lost, setLost] = useState(false)
  const end = useRef(onEnd)
  useEffect(() => {
    end.current = onEnd
  })

  useEffect(() => {
    // On a dropped connection the browser reconnects and says which step it saw last.
    const source = new EventSource(`/api/questions/${questionId}/events`)
    source.addEventListener('step', (message) => {
      const step = JSON.parse((message as MessageEvent<string>).data) as Step
      setLost(false)
      setSteps((old) => (old.some((s) => s.id === step.id) ? old : [...old, step]))
    })
    source.addEventListener('end', () => {
      source.close()
      end.current()
    })
    source.addEventListener('error', () => setLost(true))
    source.addEventListener('open', () => setLost(false))
    return () => source.close()
  }, [questionId])

  return { steps, lost }
}
