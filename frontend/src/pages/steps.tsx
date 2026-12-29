import { useParams, Link } from 'react-router'
import { LoadError, Loading } from '@/components/states'
import { Verdict } from '@/components/verdict'
import { useApi } from '@/lib/api'
import { agentName, plural, readableQuote, safeUrl, seconds, site } from '@/lib/format'
import type { Question, SharedReport, Step } from '@/lib/types'
import { Page } from '@/components/page'

/** The audit trail: every step of every agent, for the owner or for a shared report. */
export function StepsPage({ shared = false }: { shared?: boolean }) {
  const { id = '' } = useParams()
  const base = shared ? `/api/shared/${id}` : `/api/questions/${id}`
  const question = useApi<Question | SharedReport>(base)
  const steps = useApi<Step[]>(`${base}/steps`)
  const error = question.error ?? steps.error
  const retry = () => void Promise.all([question.reload(), steps.reload()])
  if (error) return <LoadError error={error} retry={retry} />
  if (!question.data || !steps.data) return <Loading />

  const used = 'used' in question.data ? question.data.used : null
  const followUps = 'follow_ups' in question.data ? question.data.follow_ups : []
  const plan = question.data.report?.plan ?? ('plan' in question.data ? question.data.plan : null)
  const verdicts = question.data.report?.judgement?.verdicts ?? []
  const groups = [
    { id: '', title: '', items: steps.data.filter((step) => !step.follow_up_id) },
    ...followUps.map((row) => ({
      id: row.id,
      title: `Follow-up: ${row.text}`,
      items: steps.data!.filter((step) => step.follow_up_id === row.id),
    })),
  ]
  return (
    <Page title={'How we got this answer'}>
      <h1 className="text-[2rem] leading-tight font-bold tracking-tight">How we got this answer</h1>
      <p className="mt-2 max-w-prose">
        <Link to={shared ? `/shared/${id}` : `/questions/${id}`} className="link">
          {question.data.text}
        </Link>
      </p>
      {used && (
        <p className="mt-2 text-soft">
          {plural(used.searches, 'web search', 'web searches')}, {plural(used.ai_calls, 'AI call')},{' '}
          {seconds(used.seconds)} of work, ${Number(used.cost_usd).toFixed(4)}
        </p>
      )}
      {plan && (
        <section aria-labelledby="claims" className="mt-8 max-w-[46rem]">
          <h2 id="claims" className="text-xl font-bold">
            The claims
          </h2>
          <ol className="mt-3">
            {plan.findings.map((claim, i) => {
              const verdict = verdicts.find((v) => v.finding === i)
              return (
                <li
                  key={i}
                  className="grid grid-cols-[4.25rem_minmax(0,1fr)] border-t border-rule py-2.5"
                >
                  <span className="font-semibold">Claim {i + 1}</span>
                  <div>
                    {claim.text}
                    {verdict && (
                      <div>
                        <Verdict name={verdict.verdict} confidence={verdict.confidence} />
                      </div>
                    )}
                  </div>
                </li>
              )
            })}
          </ol>
          <p className="border-t border-rule pt-3 text-soft">
            Each claim has its own research agent, and they work at the same time. When the judge
            can't decide about a claim, one extra search looks for what is missing.
          </p>
        </section>
      )}
      {plan && <h2 className="mt-10 text-xl font-bold">Step by step</h2>}
      {groups
        .filter((group) => group.items.length > 0)
        .map((group) => (
          <section key={group.id} className={group.id ? 'mt-10' : 'mt-3'}>
            {group.title && <h2 className="mb-3 text-xl font-bold">{group.title}</h2>}
            <ol>
              {group.items.map((step) => (
                <StepRow key={step.id} step={step} isFollowUp={!!group.id} />
              ))}
            </ol>
          </section>
        ))}
    </Page>
  )
}

function StepRow({ step, isFollowUp }: { step: Step; isFollowUp: boolean }) {
  const { pages, kept, rejected, removed, concern, verdicts } = step.details
  const more = [pages, kept, rejected, removed, verdicts].some((list) => list?.length) || concern
  return (
    <li className="grid grid-cols-[3.25rem_minmax(0,1fr)] gap-x-3 border-t border-rule py-3">
      <span className="pt-px text-sm text-soft tabular-nums">{seconds(step.seconds)}</span>
      <div className="min-w-0">
        <p className="break-words">
          <strong>{agentName(step.who, isFollowUp)}:</strong> {step.text}
        </p>
        {more && (
          <details className="mt-1 text-[0.9375rem]">
            <summary className="text-sm text-soft hover:text-ink">Details</summary>
            <div className="mt-2 space-y-4">
              {pages && pages.length > 0 && (
                <ul className="space-y-1">
                  {pages.map((page, i) => (
                    <li key={i} className="break-words">
                      <Source url={page.url}>{page.title}</Source>{' '}
                      <span className="text-soft">{site(page.url)}</span>
                    </li>
                  ))}
                </ul>
              )}
              {kept?.map((item, i) => (
                <p key={i}>
                  <span className="font-semibold">
                    {item.supports ? 'Kept, for' : 'Kept, against'}
                  </span>
                  :{' '}
                  {item.table_heading && (
                    <span className="text-soft">
                      Table columns: {readableQuote(item.table_heading)}.{' '}
                    </span>
                  )}
                  <q className="font-serif">{readableQuote(item.quote)}</q>{' '}
                  <Source url={item.url}>{site(item.url)}</Source>, source score {item.score} of 4
                </p>
              ))}
              {rejected?.map((item, i) => (
                <p key={i}>
                  <span className="font-semibold text-bad">Rejected, {item.reason}</span>:{' '}
                  <q className="font-serif">{readableQuote(item.quote)}</q>
                </p>
              ))}
              {/* Reports from before 30 December 2026 had a skeptic. */}
              {concern && (
                <p>
                  <span className="font-semibold">Its concern</span>: {concern}
                </p>
              )}
              {verdicts?.map((verdict) => (
                <p key={verdict.finding}>
                  Claim {verdict.finding + 1}:{' '}
                  <Verdict name={verdict.verdict} confidence={verdict.confidence} />{' '}
                  {verdict.reason}
                </p>
              ))}
              {removed?.map((item, i) => (
                <p key={i}>
                  <span className="font-semibold text-bad">Removed, {item.reason}</span>:{' '}
                  {item.sentence}
                </p>
              ))}
            </div>
          </details>
        )}
      </div>
    </li>
  )
}

function Source({ url, children }: { url: string; children: string }) {
  return (
    <a href={safeUrl(url)} target="_blank" rel="noopener" className="link">
      {children}
    </a>
  )
}
