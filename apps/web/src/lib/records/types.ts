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

/** The pages a company has. */
export const COMPANY_TABS = ['products', 'branches', 'campaigns'] as const
/** Those a Field Supervisor may not open, and so does not see (D66). */
export const tabsFor = (canAnalyse: boolean) =>
  COMPANY_TABS.filter((tab) => canAnalyse || tab !== 'campaigns')

/** Offered in a form; the customer's own and the record's own are added. */
export const CURRENCIES = ['SAR', 'AED', 'BHD', 'EGP', 'EUR', 'KWD', 'OMR', 'QAR', 'USD']

/** Where a competitor can be from; the customer's own country is added. */
export const COUNTRIES = ['SA', 'AE', 'BH', 'EG', 'JO', 'KW', 'OM', 'QA']

export const MECHANICS = ['discount', 'bundle', 'gift', 'other'] as const
export type Mechanic = (typeof MECHANICS)[number]
/** Something a form can point to. */
export type Choice = { id: string; name: string }

export const companyHref = (id: string, tab: (typeof COMPANY_TABS)[number] = 'products') =>
  `/app/competitors/${id}/${tab}`

export const UUID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i

/** An area branches belong to. */
export type Region = { id: string; name: string; country: string }

/** The largest picture the API takes (D70). */
export const MAX_PICTURE_BYTES = 10 * 1024 * 1024

/** What `POST /api/pictures` answers: a key under `Records.pictures.refused`, or the id. */
export type PictureAnswer = { id: string; sent: boolean } | { code: string }
