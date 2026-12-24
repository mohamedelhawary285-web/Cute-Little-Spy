/** What a form gets back from a server action (src/lib/records/actions.ts). */
export type SaveState =
  | { status: 'saved'; /** False when it stayed a draft. */ sent: boolean }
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

/** The pages a company has. Branches and campaigns join with their stories. */
export const COMPANY_TABS = ['products'] as const

export const companyHref = (id: string, tab: (typeof COMPANY_TABS)[number] = 'products') =>
  `/app/competitors/${id}/${tab}`

export const UUID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i
