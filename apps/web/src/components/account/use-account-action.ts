'use client'

import { unstable_rethrow } from 'next/navigation'
import { useCallback, useRef, useState, useTransition } from 'react'

import type { AccountState } from '@/lib/account/actions'

import { stamped } from './problem-alert'

/** Of an answer only the step it led to: a refusal does not go back one. */
const stepOf = (last: AccountState | null): AccountState | null =>
  last?.step ? { step: last.step } : null

/**
 * Runs an account action and keeps its answer. One at a time: every request
 * counts towards the visitor's tries, so a second press sends nothing. The last
 * refusal goes as soon as something new is typed or sent.
 */
export function useAccountAction() {
  const [state, setState] = useState<AccountState | null>(null)
  const [pending, start] = useTransition()
  const busy = useRef(false)

  function run(action: (form: FormData) => Promise<AccountState>, form: FormData) {
    if (busy.current) return
    busy.current = true
    setState((last) => (last?.sent ? last : stepOf(last)))
    start(async () => {
      try {
        const answer = stamped(await action(form))
        setState((last) => (answer.step ? answer : { ...stepOf(last), ...answer }))
      } catch (cause) {
        // A redirect (it worked) travels as an error and is not one.
        unstable_rethrow(cause)
        setState((last) => ({ ...stepOf(last), problem: 'unavailable' }))
      } finally {
        busy.current = false
      }
    })
  }

  const edited = useCallback(() => setState((last) => (last?.problem ? stepOf(last) : last)), [])
  return { state, pending, run, edited }
}
