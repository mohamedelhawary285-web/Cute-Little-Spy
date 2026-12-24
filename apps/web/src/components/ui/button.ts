import { cn } from '@/lib/utils'

/** The look of a button, for a button or a link (design canvas, 24 Dec 2026). */
export function buttonClass(look: 'primary' | 'outline' | 'text', className?: string): string {
  return cn(
    'inline-flex cursor-pointer items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-semibold',
    'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foreground disabled:cursor-wait',
    look === 'text'
      ? 'min-h-8 font-normal text-foreground underline underline-offset-4'
      : 'min-h-11 border border-input px-4',
    look === 'primary' && 'bg-primary text-primary-foreground',
    look === 'outline' && 'text-foreground hover:bg-muted',
    className
  )
}
