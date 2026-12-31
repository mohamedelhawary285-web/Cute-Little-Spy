import { render } from '@testing-library/react'
import { NextIntlClientProvider } from 'next-intl'
import type { ReactNode } from 'react'

import en from '../../../../messages/en.json'
import { FormTeamProvider } from '../form-team'

/** The team of the page every form here is drawn on. */
export const TEAM = 'team-1'

/** jsdom has no modal dialogs and no object addresses; these stand in. */
export function standIns() {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function () {
    this.open = false
    this.dispatchEvent(new Event('close'))
  }
  URL.createObjectURL = () => 'blob:preview'
  URL.revokeObjectURL = () => {}
}

export const show = (ui: ReactNode) =>
  render(
    <NextIntlClientProvider locale="en" messages={en}>
      <FormTeamProvider id={TEAM}>{ui}</FormTeamProvider>
    </NextIntlClientProvider>
  )

export function pictureFile(name: string, size = 10): File {
  const file = new File(['x'], name, { type: 'image/png' })
  Object.defineProperty(file, 'size', { value: size })
  return file
}
