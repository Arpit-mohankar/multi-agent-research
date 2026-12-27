import { Link } from 'react-router'
import { LoadError, Loading } from '@/components/states'
import { useApi } from '@/lib/api'
import { longDate, STATUS_WORDS } from '@/lib/format'
import type { QuestionRow } from '@/lib/types'

export function QuestionsPage() {
  const { data: rows, error, reload } = useApi<QuestionRow[]>('/api/questions')
  if (error) return <LoadError error={error} retry={reload} />
  if (!rows) return <Loading />
  const texts = new Map(rows.map((row) => [row.id, row.text]))
  return (
    <div className="page pt-10">
      <title>Your questions</title>
      <h1 className="text-[2rem] leading-tight font-bold tracking-tight">Your questions</h1>
      {rows.length === 0 && (
        <p className="mt-3">
          None yet.{' '}
          <Link to="/" className="link">
            Ask your first question
          </Link>
          .
        </p>
      )}
      <ul className="mt-6 max-w-4xl">
        {rows.map((row) => (
          <li
            key={row.id}
            className="grid gap-x-8 gap-y-1 border-t border-rule py-3.5 sm:grid-cols-[minmax(0,1fr)_13rem]"
          >
            <div>
              <Link to={`/questions/${row.id}`} className="font-semibold hover:underline">
                {row.text}
              </Link>
              {row.parent_id && texts.has(row.parent_id) && (
                <p className="text-sm text-soft">Digs deeper into: {texts.get(row.parent_id)}</p>
              )}
            </div>
            <p className="text-sm text-soft sm:text-right">
              <span className={row.status === 'waiting' ? 'font-semibold text-ink' : ''}>
                {STATUS_WORDS[row.status]}
              </span>
              <br className="hidden sm:block" />
              <span className="sm:hidden">, </span>
              {longDate(row.created_at)}
            </p>
          </li>
        ))}
      </ul>
    </div>
  )
}
