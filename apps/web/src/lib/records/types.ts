/** What a form gets back from a server action (src/lib/records/actions.ts). */
export type SaveState =
  | { status: 'saved'; /** False when it stayed a draft. */ sent: boolean; id?: string }
  | {
      status: 'error'
      /** Field name to a key under `Records.fieldErrors.<field>`. */
      fields: Record<string, string>
      /** A key under `Records.errors`, for what no field explains. */
      code: string | null
    }

export type Company = { id: string; name: string; isOwn: boolean }

export const SOURCE_KINDS = ['store_visit', 'website', 'campaign', 'flyer', 'other'] as const
export type SourceKind = (typeof SOURCE_KINDS)[number]

/** The pages a company has. Campaigns join with their story. */
export const COMPANY_TABS = ['products', 'branches'] as const

export const companyHref = (id: string, tab: (typeof COMPANY_TABS)[number] = 'products') =>
  `/app/competitors/${id}/${tab}`

export const UUID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i

/** An area branches belong to. */
export type Region = { id: string; name: string; country: string }

/** The largest picture the API takes (D70). */
export const MAX_PICTURE_BYTES = 10 * 1024 * 1024

/** What `POST /api/pictures` answers: a key under `Records.pictures.refused`, or the id. */
export type PictureAnswer = { id: string; sent: boolean } | { code: string }
