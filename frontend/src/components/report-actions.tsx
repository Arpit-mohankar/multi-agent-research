import { useState } from 'react'
import { Link } from 'react-router'
import { Problem } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Switch } from '@/components/ui/switch'
import { api, type ApiError } from '@/lib/api'
import type { Question } from '@/lib/types'

export function ReportActions({
  question,
  reload,
}: {
  question: Question
  reload: () => Promise<void>
}) {
  return (
    <div className="mt-4 flex flex-wrap gap-2 print:hidden">
      <Button asChild variant="outline" size="sm">
        <Link to={`/questions/${question.id}/steps`}>How we got this answer</Link>
      </Button>
      <Button variant="outline" size="sm" onClick={() => window.print()}>
        Save as PDF
      </Button>
      <Share question={question} reload={reload} />
    </div>
  )
}

function Share({ question, reload }: { question: Question; reload: () => Promise<void> }) {
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')
  const link = `${window.location.origin}/shared/${question.id}`

  const change = async (shared: boolean) => {
    setCopied(false)
    setError('')
    try {
      await api(`/api/questions/${question.id}/share`, 'PUT', { shared })
      await reload()
    } catch (e) {
      setError((e as ApiError).message)
    }
  }
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link)
      setCopied(true)
    } catch {
      setError(`Your browser blocked copying. The link is ${link}`)
    }
  }

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm">
          {question.is_shared ? 'Shared' : 'Share'}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" aria-label="Share this report">
        <label className="flex items-center justify-between gap-4 font-semibold">
          Anyone with the link can read it
          <Switch checked={question.is_shared} onCheckedChange={(on) => void change(on)} />
        </label>
        <p className="mt-2 text-soft">
          They see the report and how we got it. They don't see your name or your follow-up
          questions.
        </p>
        {question.is_shared && (
          <Button size="sm" className="mt-3 w-full" onClick={() => void copy()}>
            {copied ? 'Copied' : 'Copy the link'}
          </Button>
        )}
        <Problem>{error}</Problem>
      </PopoverContent>
    </Popover>
  )
}
