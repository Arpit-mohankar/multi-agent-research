// The shapes of the API's answers. They follow backend/app/api.py and backend/app/types.py.

export type Status =
  'planning' | 'waiting' | 'running' | 'done' | 'refused' | 'failed' | 'cancelled' | 'expired'

export type Finding = { text: string; search_for: string; search_against: string }
export type LeftOutTopic = Finding & { topic: string }

export type Plan = {
  question: string
  kind: 'choice' | 'open'
  findings: Finding[]
  left_out: LeftOutTopic[]
}

export type Evidence = {
  finding: number // position in the plan, from 0
  supports: boolean
  point: string
  quote: string
  table_heading?: string // missing in reports from before 28 December 2026
  url: string
  title: string
  published: string | null
  score: number // 1 to 4
}

export type VerdictName = 'holds_up' | 'mixed' | 'does_not_hold_up' | 'not_enough_evidence'
export type Confidence = 'high' | 'medium' | 'low'

export type Verdict = {
  finding: number
  verdict: VerdictName
  confidence: Confidence
  reason: string
}

export type Sentence = { text: string; evidence: number[] } // numbers from 1

export type Report = {
  question: string
  plan: Plan
  answer: Sentence[]
  details: Record<string, Sentence[]>
  judgement: { verdicts: Verdict[]; conclusion: string; confidence: Confidence } | null
  evidence: Evidence[]
  would_change: string
  notes: string[]
}

export type Used = { searches: number; ai_calls: number; seconds: number; cost_usd: string }

export type QuestionRow = {
  id: string
  text: string
  status: Status
  parent_id: string | null
  created_at: string
}

export type FollowUp = {
  id: string
  text: string
  status: Status
  problem: string
  report: Report | null
  used: Used
  created_at: string
}

export type Question = QuestionRow & {
  problem: string
  plan: Plan | null
  report: Report | null
  used: Used
  follow_ups: FollowUp[]
  follow_ups_left: number
  is_shared: boolean
}

export type SharedReport = { id: string; text: string; created_at: string; report: Report }

export type Step = {
  id: number
  follow_up_id: string | null
  seconds: number
  who: string
  text: string
  details: {
    query?: string
    pages?: { title: string; url: string }[]
    kept?: {
      quote: string
      table_heading?: string
      url: string
      supports: boolean
      score: number
    }[]
    rejected?: { quote: string; reason: string; url?: string }[]
    removed?: { sentence: string; reason: string }[]
    concern?: string
    verdicts?: Verdict[]
  }
}

export type Site = {
  google_client_id: string
  dev_login: boolean
  contact_email: string
  tracing: boolean
  questions_per_user: number
  examples: { id: string; text: string }[]
}

export type User = { name: string; email: string; questions_left: number }
