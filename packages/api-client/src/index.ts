/* eslint-disable */
/**
 * GENERATED FILE - do not edit by hand.
 *
 * Source: contracts/openapi.foundation.json
 * Regenerate with: pnpm gen:client
 *
 * A contract change without a regeneration fails the client-drift job.
 */
import {z} from 'zod'

// ---------------------------------------------------------------------------
// Component types
// ---------------------------------------------------------------------------
export type AssignmentCreate = {
  "can_submit"?: boolean
  "location_id"?: string | null
  "region_id"?: string | null
  "scope_type": "region" | "location"
  "user_id": string
}

export type AssignmentOut = {
  "assigned_by": string | null
  "can_submit": boolean
  "created_at": string
  "id": string
  "location_id": string | null
  "region_id": string | null
  "revoked_at": string | null
  "scope_type": "region" | "location"
  "user_id": string
}

export type AssignmentPage = {
  "items": Array<AssignmentOut>
  "next_cursor"?: string | null
}

export type AuditEntry = {
  "action": string
  "actor_id": string | null
  "actor_type": string
  "created_at": string
  "entity_id": string | null
  "entity_type": string
  "id": number
  "metadata": Record<string, unknown>
}

export type AuditLogPage = {
  "items": Array<AuditEntry>
  "next_cursor": string | null
}

export type CompanyRef = {
  "archived"?: boolean
  "company_id": string
  "is_own": boolean
  "name": string
}

export type ComparisonFigures = {
  "companies"?: Array<CompanyRef>
  "features"?: Array<FeatureRow>
  "market_share"?: Record<string, MarketShareFigure>
  "presence"?: Record<string, PresenceFigure>
  "prices"?: Record<string, PriceFigure>
}

export type ComparisonResponse = {
  "compute_error"?: string | null
  "computed_at"?: string | null
  "figures"?: ComparisonFigures | null
  "filters"?: Record<string, unknown>
  "record_counts"?: Record<string, unknown>
  "stale_since"?: string | null
  "state": SnapshotState
  "unconvertible_prices"?: number
}

export type DataFreshnessItem = {
  "oldest_computed_at"?: string | null
  "recomputing"?: boolean
}

export type ExecutiveFigures = {
  "approved_records_added": KpiItem
  "competitors_tracked": KpiItem
  "data_freshness": DataFreshnessItem
  "features_lagging": KpiItem
  "features_leading": KpiItem
  "own_price_index": KpiItem
  "own_share_largest_segment": ShareKpiItem
  "own_vs_competitor_locations": LocationsKpiItem
  "review_queue"?: ReviewQueueItem | null
}

export type ExecutiveResponse = {
  "compute_error"?: string | null
  "computed_at"?: string | null
  "figures"?: ExecutiveFigures | null
  "filters"?: Record<string, unknown>
  "record_counts"?: Record<string, unknown>
  "stale_since"?: string | null
  "state": SnapshotState
  "unconvertible_prices"?: number
}

export type FeatureRow = {
  "cells": Record<string, "holds" | "does_not_hold" | "not_known">
  "feature_id": string
  "own_position": "leads" | "lags" | "level"
}

export type Invitation = {
  "accepted_at": string | null
  "created_at": string
  "email": string
  "expires_at": string
  "id": string
  "invited_by": string | null
  "pending_assignments": Array<PendingAssignment>
  "revoked_at": string | null
  "role": MemberRole
  "status": "pending" | "accepted" | "revoked" | "superseded" | "expired"
  "superseded_by": string | null
}

export type InvitationAccept = {
  "token": string
}

export type InvitationAcceptResult = {
  "outcome": "accepted" | "password_setup_sent" | "sign_in_required"
  "role"?: MemberRole | null
  "tenant_id"?: string | null
}

export type InvitationCreate = {
  "email": string
  "pending_assignments"?: Array<PendingAssignment>
  "role": MemberRole
}

export type InvitationPage = {
  "items": Array<Invitation>
  "next_cursor": string | null
}

export type KpiItem = {
  "link"?: string | null
  "period"?: KpiPeriod | null
  "value"?: number | number | null
}

export type KpiPeriod = {
  "granularity"?: string | null
  "label"?: string | null
  "period_start"?: string | null
}

export type LocationsKpiItem = {
  "competitors"?: number | null
  "link"?: string | null
  "own"?: number | null
  "period"?: KpiPeriod | null
}

