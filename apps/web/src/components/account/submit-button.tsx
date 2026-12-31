import { Icon } from '@/components/ui/icon'

import { accountButton } from './account-ui'

/** While it works the button keeps its place and focus, and says so. */
export function SubmitButton({
  pending,
  label,
  working = label,
  look = 'primary'
}: {
  pending: boolean
  label: string
  working?: string
  look?: 'primary' | 'quiet'
}) {
  return (
    <button
      type="submit"
      aria-disabled={pending || undefined}
      className={accountButton(pending ? 'quiet' : look, 'w-full')}
    >
      {pending ? <Icon name="busy" className="size-5" /> : null}
      {pending ? working : label}
    </button>
  )
}
