'use client'

import { useLocale, useTranslations } from 'next-intl'
import { useEffect, useId, useRef, useState, type ReactNode, type SyntheticEvent } from 'react'

import { accountButton } from '@/components/account/account-ui'
import { EmailField, Fields } from '@/components/account/fields'
import { ProblemAlert } from '@/components/account/problem-alert'
import { SubmitButton } from '@/components/account/submit-button'
import type { Role } from '@/lib/admin/access'
import { invite } from '@/lib/admin/invitation-actions'
import {
  EMAIL_LOCALES,
  readInvite,
  refused,
  type Answer,
  type Problem,
  type Refusal
} from '@/lib/admin/invitations'
import type { RegionRow } from '@/lib/admin/region-tree'
import { cn } from '@/lib/utils'

import { AdminDialog, BOX, CloseCorner, DialogButtons, RADIO } from './admin-dialog'
import { useRefusalWords, type Notice, type Team } from './invitation-words'
import { PlannedRegions, type Chosen } from './planned-regions'

const EMAIL_PROBLEMS: readonly Problem[] = ['address', 'exists', 'member']
/** Each language by its own name, in both languages. */
const LANGUAGES = { en: 'English', ar: 'العربية' }

function Choices({
  legend,
  describedBy,
  children
}: {
  legend: string
  describedBy?: string
  children: ReactNode
}) {
  return (
    <fieldset aria-describedby={describedBy} className="min-w-0">
      <legend className="mb-2 font-semibold">{legend}</legend>
      {children}
    </fieldset>
  )
}

/**
 * Invites one address with one role (spec 002 T047; FR-014, FR-017). No role is
 * chosen in advance. What was typed survives a refusal, which is why the form
 * is sent by script. Only a Field Supervisor gets regions (T078, FR-018).
 */
