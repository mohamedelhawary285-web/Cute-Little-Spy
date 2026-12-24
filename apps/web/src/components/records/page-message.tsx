import { useTranslations } from 'next-intl'
import type { ReactNode } from 'react'

import { Logo } from '@/components/brand/logo'
import { buttonClass } from '@/components/ui/button'

/** Something is missing or went wrong: what happened, and what to do now. */
export function PageMessage({
  title,
  text,
  level = 2,
  logo,
  alert,
  children
}: {
  title: string
  text: string
  /** 1 when this is all the page has. */
  level?: 1 | 2
  /** Only for an empty page or one that cannot be opened (ui-contract §5). */
  logo?: boolean
  alert?: boolean
  children?: ReactNode
}) {
  const Heading = level === 1 ? 'h1' : 'h2'
  return (
    <div role={alert ? 'alert' : undefined} className="flex flex-col items-start gap-4">
      {logo ? (
        <div className="bg-logo-tile px-6 py-4">
          <Logo name={null} />
        </div>
      ) : null}
      <div>
        <Heading className="text-lg font-semibold">{title}</Heading>
        <p>{text}</p>
      </div>
      {children}
    </div>
  )
}

/** A read that failed. Loading the same address again is the whole remedy. */
export function LoadFailed({ forbidden, again }: { forbidden: boolean; again: string }) {
  const t = useTranslations('Records.page')
  return forbidden ? (
    <PageMessage level={1} logo title={t('forbidden')} text={t('forbiddenText')} />
  ) : (
    <PageMessage level={1} alert title={t('failed')} text={t('failedText')}>
      {/* A plain link on purpose: it asks the server for the whole page again. */}
      <a href={again} className={buttonClass('primary')}>
        {t('again')}
      </a>
    </PageMessage>
  )
}
