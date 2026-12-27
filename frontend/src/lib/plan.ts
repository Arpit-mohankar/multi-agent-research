import type { Plan } from './types'

/** Exchange a claim with a left-out topic, so nothing is lost and it can be undone. */
export function swap(plan: Plan, finding: number, topic: number): Plan {
  const old = plan.findings[finding]
  const { topic: _name, ...chosen } = plan.left_out[topic]
  return {
    ...plan,
    findings: plan.findings.map((f, i) => (i === finding ? chosen : f)),
    left_out: plan.left_out.map((t, i) => (i === topic ? { ...old, topic: old.text } : t)),
  }
}

/** A removed claim is listed as left out, so the report can say it isn't covered. */
export function removeFinding(plan: Plan, finding: number): Plan {
  const old = plan.findings[finding]
  return {
    ...plan,
    findings: plan.findings.filter((_, i) => i !== finding),
    left_out: [...plan.left_out, { ...old, topic: old.text }],
  }
}
