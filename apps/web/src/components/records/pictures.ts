import { MAX_PICTURE_BYTES, type PictureAnswer } from '@/lib/records/types'

/** A chosen file with what someone writes about it, before it is sent. */
export type PictureDraft = {
  key: string
  file: File
  preview: string
  text: string
  day: string
  /** A key under `Records.pictures.refused`. */
  problem?: string
}

export type PictureSubject = { location_id: string } | { product_id: string }

let count = 0
export function draftsOf(files: Iterable<File>): PictureDraft[] {
  return [...files].map((file) => ({
    key: `picture-${count++}`,
    file,
    preview: URL.createObjectURL(file),
    text: '',
    day: '',
    problem: file.size > MAX_PICTURE_BYTES ? 'tooLarge' : undefined
  }))
}

export const forget = (drafts: ReadonlyArray<PictureDraft>) =>
  drafts.forEach((d) => URL.revokeObjectURL(d.preview))

/** The drafts with "describe it" on those without words, or null when all have some. */
export function undescribed(drafts: ReadonlyArray<PictureDraft>): PictureDraft[] | null {
  if (drafts.every((d) => d.text.trim())) return null
  return drafts.map((d) => ({ ...d, problem: d.text.trim() ? d.problem : 'text' }))
}

/**
 * Sends each picture on its own, so one that is refused does not stop the
 * others (US13 scenario 4). Returns the refused ones with their reasons.
 */
export async function sendPictures(
  drafts: ReadonlyArray<PictureDraft>,
  subject: PictureSubject,
  locale: string,
  /** What the form says it was drawn for; the upload is refused elsewhere (R12). */
  tenant: string
): Promise<{ refused: PictureDraft[]; sent: boolean }> {
  const refused: PictureDraft[] = []
  let sent = true
  // The upload address is outside proxy.ts, which renews an old session, so a
  // page that was open for an hour asks for an ordinary page first.
  await fetch(`/${locale}`, { method: 'HEAD' }).catch(() => null)
  // In the address, because the server passes the body on without reading it.
  const address = `/api/pictures?${new URLSearchParams({ tenant })}`
  for (const draft of drafts) {
    let answer: PictureAnswer
    if (draft.file.size > MAX_PICTURE_BYTES) answer = { code: 'tooLarge' }
    else {
      const form = new FormData()
      form.set('alt_text', draft.text.trim())
      form.set('taken_on', draft.day)
      for (const [name, id] of Object.entries(subject)) form.set(name, id)
      form.set('file', draft.file)
      try {
        answer = await (await fetch(address, { method: 'POST', body: form })).json()
      } catch {
        answer = { code: 'unknown' }
      }
    }
    if ('code' in answer) refused.push({ ...draft, problem: answer.code })
    else {
      forget([draft])
      sent &&= answer.sent
    }
  }
  return { refused, sent }
}