export function InvitationDialog({
  team,
  roles,
  regions,
  onClose,
  onNotice
}: {
  team: Team
  roles: Role[]
  regions: Promise<RegionRow[] | null>
  onClose: () => void
  onNotice: (notice: Notice) => void
}) {
  const t = useTranslations('Admin.invitations')
  const role = useTranslations('Account.roles')
  const words = useRefusalWords(team)
  const id = useId()
  const locale = useLocale()
  const dialog = useRef<HTMLDialogElement>(null)
  const form = useRef<HTMLFormElement>(null)
  const [pending, setPending] = useState(false)
  const [last, setLast] = useState<{ refusal: Refusal; email: string } | null>(null)
  const [as, setAs] = useState<Role | null>(null)
  const [chosen, setChosen] = useState<Chosen>(new Map())

  const problems = last?.refusal.problems ?? []
  const emailProblem = problems.find((problem) => EMAIL_PROBLEMS.includes(problem))
  const roleProblem = problems.includes('role')
  const formProblem = problems.find((p) => p !== emailProblem && p !== 'role' && p !== 'regions')
  const languages = locale === 'ar' ? [...EMAIL_LOCALES].reverse() : EMAIL_LOCALES

  useEffect(() => {
    form.current?.querySelector<HTMLElement>('[name="email"]')?.focus()
  }, [])
  useEffect(() => {
    // The first field that is wrong, once its message is there to be read with it.
    if (last) {
      form.current
        ?.querySelector<HTMLElement>('[aria-invalid="true"], [data-invalid] input')
        ?.focus()
    }
  }, [last])

  const forget = (gone: readonly Problem[]) =>
    setLast((before) => {
      if (!before?.refusal.problems.some((problem) => gone.includes(problem))) return before
      const left = before.refusal.problems.filter((problem) => !gone.includes(problem))
      return left.length ? { ...before, refusal: { ...before.refusal, problems: left } } : null
    })

  async function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    const data = new FormData(event.currentTarget)
    data.set('tenant', team.id)
    const email = String(data.get('email') ?? '').trim()
    const read = readInvite(data)
    if ('problems' in read) {
      setLast({ refusal: read, email })
      return
    }
    setLast(null)
    setPending(true)
    const answer: Answer = await invite(data).catch(() => refused('unknown'))
    setPending(false)
    if ('done' in answer) {
      onNotice({ done: 'invited', email })
      dialog.current?.close()
    } else if (dialog.current?.open) {
      setLast({ refusal: answer, email })
    } else {
      // Closed while it was being sent: the page says it instead.
      onNotice({ refusal: answer, email })
    }
  }

  return (
    <AdminDialog
      ref={dialog}
      size="form"
      title={t('invite')}
      subtitle={t.rich('inviteTo', { team: () => <bdi>{team.name}</bdi> })}
      onClose={onClose}
      corner={<CloseCorner label={t('close')} onClose={() => dialog.current?.close()} />}
    >
      <form ref={form} onSubmit={send} noValidate className="flex flex-col gap-5.5">
        <div className="flex flex-col gap-4">
          <Fields invalid={Boolean(emailProblem)}>
            <EmailField
              autoComplete="off"
              readOnly={pending}
              invalid={Boolean(emailProblem)}
              describedBy={emailProblem ? `${id}-email` : undefined}
              onEdit={() => forget(EMAIL_PROBLEMS)}
            />
          </Fields>
          {last && emailProblem ? (
            <ProblemAlert id={`${id}-email`} text={words(emailProblem, last)} />
          ) : null}
        </div>

        <div className="flex flex-col gap-4">
          <Choices legend={t('columns.role')} describedBy={roleProblem ? `${id}-role` : undefined}>
            <div
              data-invalid={roleProblem || undefined}
              className={cn(
                BOX,
                'divide-y divide-border',
                roleProblem && 'border-2 border-foreground'
              )}
            >
              {roles.map((name) => (
                <label
                  key={name}
                  className="group flex cursor-pointer items-center gap-3 px-4 py-2"
                >
                  <input
                    type="radio"
                    name="role"
                    value={name}
                    // What is being sent stays on the page, with its answer.
                    onClick={(event) => {
                      if (pending) event.preventDefault()
                    }}
                    onChange={() => {
                      setAs(name)
                      forget(['role', 'regions'])
                    }}
                    className={RADIO}
                  />
                  <span className="flex flex-col leading-snug rtl:leading-relaxed">
                    <span className="group-has-checked:font-semibold">{role(name)}</span>
                    <span className="text-account-sm text-muted-foreground">
                      {' '}
                      {t(`can.${name}`)}
                    </span>
                  </span>
                </label>
              ))}
            </div>
          </Choices>
          {roleProblem ? <ProblemAlert id={`${id}-role`} text={t('problems.role')} /> : null}
        </div>

        {as === 'field_supervisor' ? (
          <PlannedRegions
            regions={regions}
            chosen={chosen}
            onChange={(next) => {
              setChosen(next)
              forget(['regions'])
            }}
            problem={problems.includes('regions') ? t('problems.regions') : null}
          />
        ) : null}

        <Choices legend={t('language')}>
          <div className="flex gap-3">
            {languages.map((language) => (
              <label
                key={language}
                lang={language}
                className={cn(
                  BOX,
                  'flex min-h-12.5 flex-1 cursor-pointer items-center gap-3 px-4 py-1 has-checked:font-semibold'
                )}
              >
                <input
                  type="radio"
                  name="locale"
                  value={language}
                  defaultChecked={language === team.defaultLocale}
                  className={RADIO}
                />
                {LANGUAGES[language]}
              </label>
            ))}
          </div>
        </Choices>

        {last && formProblem ? <ProblemAlert text={words(formProblem, last)} /> : null}
        <DialogButtons>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            className={accountButton('quiet')}
          >
            {t('cancel')}
          </button>
          <div>
            <SubmitButton pending={pending} label={t('send')} working={t('sending')} />
          </div>
        </DialogButtons>
      </form>
    </AdminDialog>
  )
}
