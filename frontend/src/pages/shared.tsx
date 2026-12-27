import { Link, useParams } from 'react-router'
import { ReportView } from '@/components/report'
import { LoadError, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { useApi } from '@/lib/api'
import type { SharedReport } from '@/lib/types'

export function SharedPage() {
  const { id = '' } = useParams()
  const { data, error, reload } = useApi<SharedReport>(`/api/shared/${id}`)
  if (error) return <LoadError error={error} retry={reload} />
  if (!data) return <Loading />
  return (
    <ReportView
      report={data.report}
      askedOn={data.created_at}
      actions={
        <div className="mt-4 flex flex-wrap gap-2 print:hidden">
          <Button asChild variant="outline" size="sm">
            <Link to={`/shared/${id}/steps`}>How we got this answer</Link>
          </Button>
          <Button asChild variant="outline" size="sm">
            <Link to="/">Ask your own question</Link>
          </Button>
        </div>
      }
    />
  )
}
