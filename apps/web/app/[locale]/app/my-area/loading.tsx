import { useTranslations } from 'next-intl'

import { AreaMain } from '@/components/account/area-parts'

export default function MyAreaLoading() {
  const t = useTranslations('MyArea')
  return (
    <AreaMain>
      <p role="status" className="sr-only">
        {t('loading')}
      </p>
      {['h-8 w-2/5', 'h-4 w-3/5', 'h-13', 'h-13'].map((size, index) => (
        <div key={index} aria-hidden="true" className={`rounded-account-field bg-muted ${size}`} />
      ))}
    </AreaMain>
  )
}