export type MagicLinkRequest = {
  "email": string
  "redirect_to": string
}

export type MarketShareFigure = {
  "approved": boolean
  "share_pct"?: number | null
}

export type Member = {
  "created_at": string
  "full_name": string | null
  "role": "owner" | "admin" | "analyst" | "field_supervisor" | "viewer"
  "user_id": string
}

export type MemberPage = {
  "items": Array<Member>
  "next_cursor": string | null
}

export type MemberRole = "owner" | "admin" | "analyst" | "field_supervisor" | "viewer"

export type OwnershipTransfer = {
  "to_user_id": string
}

export type PasswordResetRequest = {
  "email": string
}

export type PendingAssignment = {
  "can_submit"?: boolean
  "location_id"?: string | null
  "region_id"?: string | null
  "scope_type": "region" | "location"
}

export type PresenceFigure = {
  "includes_descendants"?: boolean
  "locations"?: number
  "region_id"?: string | null
}

export type PriceFigure = {
  "avg"?: number | null
  "currency": string
  "index"?: number | null
  "max"?: number | null
  "min"?: number | null
  "records"?: number
  "unconvertible"?: number
}

export type RegionCreate = {
  "country": string
  "name_ar": string
  "name_en": string
  "parent_region_id"?: string | null
}

export type RegionOut = {
  "country": string
  "created_at": string
  "id": string
  "name_ar": string
  "name_en": string
  "parent_region_id": string | null
  "updated_at": string
}

export type RegionPage = {
  "items": Array<RegionOut>
  "next_cursor"?: string | null
}

export type RegionUpdate = {
  "country"?: string | null
  "name_ar"?: string | null
  "name_en"?: string | null
  "parent_region_id"?: string | null
}

export type ReviewQueueItem = {
  "count"?: null
  "href": string
}

export type RoleChange = {
  "role": "owner" | "admin" | "analyst" | "field_supervisor" | "viewer"
}

export type SessionResponse = {
  "access_token": string
  "expires_in": number
  "refresh_token": string
  "token_type": string
  "user": SessionUser
}

export type SessionUser = {
  "id": string
}

export type ShareKpiItem = {
  "link"?: string | null
  "period"?: KpiPeriod | null
  "segment"?: string | null
  "value"?: number | number | null
}

export type SignInRequest = {
  "email": string
  "password": string
}

export type SnapshotState = "fresh" | "stale" | "computing"

export type ValidationProblem = {
  "detail"?: string
  "errors": Array<{
  "code": unknown
  "field": unknown
}>
  "instance": string
  "status": number
  "title": string
  "type": string
}

// ---------------------------------------------------------------------------
// Component schemas (zod)
// ---------------------------------------------------------------------------

export const assignmentCreateSchema = z.object({
  can_submit: z.boolean().optional(),
  location_id: z.union([z.string().uuid(), z.null()]).optional(),
  region_id: z.union([z.string().uuid(), z.null()]).optional(),
  scope_type: z.enum(["region", "location"]),
  user_id: z.string().uuid()
})

export const assignmentOutSchema = z.object({
  assigned_by: z.union([z.string().uuid(), z.null()]),
  can_submit: z.boolean(),
  created_at: z.string(),
  id: z.string().uuid(),
  location_id: z.union([z.string().uuid(), z.null()]),
  region_id: z.union([z.string().uuid(), z.null()]),
  revoked_at: z.union([z.string(), z.null()]),
  scope_type: z.enum(["region", "location"]),
  user_id: z.string().uuid()
})

export const assignmentPageSchema = z.object({
  items: z.array(assignmentOutSchema),
  next_cursor: z.union([z.string(), z.null()]).optional()
})

export const auditEntrySchema = z.object({
  action: z.string(),
  actor_id: z.union([z.string(), z.null()]),
  actor_type: z.string(),
  created_at: z.string(),
  entity_id: z.union([z.string(), z.null()]),
  entity_type: z.string(),
  id: z.number().int(),
  metadata: z.record(z.string(), z.unknown())
})

export const auditLogPageSchema = z.object({
  items: z.array(auditEntrySchema),
  next_cursor: z.union([z.string(), z.null()])
})

export const companyRefSchema = z.object({
  archived: z.boolean().optional(),
  company_id: z.string().uuid(),
  is_own: z.boolean(),
  name: z.string()
})

