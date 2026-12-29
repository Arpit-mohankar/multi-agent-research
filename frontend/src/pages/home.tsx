import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { Problem } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { api, type ApiError } from '@/lib/api'
import { plural } from '@/lib/format'
import { useSession } from '@/lib/session'
import type { QuestionRow } from '@/lib/types'

export function HomePage() {
  const { site } = useSession()
  const [params] = useSearchParams()
  return (
    <>
      <title>Multi Agent AI Research</title>
      <div className="page grid gap-x-16 gap-y-14 pt-10 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)] lg:pt-16">
        <div>
          <h1 className="text-[2rem] leading-[1.1] font-bold tracking-tight sm:text-[2.75rem]">
            Ask a question and see the evidence for and against the answer.
          </h1>
          {/* A new link to "dig deeper" must fill the form again. */}
          <Ask key={params.toString()} />
        </div>
        <HowItWorks />
      </div>
      {site && site.examples.length > 0 && (
        <section className="page mt-16">
          <h2 className="text-xl font-bold tracking-tight">Example reports</h2>
          <ul className="mt-3 max-w-3xl">
            {site.examples.map((example) => (
              <li key={example.id} className="border-t border-rule py-3">
                <Link to={`/shared/${example.id}`} className="link">
                  {example.text}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

const TRY = [
  ['Cyber crime in India', 'What are the cyber crime trends in India in the last 5 years?'],
  ['Electric buses', 'Should a small Indian city buy electric buses instead of diesel buses?'],
  ['Creatine', 'Is creatine safe and useful for people who are not athletes?'],
]

// A question typed before signing in is kept, so it's still there afterwards.
const DRAFT = 'draft-question'

function readDraft() {
  try {
    return sessionStorage.getItem(DRAFT) ?? ''
  } catch {
    return ''
  }
}

function keepDraft(text: string) {
  try {
    if (text) sessionStorage.setItem(DRAFT, text)
    else sessionStorage.removeItem(DRAFT)
  } catch {
    // Private windows may not allow it. The question is then typed again.
  }
}

function Ask() {
  const { user, known, site, reload } = useSession()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const parent = params.get('about')
  const [question, setQuestion] = useState(() => params.get('question') ?? readDraft())
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const noneLeft = user?.questions_left === 0

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const text = question.trim()
    if (text.length < 10) return setError('Write a full question, at least 10 characters.')
    if (!user) {
      keepDraft(text)
      const back = parent ? `/?${new URLSearchParams({ about: parent, question: text })}` : '/'
      return navigate(`/sign-in?next=${encodeURIComponent(back)}`)
    }
    setSending(true)
    setError('')
    try {
      const body = { text, parent_id: parent }
      const { id } = await api<QuestionRow>('/api/questions', 'POST', body)
      keepDraft('')
      void reload()
      navigate(`/questions/${id}`)
    } catch (e) {
      setError((e as ApiError).message)
      setSending(false)
    }
  }

  return (
    <form onSubmit={submit} className="mt-8">
      <label htmlFor="question" className="font-semibold">
        {parent ? 'Your next question' : 'Your question'}
      </label>
      {parent && (
        <p className="text-sm text-soft">
          It will be linked to{' '}
          <Link to={`/questions/${parent}`} className="link">
            the report you came from
          </Link>
          .
        </p>
      )}
      <Textarea
        id="question"
        rows={3}
        maxLength={500}
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        aria-invalid={!!error}
        aria-describedby="ask-note"
        placeholder="A decision to make, or something you want to understand"
        className="mt-2 min-h-28 border-ink p-4 text-lg leading-normal"
      />
      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3">
        <Button type="submit" disabled={!known || sending || noneLeft}>
          {known && !user ? 'Sign in and make a plan' : 'Make a plan'}
        </Button>
        <p id="ask-note" className="max-w-sm text-sm text-soft">
          {user && noneLeft && 'You have used all your questions.'}
          {user && !noneLeft && `${plural(user.questions_left, 'question')} left. `}
          {!noneLeft && 'You see the plan first and decide if it runs.'}
          {known && !user && site && ` ${site.questions_per_user} questions are free.`}
        </p>
      </div>
      <Problem>{error}</Problem>
      {!parent && (
        <p className="mt-6 text-[0.9375rem] leading-relaxed">
          <span className="text-soft">Or try: </span>
          {TRY.map(([label, text], i) => (
            <span key={label}>
              {i > 0 && ', '}
              <button type="button" className="link" onClick={() => setQuestion(text)}>
                {label}
              </button>
            </span>
          ))}
        </p>
      )}
    </form>
  )
}

function HowItWorks() {
  const steps = [
    [
      'You approve a plan',
      'An agent suggests up to three claims to test. Change them or swap them.',
    ],
    ['Agents look for evidence', 'One for each claim. Every quote must really be on the page.'],
    ['A judge gives a verdict', "It runs on another company's AI, so nobody marks their own work."],
    [
      'Gaps get one more search',
      'When the evidence is not enough, an agent looks for what is missing and the judge decides again.',
    ],
    ['You get both sides', 'With the confidence, the sources, and what would change the answer.'],
  ]
  return (
    <section aria-labelledby="how" className="lg:border-l lg:border-ink lg:pl-10">
      <h2 id="how" className="font-bold">
        How it works
      </h2>
      <ol className="mt-3 list-decimal space-y-3.5 pl-6 marker:font-semibold marker:[font-variant-numeric:normal]">
        {steps.map(([title, text]) => (
          <li key={title} className="pl-1.5">
            <span className="font-semibold">{title}.</span>{' '}
            <span className="text-soft">{text}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}
