import { useTranslations } from 'next-intl'

/** What a page shows from the click until its records are there. */
export function PageLoading() {
  const t = useTranslations('States')
  return (
    <main className="flex flex-col gap-8 px-4 py-8 lg:px-12 lg:py-10">
      <p role="status" className="sr-only">
        {t('loading')}
      </p>
      {['w-3/5', 'w-2/3', 'w-1/2'].map((width) => (
        <div key={width} aria-hidden="true" className="flex flex-col gap-2">
          <div className={`h-4 bg-muted ${width}`} />
          <div className="h-3 w-1/4 bg-muted" />
        </div>
      ))}
    </main>
  )
}