export const featureRowSchema = z.object({
  cells: z.record(z.string(), z.enum(["holds", "does_not_hold", "not_known"])),
  feature_id: z.string(),
  own_position: z.enum(["leads", "lags", "level"])
})

export const marketShareFigureSchema = z.object({
  approved: z.boolean(),
  share_pct: z.union([z.number(), z.null()]).optional()
})

export const presenceFigureSchema = z.object({
  includes_descendants: z.boolean().optional(),
  locations: z.number().int().optional(),
  region_id: z.union([z.string().uuid(), z.null()]).optional()
})

export const priceFigureSchema = z.object({
  avg: z.union([z.number(), z.null()]).optional(),
  currency: z.string(),
  index: z.union([z.number(), z.null()]).optional(),
  max: z.union([z.number(), z.null()]).optional(),
  min: z.union([z.number(), z.null()]).optional(),
  records: z.number().int().optional(),
  unconvertible: z.number().int().optional()
})

export const comparisonFiguresSchema = z.object({
  companies: z.array(companyRefSchema).optional(),
  features: z.array(featureRowSchema).optional(),
  market_share: z.record(z.string(), marketShareFigureSchema).optional(),
  presence: z.record(z.string(), presenceFigureSchema).optional(),
  prices: z.record(z.string(), priceFigureSchema).optional()
})

export const snapshotStateSchema = z.enum(["fresh", "stale", "computing"])

export const comparisonResponseSchema = z.object({
  compute_error: z.union([z.string(), z.null()]).optional(),
  computed_at: z.union([z.string().datetime(), z.null()]).optional(),
  figures: z.union([comparisonFiguresSchema, z.null()]).optional(),
  filters: z.record(z.string(), z.unknown()).optional(),
  record_counts: z.record(z.string(), z.unknown()).optional(),
  stale_since: z.union([z.string().datetime(), z.null()]).optional(),
  state: snapshotStateSchema,
  unconvertible_prices: z.number().int().optional()
})

export const dataFreshnessItemSchema = z.object({
  oldest_computed_at: z.union([z.string().datetime(), z.null()]).optional(),
  recomputing: z.boolean().optional()
})

export const kpiPeriodSchema = z.object({
  granularity: z.union([z.string(), z.null()]).optional(),
  label: z.union([z.string(), z.null()]).optional(),
  period_start: z.union([z.string(), z.null()]).optional()
})

export const kpiItemSchema = z.object({
  link: z.union([z.string(), z.null()]).optional(),
  period: z.union([kpiPeriodSchema, z.null()]).optional(),
  value: z.union([z.number(), z.number().int(), z.null()]).optional()
})

export const locationsKpiItemSchema = z.object({
  competitors: z.union([z.number().int(), z.null()]).optional(),
  link: z.union([z.string(), z.null()]).optional(),
  own: z.union([z.number().int(), z.null()]).optional(),
  period: z.union([kpiPeriodSchema, z.null()]).optional()
})

export const reviewQueueItemSchema = z.object({
  count: z.null().optional(),
  href: z.string()
})

export const shareKpiItemSchema = z.object({
  link: z.union([z.string(), z.null()]).optional(),
  period: z.union([kpiPeriodSchema, z.null()]).optional(),
  segment: z.union([z.string(), z.null()]).optional(),
  value: z.union([z.number(), z.number().int(), z.null()]).optional()
})

export const executiveFiguresSchema = z.object({
  approved_records_added: kpiItemSchema,
  competitors_tracked: kpiItemSchema,
  data_freshness: dataFreshnessItemSchema,
  features_lagging: kpiItemSchema,
  features_leading: kpiItemSchema,
  own_price_index: kpiItemSchema,
  own_share_largest_segment: shareKpiItemSchema,
  own_vs_competitor_locations: locationsKpiItemSchema,
  review_queue: z.union([reviewQueueItemSchema, z.null()]).optional()
})

export const executiveResponseSchema = z.object({
  compute_error: z.union([z.string(), z.null()]).optional(),
  computed_at: z.union([z.string().datetime(), z.null()]).optional(),
  figures: z.union([executiveFiguresSchema, z.null()]).optional(),
  filters: z.record(z.string(), z.unknown()).optional(),
  record_counts: z.record(z.string(), z.unknown()).optional(),
  stale_since: z.union([z.string().datetime(), z.null()]).optional(),
  state: snapshotStateSchema,
  unconvertible_prices: z.number().int().optional()
})

export const memberRoleSchema = z.enum(["owner", "admin", "analyst", "field_supervisor", "viewer"])

