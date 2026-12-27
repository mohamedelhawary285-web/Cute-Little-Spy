'use client'

import { unstable_rethrow } from 'next/navigation'
import { useCallback, useRef, useState, useTransition } from 'react'

import type { AccountState } from '@/lib/account/actions'

import { stamped } from './problem-alert'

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
    setState((last) => (last?.sent ? last : null))
    start(async () => {
      try {
        setState(stamped(await action(form)))
      } catch (cause) {
        // A redirect (it worked) travels as an error and is not one.
        unstable_rethrow(cause)
        setState({ problem: 'unavailable' })
      } finally {
        busy.current = false
      }
    })
  }

  const edited = useCallback(() => setState((last) => (last?.problem ? null : last)), [])
  return { state, pending, run, edited }
}
