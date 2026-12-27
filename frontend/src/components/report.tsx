import type { ReactNode } from 'react'
import { cn } from 'cn'
import { Link } from 'react-router'
import { BothSides, JudgeText, Sentences } from '@/components/evidence'
import { Verdict } from '@/components/verdict'
import { longDate } from '@/lib/format'
import type { Report } from '@/lib/types'
import { Page } from '@/components/page'

/** `questionId` is given to the owner only: it turns findings into links that dig deeper. */
export function ReportView({
  report,
  askedOn,
  questionId,
  actions,
  children,
}: {
  report: Report
  askedOn: string
  questionId?: string
  actions?: ReactNode
  children?: ReactNode
}) {
  const { plan, judgement, evidence } = report
  return (
    <Page title={report.question} className="max-w-5xl">
      <header>
        <h1 className="text-[1.75rem] leading-[1.15] font-bold tracking-tight sm:text-[2.25rem]">
          {report.question}
        </h1>
        <p className="mt-2 text-soft">Asked on {longDate(askedOn)}</p>
        {actions}
      </header>

      <section aria-label="Conclusion" className="mt-8 border-t-2 border-ink pt-5">
        <Conclusion report={report} />
        {report.notes.map((note) => (
          <p key={note} className="mt-4 max-w-[42rem] border-l-4 border-warn pl-3">
            {note}
          </p>
        ))}
        {report.answer.length > 0 && (
          <p className="mt-5 max-w-[42rem] font-serif text-lg leading-[1.65]">
            <Sentences items={report.answer} evidence={evidence} />
          </p>
        )}
      </section>

      {plan.findings.map((finding, i) => {
        const verdict = judgement?.verdicts.find((v) => v.finding === i)
        const details = report.details[i] ?? []
        return (
          <section key={i} id={`claim-${i + 1}`} className="mt-14">
            <h2 className="max-w-3xl text-2xl leading-tight font-bold tracking-tight">
              {i + 1}. {finding.text}
            </h2>
            {verdict && (
              <div className="mt-2 max-w-[42rem]">
                <Verdict name={verdict.verdict} confidence={verdict.confidence} />
                {verdict.reason && (
                  <p className="mt-2">
                    <JudgeText text={verdict.reason} evidence={evidence} />
                  </p>
                )}
              </div>
            )}
            {details.length > 0 && (
              <p className="mt-4 max-w-[42rem] font-serif text-lg leading-[1.65]">
                <Sentences items={details} evidence={evidence} />
              </p>
            )}
            <BothSides finding={i} evidence={evidence} />
            {questionId && (
              <p className="mt-4">
                <DigDeeper id={questionId} question={`What explains this: ${finding.text}`}>
                  Dig deeper into this
                </DigDeeper>
              </p>
            )}
          </section>
        )
      })}

      {report.would_change && (
        <section className="mt-14 max-w-[42rem]">
          <h2 className="text-xl font-bold tracking-tight">What would change this answer</h2>
          <p className="mt-2">{report.would_change}</p>
        </section>
      )}

      {plan.left_out.length > 0 && (
        <section className="mt-10 max-w-[42rem]">
          <h2 className="text-xl font-bold tracking-tight">Not covered</h2>
          <ul className="mt-2">
            {plan.left_out.map((topic) => (
              <li
                key={topic.topic}
                className="flex flex-wrap items-baseline justify-between gap-x-6 border-t border-rule py-2.5"
              >
                {topic.topic}
                {questionId && (
                  <DigDeeper id={questionId} question={`Is this true: ${topic.text}`}>
                    Ask about it
                  </DigDeeper>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      {children}
    </Page>
  )
}

export function Conclusion({
  report: { judgement, evidence },
  small,
}: {
  report: Report
  small?: boolean
}) {
  if (!judgement) return null
  if (!judgement.conclusion)
    return (
      <p className="max-w-[42rem]">
        The judge's conclusion is left out, because it used a figure that isn't in the evidence.
      </p>
    )
  return (
    <>
      <p
        className={cn(
          'max-w-[46rem] font-serif',
          small ? 'text-lg leading-[1.65]' : 'text-[1.375rem] leading-[1.45]',
        )}
      >
        <JudgeText text={judgement.conclusion} evidence={evidence} />
      </p>
      <p className="mt-2 text-soft">
        {{ high: 'High', medium: 'Medium', low: 'Low' }[judgement.confidence]} confidence
      </p>
    </>
  )
}

function DigDeeper({ id, question, children }: { id: string; question: string; children: string }) {
  const search = new URLSearchParams({ about: id, question: question.slice(0, 500) })
  return (
    <Link to={`/?${search}`} className="link text-sm print:hidden">
      {children}
    </Link>
  )
}