export const pendingAssignmentSchema = z.object({
  can_submit: z.boolean().optional(),
  location_id: z.union([z.string().uuid(), z.null()]).optional(),
  region_id: z.union([z.string().uuid(), z.null()]).optional(),
  scope_type: z.enum(["region", "location"])
})

export const invitationSchema = z.object({
  accepted_at: z.union([z.string().datetime(), z.null()]),
  created_at: z.string().datetime(),
  email: z.string(),
  expires_at: z.string().datetime(),
  id: z.string().uuid(),
  invited_by: z.union([z.string().uuid(), z.null()]),
  pending_assignments: z.array(pendingAssignmentSchema),
  revoked_at: z.union([z.string().datetime(), z.null()]),
  role: memberRoleSchema,
  status: z.enum(["pending", "accepted", "revoked", "superseded", "expired"]),
  superseded_by: z.union([z.string().uuid(), z.null()])
})

export const invitationAcceptSchema = z.object({
  token: z.string()
})

export const invitationAcceptResultSchema = z.object({
  outcome: z.enum(["accepted", "password_setup_sent", "sign_in_required"]),
  role: z.union([memberRoleSchema, z.null()]).optional(),
  tenant_id: z.union([z.string().uuid(), z.null()]).optional()
})

export const invitationCreateSchema = z.object({
  email: z.string(),
  pending_assignments: z.array(pendingAssignmentSchema).optional(),
  role: memberRoleSchema
})

export const invitationPageSchema = z.object({
  items: z.array(invitationSchema),
  next_cursor: z.union([z.string(), z.null()])
})

export const magicLinkRequestSchema = z.object({
  email: z.string(),
  redirect_to: z.string()
})

export const memberSchema = z.object({
  created_at: z.string().datetime(),
  full_name: z.union([z.string(), z.null()]),
  role: z.enum(["owner", "admin", "analyst", "field_supervisor", "viewer"]),
  user_id: z.string().uuid()
})

export const memberPageSchema = z.object({
  items: z.array(memberSchema),
  next_cursor: z.union([z.string(), z.null()])
})

export const ownershipTransferSchema = z.object({
  to_user_id: z.string().uuid()
})

export const passwordResetRequestSchema = z.object({
  email: z.string()
})

export const regionCreateSchema = z.object({
  country: z.string(),
  name_ar: z.string(),
  name_en: z.string(),
  parent_region_id: z.union([z.string().uuid(), z.null()]).optional()
})

export const regionOutSchema = z.object({
  country: z.string(),
  created_at: z.string(),
  id: z.string().uuid(),
  name_ar: z.string(),
  name_en: z.string(),
  parent_region_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string()
})

export const regionPageSchema = z.object({
  items: z.array(regionOutSchema),
  next_cursor: z.union([z.string(), z.null()]).optional()
})

export const regionUpdateSchema = z.object({
  country: z.union([z.string(), z.null()]).optional(),
  name_ar: z.union([z.string(), z.null()]).optional(),
  name_en: z.union([z.string(), z.null()]).optional(),
  parent_region_id: z.union([z.string().uuid(), z.null()]).optional()
})

export const roleChangeSchema = z.object({
  role: z.enum(["owner", "admin", "analyst", "field_supervisor", "viewer"])
})

export const sessionUserSchema = z.object({
  id: z.string().uuid()
})

export const sessionResponseSchema = z.object({
  access_token: z.string(),
  expires_in: z.number().int(),
  refresh_token: z.string(),
  token_type: z.string(),
  user: sessionUserSchema
})

export const signInRequestSchema = z.object({
  email: z.string(),
  password: z.string()
})

export const validationProblemSchema = z.object({
  detail: z.string().optional(),
  errors: z.array(z.object({
  code: z.unknown(),
  field: z.unknown()
})),
  instance: z.string(),
  status: z.number().int(),
  title: z.string(),
  type: z.string()
})

// ---------------------------------------------------------------------------
// Operations
// ---------------------------------------------------------------------------

