'use client'

import { useEffect, useRef } from 'react'

import { Logo } from '@/components/brand/logo'
import { eyeTransform, type Look } from '@/components/brand/logo-look'

import { LogoTile } from './account-logo'

/** Up and aside, as in the approved design (T012). */
const AWAY: Look = [-0.8, -0.9]
/** The mouse this many logo heights away turns the eyes as far as they go. */
const FULL_TURN = 2
const within = (value: number) => Math.max(-1, Math.min(1, value))

/**
 * The sign-in logo (spec 002 T033; spec 015 FR-075): the only place its eyes
 * move. They follow the mouse, and look away while the password field has the
 * focus, shown or hidden. They rest when the visitor prefers reduced motion,
 * the tab is hidden or the logo is off screen. Only the eyes are repainted, so
 * the page's layout never moves.
 */
export function SignInLogo() {
  const wrap = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const root = wrap.current
    if (!root) return
    const eyes = [...root.querySelectorAll('[data-eye]')]
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    const stop = new AbortController()
    let mouse: { x: number; y: number } | null = null
    let away = false
    let onScreen = true
    let frame = 0

    function look(): Look | null {
      if (motion.matches || document.hidden || !onScreen) return null
      if (away) return AWAY
      if (!mouse) return null
      const box = root!.getBoundingClientRect()
      const turn = box.height * FULL_TURN
      return [
        within((mouse.x - box.x - box.width / 2) / turn),
        within((mouse.y - box.y - box.height / 2) / turn)
      ]
    }
    const draw = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const to = look()
        eyes.forEach((eye, index) => {
          if (to) eye.setAttribute('transform', eyeTransform(index, to))
          else eye.removeAttribute('transform')
        })
      })
    }
    const onFocus = () => {
      const field = document.activeElement
      away = field instanceof HTMLInputElement && field.name === 'password'
      draw()
    }

    const observer = new IntersectionObserver((entries) => {
      onScreen = entries.at(-1)!.isIntersecting
      draw()
    })
    observer.observe(root)
    const options = { signal: stop.signal, passive: true }
    motion.addEventListener('change', draw, options)
    document.addEventListener('visibilitychange', draw, options)
    document.addEventListener('focusin', onFocus, options)
    // During focusout nothing has the focus yet: ask again once it has settled.
    document.addEventListener('focusout', () => setTimeout(onFocus), options)
    window.addEventListener(
      'pointermove',
      (event) => {
        if (event.pointerType !== 'mouse') return
        mouse = { x: event.clientX, y: event.clientY }
        draw()
      },
      options
    )
    return () => {
      stop.abort()
      observer.disconnect()
      cancelAnimationFrame(frame)
    }
  }, [])

  return (
    <LogoTile className="dark:rounded-account-sheet">
      <div ref={wrap}>
        <Logo name="LCCS" className="h-auto w-67.5 sm:w-80 dark:w-55 dark:sm:w-65" />
      </div>
    </LogoTile>
  )
}
