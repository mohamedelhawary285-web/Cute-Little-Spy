/**
 * Region assignments for the mock API (spec 002 T018; contracts/http-api.md).
 *
 * The tenant id's first word sets who is asking, as in `mock-records.mjs`:
 *
 *   supervisor-*  a Field Supervisor with three regions, one of them view only
 *   unassigned-*  a Field Supervisor without a region
 *   dropped-*     a Field Supervisor whose regions do not load
 *   viewer-*      refused, as the API refuses that role
 *   uninvited-*, arabic-*, unloaded-*, delayed-*, limited-*, lost-*, outrun-*
 *                 an Owner, for the invitations page (mock-admin.mjs)
 *   anything else reads every row, as Owner, Admin and Analyst do
 */

const ROLES = {
  owner: 'owner',
  admin: 'admin',
  viewer: 'viewer',
  supervisor: 'field_supervisor',
  unassigned: 'field_supervisor',
  dropped: 'field_supervisor',
  uninvited: 'owner',
  arabic: 'owner',
  unloaded: 'owner',
  delayed: 'owner',
  limited: 'owner',
  lost: 'owner',
  outrun: 'owner'
}

const modeOf = (tenant) => tenant.split('-')[0]
/** Who `/me` says is signed in, by role: the first member of it (`mock-admin.mjs`). */
export const MEMBER_IDS = {
  owner: 'a0000000-0000-4000-8000-000000000001',
  admin: 'a0000000-0000-4000-8000-000000000003',
  analyst: 'a0000000-0000-4000-8000-000000000004',
  field_supervisor: 'cccccccc-0000-4000-8000-000000000001',
  viewer: 'a0000000-0000-4000-8000-000000000006'
}
export const roleOf = (tenant) => ROLES[modeOf(tenant)] ?? 'analyst'

const assignment = (n, region_name_en, region_name_ar, can_submit) => ({
  id: `dddddddd-0000-4000-8000-00000000000${n}`,
  user_id: 'cccccccc-0000-4000-8000-000000000001',
  scope_type: 'region',
  region_id: `eeeeeeee-0000-4000-8000-00000000000${n}`,
  region_name_en,
  region_name_ar,
  location_id: null,
  can_submit,
  assigned_by: null,
  created_at: '2026-12-01T09:00:00Z',
  revoked_at: null
})
// Sentinel names on purpose: real place names also occur in the app's own
// copy and timezone strings, which would make the refused-page check in
// my-area.spec.ts ("no region name in the HTML") fail on words that never
// came from an assignment.
const ASSIGNMENTS = [
  assignment(1, 'Sentinel North', 'منطقة سينتيل الشمالية', true),
  assignment(2, 'Sentinel West', 'منطقة سينتيل الغربية', false),
  assignment(3, 'Sentinel East', 'منطقة سينتيل الشرقية', true)
]

/** `[status, body]`, `[status, slug]` for a refusal, or null when not ours. */
export function answerRegions(method, url, tenant) {
  if (method !== 'GET' || url.pathname !== '/assignments') return null
  const mode = modeOf(tenant)
  if (mode === 'dropped') return [500, 'internal_error']
  if (roleOf(tenant) === 'viewer') return [403, 'forbidden']
  return [200, { items: mode === 'unassigned' ? [] : ASSIGNMENTS, next_cursor: null }]
}