export interface Operations {
  accept_invitation_invitations_accept_post: {
    method: 'POST'
    path: '/invitations/accept'
    contractStatus: 'stable'
    body: InvitationAccept
    response: InvitationAcceptResult
    responseStatus: 200
  }
  change_member_role_members__user_id__patch: {
    method: 'PATCH'
    path: '/members/{user_id}'
    contractStatus: 'stable'
    pathParams: {
    "user_id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    body: RoleChange
    response: Member
    responseStatus: 200
  }
  comparison_analysis_comparison_get: {
    method: 'GET'
    path: '/analysis/comparison'
    contractStatus: 'draft'
    query: {
    "competitor_ids"?: Array<string>
    "granularity": string
    "period_start": string
    "product_category_id"?: string | null
    "project_id"?: string | null
    "region_id"?: string | null
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: ComparisonResponse
    responseStatus: 200
  }
  create_assignment_assignments_post: {
    method: 'POST'
    path: '/assignments'
    contractStatus: 'stable'
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    body: AssignmentCreate
    response: AssignmentOut
    responseStatus: 201
  }
  create_invitation_invitations_post: {
    method: 'POST'
    path: '/invitations'
    contractStatus: 'stable'
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    body: InvitationCreate
    response: Invitation
    responseStatus: 201
  }
  create_region_regions_post: {
    method: 'POST'
    path: '/regions'
    contractStatus: 'stable'
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    body: RegionCreate
    response: RegionOut
    responseStatus: 201
  }
  delete_region_regions__id__delete: {
    method: 'DELETE'
    path: '/regions/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: unknown
    responseStatus: 204
  }
  executive_dashboard_analysis_dashboard_executive_get: {
    method: 'GET'
    path: '/analysis/dashboard/executive'
    contractStatus: 'draft'
    query: {
    "competitor_ids"?: Array<string>
    "granularity": string
    "period_start": string
    "product_category_id"?: string | null
    "project_id"?: string | null
    "region_id"?: string | null
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: ExecutiveResponse
    responseStatus: 200
  }
  healthz_healthz_get: {
    method: 'GET'
    path: '/healthz'
    contractStatus: 'stable'
    response: Record<string, string>
    responseStatus: 200
  }
  list_assignments_assignments_get: {
    method: 'GET'
    path: '/assignments'
    contractStatus: 'stable'
    query: {
    "cursor"?: string | null
    "include_revoked"?: boolean
    "limit"?: number
    "user_id"?: string | null
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: AssignmentPage
    responseStatus: 200
  }
  list_invitations_invitations_get: {
    method: 'GET'
    path: '/invitations'
    contractStatus: 'stable'
    query: {
    "cursor"?: string | null
    "limit"?: number
    "status"?: "pending" | "accepted" | "revoked" | "superseded" | "expired" | null
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: InvitationPage
    responseStatus: 200
  }
  list_locations_locations_get: {
    method: 'GET'
    path: '/locations'
    contractStatus: 'draft'
    query: {
    "company_id"?: string | null
    "region_id"?: string | null
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  list_members_members_get: {
    method: 'GET'
    path: '/members'
    contractStatus: 'stable'
    query: {
    "cursor"?: string | null
    "limit"?: number
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: MemberPage
    responseStatus: 200
  }
  list_prices_prices_get: {
    method: 'GET'
    path: '/prices'
    contractStatus: 'draft'
    query: {
    "company_id"?: string | null
    "granularity"?: string
    "period_start"?: string | null
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  list_regions_regions_get: {
    method: 'GET'
    path: '/regions'
    contractStatus: 'stable'
    query: {
    "cursor"?: string | null
    "limit"?: number
    "parent_region_id"?: string | null
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: RegionPage
    responseStatus: 200
  }
  magic_link_auth_magic_link_post: {
    method: 'POST'
    path: '/auth/magic-link'
    contractStatus: 'stable'
    body: MagicLinkRequest
    response: unknown
    responseStatus: 204
  }
  password_reset_auth_password_reset_post: {
    method: 'POST'
    path: '/auth/password-reset'
    contractStatus: 'stable'
    body: PasswordResetRequest
    response: unknown
    responseStatus: 204
  }
  read_audit_log_audit_log_get: {
    method: 'GET'
    path: '/audit-log'
    contractStatus: 'stable'
    query: {
    "action"?: string | null
    "cursor"?: string | null
    "entity_id"?: string | null
    "entity_type"?: string | null
    "format"?: string | null
    "from"?: string | null
    "limit"?: string | null
    "to"?: string | null
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: AuditLogPage
    responseStatus: 200
  }
  read_location_locations__location_id__get: {
    method: 'GET'
    path: '/locations/{location_id}'
    contractStatus: 'draft'
    pathParams: {
    "location_id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_me_me_get: {
    method: 'GET'
    path: '/me'
    contractStatus: 'stable'
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_price_prices__price_id__get: {
    method: 'GET'
    path: '/prices/{price_id}'
    contractStatus: 'draft'
    pathParams: {
    "price_id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_tenant_tenant_get: {
    method: 'GET'
    path: '/tenant'
    contractStatus: 'stable'
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  readyz_readyz_get: {
    method: 'GET'
    path: '/readyz'
    contractStatus: 'stable'
    response: Record<string, string>
    responseStatus: 200
  }
  remove_member_members__user_id__delete: {
    method: 'DELETE'
    path: '/members/{user_id}'
    contractStatus: 'stable'
    pathParams: {
    "user_id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: unknown
    responseStatus: 204
  }
  resend_invitation_invitations__id__resend_post: {
    method: 'POST'
    path: '/invitations/{id}/resend'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: Invitation
    responseStatus: 201
  }
  revoke_assignment_assignments__id__delete: {
    method: 'DELETE'
    path: '/assignments/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: unknown
    responseStatus: 204
  }
  revoke_invitation_invitations__id__delete: {
    method: 'DELETE'
    path: '/invitations/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    response: unknown
    responseStatus: 204
  }
  sign_in_auth_sign_in_post: {
    method: 'POST'
    path: '/auth/sign-in'
    contractStatus: 'stable'
    body: SignInRequest
    response: SessionResponse
    responseStatus: 200
  }
  transfer_ownership_members_transfer_ownership_post: {
    method: 'POST'
    path: '/members/transfer-ownership'
    contractStatus: 'stable'
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    body: OwnershipTransfer
    response: unknown
    responseStatus: 204
  }
  update_me_me_patch: {
    method: 'PATCH'
    path: '/me'
    contractStatus: 'stable'
    body: {
  "full_name"?: string
  "last_tenant_id"?: string | null
  "locale"?: "en" | "ar"
  "theme"?: "dark" | "light"
}
    response: Record<string, unknown>
    responseStatus: 200
  }
  update_region_regions__id__patch: {
    method: 'PATCH'
    path: '/regions/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    body: RegionUpdate
    response: RegionOut
    responseStatus: 200
  }
  update_tenant_tenant_patch: {
    method: 'PATCH'
    path: '/tenant'
    contractStatus: 'stable'
    headers?: {
    "X-Tenant-Id"?: string | null
    }
    body: {
  "ai_external_allowed"?: boolean
  "approved_edit_policy"?: "reopen_review" | "allow_with_audit"
  "base_currency"?: string
  "country"?: string
  "default_locale"?: "en" | "ar"
  "name"?: string
  "timezone"?: string
}
    response: Record<string, unknown>
    responseStatus: 200
  }
}

export type OperationId = keyof Operations

/**
 * The request arguments of one operation, DERIVED from `Operations[K]` rather
 * than restated by hand. A query parameter the contract does not declare, or
 * one with the wrong type, is a compile error at the call site instead of a
 * value the API silently ignores.
 *
 * `headers` is the one field that is not the contract's alone: the declared
 * headers keep their types through the intersection, and any further header
 * (an Authorization bearer, a request id) is still accepted.
 */
export type OperationInit<K extends OperationId> = Omit<Operations[K],
  'method' | 'path' | 'contractStatus' | 'response' | 'responseStatus'> & {
  headers?: Record<string, string>
}

export const operationPaths = {
  accept_invitation_invitations_accept_post: {method: 'POST', path: '/invitations/accept'},
  change_member_role_members__user_id__patch: {method: 'PATCH', path: '/members/{user_id}'},
  comparison_analysis_comparison_get: {method: 'GET', path: '/analysis/comparison'},
  create_assignment_assignments_post: {method: 'POST', path: '/assignments'},
  create_invitation_invitations_post: {method: 'POST', path: '/invitations'},
  create_region_regions_post: {method: 'POST', path: '/regions'},
  delete_region_regions__id__delete: {method: 'DELETE', path: '/regions/{id}'},
  executive_dashboard_analysis_dashboard_executive_get: {method: 'GET', path: '/analysis/dashboard/executive'},
  healthz_healthz_get: {method: 'GET', path: '/healthz'},
  list_assignments_assignments_get: {method: 'GET', path: '/assignments'},
  list_invitations_invitations_get: {method: 'GET', path: '/invitations'},
  list_locations_locations_get: {method: 'GET', path: '/locations'},
  list_members_members_get: {method: 'GET', path: '/members'},
  list_prices_prices_get: {method: 'GET', path: '/prices'},
  list_regions_regions_get: {method: 'GET', path: '/regions'},
  magic_link_auth_magic_link_post: {method: 'POST', path: '/auth/magic-link'},
  password_reset_auth_password_reset_post: {method: 'POST', path: '/auth/password-reset'},
  read_audit_log_audit_log_get: {method: 'GET', path: '/audit-log'},
  read_location_locations__location_id__get: {method: 'GET', path: '/locations/{location_id}'},
  read_me_me_get: {method: 'GET', path: '/me'},
  read_price_prices__price_id__get: {method: 'GET', path: '/prices/{price_id}'},
  read_tenant_tenant_get: {method: 'GET', path: '/tenant'},
  readyz_readyz_get: {method: 'GET', path: '/readyz'},
  remove_member_members__user_id__delete: {method: 'DELETE', path: '/members/{user_id}'},
  resend_invitation_invitations__id__resend_post: {method: 'POST', path: '/invitations/{id}/resend'},
  revoke_assignment_assignments__id__delete: {method: 'DELETE', path: '/assignments/{id}'},
  revoke_invitation_invitations__id__delete: {method: 'DELETE', path: '/invitations/{id}'},
  sign_in_auth_sign_in_post: {method: 'POST', path: '/auth/sign-in'},
  transfer_ownership_members_transfer_ownership_post: {method: 'POST', path: '/members/transfer-ownership'},
  update_me_me_patch: {method: 'PATCH', path: '/me'},
  update_region_regions__id__patch: {method: 'PATCH', path: '/regions/{id}'},
  update_tenant_tenant_patch: {method: 'PATCH', path: '/tenant'},
} as const satisfies Record<OperationId, {method: string; path: string}>

// ---------------------------------------------------------------------------
// The client
// ---------------------------------------------------------------------------

/**
 * A non-2xx answer from the API. The body is handed over untouched: turning a
 * `problem+json` body into a typed error belongs to the wrapper in
 * `apps/web/src/lib/api/`, which owns that concern and nothing else.
 */
export class ApiHttpError extends Error {
  constructor(
    readonly status: number,
    readonly body: unknown
  ) {
    super(`The API answered ${status}`)
    this.name = 'ApiHttpError'
  }
}

export type ApiClientOptions = {
  baseUrl: string
  fetch?: typeof globalThis.fetch
  headers?: Record<string, string>
}

export class ApiClient {
  readonly #options: ApiClientOptions

  constructor(options: ApiClientOptions) {
    this.#options = options
  }

  async call<K extends OperationId>(
    operation: K,
    init?: OperationInit<K>,
  ): Promise<Operations[K]['response']> {
    const spec = operationPaths[operation]
    const fetchImpl = this.#options.fetch ?? globalThis.fetch

    // The public signature is typed by the contract; the body works with a
    // widened view of it, because Operations[K] stays unresolved while K is
    // generic and its fields cannot be indexed yet.
    const args = init as {
      query?: Record<string, unknown>
      pathParams?: Record<string, unknown>
      body?: unknown
      headers?: Record<string, string>
    } | undefined

    let path: string = spec.path
    for (const [key, value] of Object.entries(args?.pathParams ?? {})) {
      path = path.replace(`{${key}}`, encodeURIComponent(String(value)))
    }

    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(args?.query ?? {})) {
      if (value === undefined || value === null) continue
      if (Array.isArray(value)) {
        for (const item of value) params.append(key, String(item))
      } else {
        params.append(key, String(value))
      }
    }
    const search = params.toString()

    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...this.#options.headers,
      ...args?.headers
    }

    if (args?.body !== undefined) headers['Content-Type'] = 'application/json'

    const response = await fetchImpl(
      `${this.#options.baseUrl}${path}${search ? `?${search}` : ''}`,
      {
        method: spec.method,
        headers,
        body: args?.body === undefined ? undefined : JSON.stringify(args.body)
      }
    )

    if (!response.ok) {
      let body: unknown = null
      try {
        body = await response.json()
      } catch {
        // A body that is not JSON is still an answer; it is handed over as null.
      }
      throw new ApiHttpError(response.status, body)
    }

    if (response.status === 204) return undefined as unknown as Operations[K]['response']
    return (await response.json()) as Operations[K]['response']
  }
}
