/**
 * An amount as someone typed it, as the decimal text the API takes, or null.
 *
 * Arabic and Persian digits and separators are read. A comma counts only where
 * it separates thousands: "44,5" could be 44.5 or a slip for 445, so it is
 * refused instead of guessed.
 */
export function readAmount(typed: string): string | null {
  const plain = typed
    .trim()
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0))
    .replace(/٫/g, '.')
    .replace(/٬/g, ',')
  if (!/^(\d+|\d{1,3}(,\d{3})+)(\.\d{1,4})?$/.test(plain)) return null
  const amount = plain.replace(/,/g, '')
  return amount.split('.')[0]!.length <= 14 ? amount : null
}

/** A website as someone typed it, as a whole web address, or null. */
export function readWebsite(typed: string): string | null {
  const plain = typed.trim()
  const address = /^[a-z][a-z\d+.-]*:/i.test(plain) ? plain : `https://${plain}`
  if (/\s/.test(plain) || !URL.canParse(address)) return null
  const { protocol, hostname, username } = new URL(address)
  const web = protocol === 'https:' || protocol === 'http:'
  return web && !username && /[^.]\.[^.]/.test(hostname) ? address : null
}
