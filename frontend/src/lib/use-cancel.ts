import { useState } from 'react'
import { api, type ApiError } from './api'
import type { Question } from './types'

export function useCancel(question: Question, reload: () => Promise<void>) {
  const [error, setError] = useState('')
  const [cancelling, setCancelling] = useState(false)
  const cancel = async () => {
    setCancelling(true)
    setError('')
    try {
      await api(`/api/questions/${question.id}/cancel`, 'POST')
      await reload()
    } catch (e) {
      setError((e as ApiError).message)
      setCancelling(false)
    }
  }
  return { cancel, cancelling, error }
}
