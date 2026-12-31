'use client'

import {
  useCallback,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
  type RefObject
} from 'react'

import { ProblemAlert } from '@/components/account/problem-alert'
import { Icon } from '@/components/ui/icon'

/** What the boards of the administration pages have in common. */

/** The one dialog that is open, the last message, and where the focus goes. */
export function useBoardState<Open, Notice>() {
  const [open, setOpen] = useState<Open | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const opener = useRef<HTMLElement | null>(null)
  const noticeRef = useRef<HTMLDivElement>(null)

  const keepFocus = useCallback(() => {
    // After the page has changed: only then is it known whether the focus went.
    setTimeout(() => {
      if (document.activeElement === document.body) noticeRef.current?.focus()
    })
  }, [])

  const show = useCallback((from: HTMLElement, next: Open) => {
    opener.current = from
    setNotice(null)
    setOpen(next)
  }, [])

  const close = useCallback(() => {
    setOpen(null)
    // Said again here, because Safari does not focus a button that is pressed.
    if (opener.current?.isConnected) opener.current.focus()
    keepFocus()
  }, [keepFocus])

  return { open, notice, noticeRef, setNotice, show, close, keepFocus }
}

/** Around controls that go once they have done their work, perhaps with the focus. */
export function useKeptFocus<T extends HTMLElement>(keepFocus: () => void) {
  const box = useRef<T>(null)
  useLayoutEffect(() => {
    const here = box.current
    return () => {
      if (here?.contains(document.activeElement)) keepFocus()
    }
  }, [keepFocus])
  return box
}

/** What the last press did. The status is always there, so that it is read out. */
export function NoticeSlot({
  ref,
  done,
  problem
}: {
  ref: RefObject<HTMLDivElement | null>
  done: ReactNode
  problem: ReactNode
}) {
  return (
    <div ref={ref} tabIndex={-1} className="outline-none">
      <div role="status">
        {done ? (
          <p className="mt-5 flex items-start gap-2 rounded-account-group bg-muted px-4 py-3.5 text-account-sm font-semibold lg:mt-7">
            <Icon name="done" className="mt-0.5 size-5" />
            <span>{done}</span>
          </p>
        ) : null}
      </div>
      {problem ? (
        <div className="mt-5 lg:mt-7">
          <ProblemAlert text={problem} />
        </div>
      ) : null}
    </div>
  )
}
