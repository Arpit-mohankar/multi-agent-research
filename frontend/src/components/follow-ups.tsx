import { useEffect, useState, type FormEvent } from 'react'
import { CitedEvidence, Sentences } from '@/components/evidence'
import { Conclusion } from '@/components/report'
import { Problem } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { api, type ApiError } from '@/lib/api'
import { plural } from '@/lib/format'
import type { FollowUp, Question } from '@/lib/types'
import { useCancel } from '@/lib/use-cancel'

const POLL_MS = 1500

export function FollowUps({
  question,
  reload,
}: {
  question: Question
  reload: () => Promise<void>
}) {
  const running = question.follow_ups.some((row) => row.status === 'running')
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => void reload(), POLL_MS)
    return () => clearInterval(timer)
  }, [running, reload])

  return (
    <section
      id="follow-ups"
      aria-labelledby="follow-ups-title"
      className="mt-16 max-w-[42rem] border-t-2 border-ink pt-5 print:break-before-page"
    >
      <h2 id="follow-ups-title" className="text-2xl font-bold tracking-tight">
        Ask about this report
      </h2>
      <div className="mt-2 space-y-8">
        {question.follow_ups.map((row) => (
          <Answer key={row.id} row={row} question={question} reload={reload} />
        ))}
      </div>
      <AskForm question={question} running={running} reload={reload} />
    </section>
  )
}

function AskForm({
  question,
  running,
  reload,
}: {
  question: Question
  running: boolean
  reload: () => Promise<void>
}) {
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (text.trim().length < 3) return setError('Write a question first.')
    setSending(true)
    setError('')
    try {
      await api(`/api/questions/${question.id}/follow-ups`, 'POST', { text: text.trim() })
      setText('')
      await reload()
    } catch (e) {
      setError((e as ApiError).message)
    }
    setSending(false)
  }

  if (question.follow_ups_left === 0)
    return (
      <p className="mt-6 text-soft print:hidden">You have asked all follow-ups for this report.</p>
    )
  return (
    <form onSubmit={submit} className="mt-6 print:hidden">
      <label htmlFor="follow-up" className="text-soft">
        The answer comes from the evidence above if it can. If not, the agents do one small round of
        research.
      </label>
      <Textarea
        id="follow-up"
        rows={2}
        maxLength={500}
        value={text}
        onChange={(e) => setText(e.target.value)}
        aria-invalid={!!error}
        className="mt-2"
      />
      <div className="mt-3 flex items-center gap-4">
        <Button type="submit" size="sm" disabled={sending || running}>
          Ask
        </Button>
        <span className="text-sm text-soft">
          {plural(question.follow_ups_left, 'follow-up')} left
        </span>
      </div>
      <Problem>{error}</Problem>
    </form>
  )
}

function Answer({
  row,
  question,
  reload,
}: {
  row: FollowUp
  question: Question
  reload: () => Promise<void>
}) {
  const stop = useCancel(question, reload)
  const report = row.report
  const cited = new Set(
    [...(report?.answer ?? []), ...Object.values(report?.details ?? {}).flat()].flatMap(
      (sentence) => sentence.evidence,
    ),
  )
  return (
    <article className="border-t border-rule pt-4 first:border-t-0">
      <h3 className="text-lg leading-snug font-semibold">{row.text}</h3>
      {row.status === 'running' && (
        <p role="status" className="mt-2 flex items-center gap-4">
          <mark className="working">Looking for the answer</mark>
          <Button
            variant="outline"
            size="sm"
            disabled={stop.cancelling}
            onClick={() => void stop.cancel()}
          >
            Cancel
          </Button>
        </p>
      )}
      {row.status === 'cancelled' && <p className="mt-2 text-soft">You cancelled this.</p>}
      {row.problem && <p className="mt-2">{row.problem}</p>}
      {report && (
        <div className="mt-3 space-y-3">
          <Conclusion report={report} small />
          {report.answer.length > 0 && (
            <p className="font-serif text-lg leading-[1.65]">
              <Sentences items={report.answer} evidence={report.evidence} />
            </p>
          )}
          {report.notes.map((note) => (
            <p key={note} className="border-l-4 border-warn pl-3">
              {note}
            </p>
          ))}
          <p className="text-sm text-soft">
            {row.used.searches === 0
              ? 'Answered from the evidence of this report.'
              : `Answered with ${plural(row.used.searches, 'new search', 'new searches')}.`}
          </p>
          {cited.size > 0 && row.used.searches > 0 && (
            <details>
              <summary className="text-sm font-semibold">Evidence</summary>
              <CitedEvidence evidence={report.evidence} cited={cited} />
            </details>
          )}
        </div>
      )}
    </article>
  )
}
