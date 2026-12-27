import { clsx, type ClassValue } from 'clsx'
import { extendTailwindMerge } from 'tailwind-merge'

/** The account sizes and corners of design/tokens.json, so they are not read as colours. */
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: ['xs', 'sm', 'base', 'lg', 'question', 'xl', 'area-phone', 'area'].map(
        (size) => `account-${size}`
      ),
      radius: ['field', 'group', 'panel', 'sheet', 'button'].map((corner) => `account-${corner}`)
    }
  }
})

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs))
}
