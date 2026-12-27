import { Link, useParams } from 'react-router'
import { FollowUps } from '@/components/follow-ups'
import { PlanEditor } from '@/components/plan-editor'
import { ReportView } from '@/components/report'
import { ReportActions } from '@/components/report-actions'
import { LoadError, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Working } from '@/components/working'
import { useApi } from '@/lib/api'
import { longDate } from '@/lib/format'
import type { Question } from '@/lib/types'
import { Page } from '@/components/page'

export function QuestionPage() {
  const { id = '' } = useParams()
  const { data: question, error, reload } = useApi<Question>(`/api/questions/${id}`)
  if (error) return <LoadError error={error} retry={reload} />
  if (!question) return <Loading />
  const parts = { question, reload }
  switch (question.status) {
    case 'planning':
    case 'running':
      // Another key for another phase: planning and research each follow the steps from the start.
      return <Working key={`${id} ${question.status}`} {...parts} />
    case 'waiting':
      return <PlanEditor key={id} {...parts} />
    case 'done':
      return (
        <ReportView
          report={question.report!}
          askedOn={question.created_at}
          questionId={id}
          actions={<ReportActions {...parts} />}
        >
          <FollowUps {...parts} />
        </ReportView>
      )
    default:
      return <Stopped question={question} />
  }
}

const TITLES = {
  refused: "This can't be researched",
  failed: 'This stopped before it was finished',
  cancelled: 'You cancelled this question',
  expired: 'This plan has expired',
} as const

function Stopped({ question }: { question: Question }) {
  const again = `/?${new URLSearchParams({ question: question.text })}`
  return (
    <Page title={question.text} className="max-w-3xl">
      <p className="text-soft">Asked on {longDate(question.created_at)}</p>
      <h1 className="mt-1 text-[1.75rem] leading-tight font-bold tracking-tight">
        {question.text}
      </h1>
      <h2 className="mt-8 text-xl font-bold tracking-tight">
        {TITLES[question.status as keyof typeof TITLES]}
      </h2>
      <p className="mt-2 max-w-prose">
        {question.problem ||
          (question.status === 'expired'
            ? 'It waited too long for your approval. Nothing more was spent.'
            : 'Nothing more was spent after that.')}
      </p>
      <Button asChild className="mt-6">
        <Link to={again}>Change it and ask again</Link>
      </Button>
      {question.used.searches > 0 && (
        <p className="mt-6">
          <Link to={`/questions/${question.id}/steps`} className="link">
            See what was done
          </Link>
        </p>
      )}
    </Page>
  )
}
