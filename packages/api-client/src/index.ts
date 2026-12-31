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
  "region_name_ar": string | null
  "region_name_en": string | null
  "revoked_at": string | null
  "scope_type": "region" | "location"
  "user_id": string
}

export type AssignmentPage = {
  "items": Array<AssignmentOut>
  "next_cursor": string | null
}

export type AuditEntry = {
  "action": string
  "actor_erased": boolean
  "actor_id": string | null
  "actor_name": string | null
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

export type Branch = {
  "address": string | null
  "id": string
  "lat": number | null
  "latest_picture_on": string | null
  "lng": number | null
  "name": string
  "nearest": NearestBranch | null
  "pictures": number
  "review_state": string
}

export type BranchCounts = {
  "own": number
  "records": number
  "unplaced": number
}

export type BranchList = {
  "items": Array<Branch>
  "own": Array<OwnBranch>
  "unplaced": number
}

export type BulkApproveResult = {
  "approved": number
}

export type Campaign = {
  "channel": string
  "company_id": string
  "confidence": string | null
  "created_at": string
  "currency": string | null
  "description": string | null
  "ends_on": string | null
  "id": string
  "method": string
  "name": string
  "objective": string | null
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "spend_estimate": string | null
  "starts_on": string
  "updated_at": string
}

export type CampaignCounts = {
  "records": number
  "upcoming": number
}

export type CampaignPage = {
  "items": Array<Campaign>
  "next_cursor": string | null
  "total"?: number | null
}

export type ChangeText = {
  "amount"?: string | null
  "currency"?: string | null
  "direction"?: "up" | "down" | null
  "location_id"?: string | null
  "name": string
  "product_id"?: string | null
}

export type Company = {
  "archived_at": string | null
  "confidence": string | null
  "country": string | null
  "created_at": string
  "id": string
  "kind": "own" | "competitor"
  "method": string
  "name": string
  "notes": string | null
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "updated_at": string
  "website": string | null
}

export type CompanyFigures = {
  "branches": number
  "id": string
  "latest_price_change": LatestPriceChange | null
  "name": string
  "products": number
  "running_campaigns": number
}

export type CompanyPage = {
  "items": Array<Company>
  "next_cursor": string | null
  "total"?: number | null
}

export type CompanyRef = {
  "archived"?: boolean
  "company_id": string
  "is_own": boolean
  "name": string
}

export type CompanyWork = {
  "awaiting_branches": number
  "awaiting_campaigns": number
  "awaiting_products": number
  "branches_without_location": number
  "id": string
  "name": string
  "products_without_price": number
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

export type ConfirmRequest = {
  "token_hash": string
  "type": "email" | "recovery"
}

export type CurrentPrice = {
  "amount": string
  "currency": string
  "effective_from": string
  "id": string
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

export type Feature = {
  "confidence": string | null
  "created_at": string
  "description": string | null
  "holds": boolean
  "id": string
  "method": string
  "name": string
  "product_id": string
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "updated_at": string
}

export type FeaturePage = {
  "items": Array<Feature>
  "next_cursor": string | null
  "total"?: number | null
}

export type FeatureRow = {
  "cells": Record<string, "holds" | "does_not_hold" | "not_known">
  "feature_id": string
  "own_position": "leads" | "lags" | "level"
}

export type FxRate = {
  "confidence": string | null
  "created_at": string
  "currency": string
  "id": string
  "method": string
  "rate_to_base": string
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "updated_at": string
  "valid_from": string
}

export type FxRatePage = {
  "items": Array<FxRate>
  "next_cursor": string | null
  "total"?: number | null
}

export type Headcount = {
  "as_of": string
  "company_id": string
  "confidence": string | null
  "count": number
  "created_at": string
  "id": string
  "method": string
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "updated_at": string
}

export type HeadcountPage = {
  "items": Array<Headcount>
  "next_cursor": string | null
  "total"?: number | null
}

export type Invitation = {
  "accepted_at": string | null
  "created_at": string
  "email": string
  "email_erased": boolean
  "email_status": "sending" | "sent" | "failed"
  "expires_at": string
  "id": string
  "invited_by": string | null
  "invited_by_name": string | null
  "locale": "en" | "ar"
  "pending_assignments": Array<PendingAssignment>
  "revoked_at": string | null
  "role": MemberRole
  "skipped_regions": number
  "status": "pending" | "accepted" | "revoked" | "superseded" | "expired"
  "superseded_by": string | null
}

export type InvitationAccept = {
  "email"?: string | null
  "full_name"?: string | null
  "password"?: string | null
  "token": string
}

export type InvitationAcceptResult = {
  "outcome": "accepted" | "account_required" | "sign_in_required"
  "role"?: MemberRole | null
  "session"?: SessionResponse | null
  "tenant_id"?: string | null
}

export type InvitationCreate = {
  "email": string
  "locale"?: "en" | "ar" | null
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

export type LatestChange = {
  "company": string
  "company_id": string
  "id": string
  "kind": "price" | "campaign" | "branch" | "picture"
  "on": string
  "text_data": ChangeText
}

export type LatestPriceChange = {
  "change": string
  "change_pct": string | null
  "currency": string
  "on": string
  "product": string
  "product_id": string
}

export type Location = {
  "address": string | null
  "company_id": string | null
  "confidence": string | null
  "country": string
  "created_at": string
  "id": string
  "lat": number | null
  "long": number | null
  "method": string
  "name": string
  "region_id": string
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "updated_at": string
}

export type LocationsKpiItem = {
  "competitors"?: number | null
  "link"?: string | null
  "own"?: number | null
  "period"?: KpiPeriod | null
}

export type MagicLinkRequest = {
  "email": string
  "redirect_to"?: string | null
}

export type MarketShare = {
  "category": string | null
  "category_id": string | null
  "confidence": string | null
  "created_at": string
  "id": string
  "method": string
  "period": string
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "subject_company_id": string | null
  "subject_product_id": string | null
  "subject_region_id": string | null
  "updated_at": string
  "value": string
}

export type MarketShareFigure = {
  "approved": boolean
  "share_pct"?: number | null
}

export type MarketSharePage = {
  "items": Array<MarketShare>
  "next_cursor": string | null
  "total"?: number | null
}

export type MarketSummary = {
  "as_of": string
  "companies": Array<CompanyFigures>
  "competitor_branches": BranchCounts
  "latest_changes": Array<LatestChange>
  "month": string
  "price_changes": PriceChangeCounts
  "running_campaigns": CampaignCounts
  "work"?: Work | null
}

export type Member = {
  "assignment_count": number
  "created_at": string
  "email": string | null
  "full_name": string | null
  "role": "owner" | "admin" | "analyst" | "field_supervisor" | "viewer"
  "user_id": string
}

export type MemberPage = {
  "items": Array<Member>
  "next_cursor": string | null
}

export type MemberRole = "owner" | "admin" | "analyst" | "field_supervisor" | "viewer"

export type Messaging = {
  "channel": string
  "confidence": string | null
  "content": string
  "created_at": string
  "id": string
  "method": string
  "product_id": string
  "published_at": string | null
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "updated_at": string
}

export type MessagingPage = {
  "items": Array<Messaging>
  "next_cursor": string | null
  "total"?: number | null
}

export type NearestBranch = {
  "branch_id": string
  "metres": number
  "name": string
}

export type OwnBranch = {
  "id": string
  "lat": number
  "lng": number
  "name": string
}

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

export type PreviousPrice = {
  "amount": string
  "currency": string
}

export type Price = {
  "amount": string
  "confidence": string | null
  "created_at": string
  "currency": string
  "effective_from": string
  "id": string
  "method": string
  "product_id": string
  "review_state": string
  "source_kind": "store_visit" | "website" | "campaign" | "flyer" | "other" | null
  "source_locator": string | null
  "source_upload_id": string | null
  "updated_at": string
}

export type PriceChange = {
  "amount": string
  "change": string
  "change_pct": string | null
  "company": string
  "company_id": string
  "currency": string
  "effective_from": string
  "id": string
  "previous_amount": string
  "product": string
  "product_id": string
}

export type PriceChangeCounts = {
  "down": number
  "records": number
  "up": number
}

export type PriceChangePage = {
  "items": Array<PriceChange>
  "next_cursor": string | null
  "total": number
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

export type PriceHistoryItem = {
  "amount": string
  "change": string | null
  "change_pct": string | null
  "currency": string
  "effective_from": string
  "id": string
  "is_current": boolean
  "previous": PreviousPrice | null
  "source_kind": "store_visit" | "website" | "campaign" | "flyer" | "other" | null
  "source_locator": string | null
  "upcoming": boolean
}

export type PriceHistoryPage = {
  "items": Array<PriceHistoryItem>
  "next_cursor": string | null
  "total": number
}

export type PricedProduct = {
  "category": string | null
  "category_id": string | null
  "id": string
  "name": string
  "review_state": string
  "sku": string
}

export type Problem = {
  "detail"?: string
  "instance": string
  "status": number
  "title": string
  "type": string
}

export type Product = {
  "category": string | null
  "category_id": string | null
  "company_id": string
  "confidence": string | null
  "created_at": string
  "id": string
  "method": string
  "name": string
  "review_state": string
  "sku": string
  "source_locator": string | null
  "source_upload_id": string | null
  "updated_at": string
}

export type ProductCategory = {
  "id": string
  "name": string
}

export type ProductCategoryPage = {
  "items": Array<ProductCategory>
  "next_cursor": string | null
}

export type ProductPage = {
  "items": Array<Product>
  "next_cursor": string | null
  "total"?: number | null
}

export type ProductPricePage = {
  "items": Array<ProductPriceRow>
  "next_cursor": string | null
  "total": number
}

export type ProductPriceRow = {
  "awaiting_review": boolean
  "change": string | null
  "change_pct": string | null
  "current": CurrentPrice | null
  "previous": PreviousPrice | null
  "product": PricedProduct
}

export type Promotion = {
  "campaign_id": string | null
  "company_id": string
  "confidence": string | null
  "created_at": string
  "currency": string | null
  "ends_on": string | null
  "id": string
  "location_id": string | null
  "mechanic": "discount" | "bundle" | "gift" | "other"
  "method": string
  "product_id": string | null
  "region_id": string | null
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "starts_on": string
  "title": string
  "updated_at": string
  "value": string | null
  "value_kind": "percent" | "amount" | null
}

export type PromotionPage = {
  "items": Array<Promotion>
  "next_cursor": string | null
  "total"?: number | null
}

export type QueueItem = {
  "confidence": string | null
  "created_at": string
  "dimension": string
  "id": string
  "method": string
  "source_locator": string | null
  "state": string
  "submitted_at": string | null
  "submitted_by": string | null
  "updated_at": string
}

export type QueuePage = {
  "items": Array<QueueItem>
  "next_cursor": string | null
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
  "next_cursor": string | null
}

export type RegionUpdate = {
  "country"?: string | null
  "name_ar"?: string | null
  "name_en"?: string | null
  "parent_region_id"?: string | null
}

export type Review = {
  "body": string | null
  "confidence": string | null
  "created_at": string
  "id": string
  "method": string
  "product_id": string
  "rating": number
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "title": string | null
  "updated_at": string
}

export type ReviewPage = {
  "items": Array<Review>
  "next_cursor": string | null
  "total"?: number | null
}

export type ReviewQueueItem = {
  "count"?: null
  "href": string
}

export type RoleChange = {
  "expected_role"?: "owner" | "admin" | "analyst" | "field_supervisor" | "viewer" | null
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
  "overall"?: boolean
  "period"?: KpiPeriod | null
  "segment"?: string | null
  "value"?: number | number | null
}

export type SignInRequest = {
  "email": string
  "password": string
}

export type SnapshotState = "fresh" | "stale" | "computing"

export type StoreImage = {
  "alt_text": string | null
  "confidence": string | null
  "created_at": string
  "id": string
  "location_id": string | null
  "method": string
  "product_id": string | null
  "review_state": string
  "source_locator": string | null
  "source_upload_id": string | null
  "src": string | null
  "taken_on": string | null
  "updated_at": string
  "url": string | null
}

export type StoreImagePage = {
  "items": Array<StoreImage>
  "next_cursor": string | null
  "total"?: number | null
}

export type TransitionResult = {
  "review_state": string
}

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

export type Work = {
  "awaiting_companies": number
  "awaiting_elsewhere": number
  "awaiting_review": number
  "branches_without_location": number
  "companies": Array<CompanyWork>
  "products_without_price": number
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
  region_name_ar: z.union([z.string(), z.null()]),
  region_name_en: z.union([z.string(), z.null()]),
  revoked_at: z.union([z.string(), z.null()]),
  scope_type: z.enum(["region", "location"]),
  user_id: z.string().uuid()
})

export const assignmentPageSchema = z.object({
  items: z.array(assignmentOutSchema),
  next_cursor: z.union([z.string(), z.null()])
})

export const auditEntrySchema = z.object({
  action: z.string(),
  actor_erased: z.boolean(),
  actor_id: z.union([z.string(), z.null()]),
  actor_name: z.union([z.string(), z.null()]),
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

export const nearestBranchSchema = z.object({
  branch_id: z.string().uuid(),
  metres: z.number(),
  name: z.string()
})

export const branchSchema = z.object({
  address: z.union([z.string(), z.null()]),
  id: z.string().uuid(),
  lat: z.union([z.number(), z.null()]),
  latest_picture_on: z.union([z.string(), z.null()]),
  lng: z.union([z.number(), z.null()]),
  name: z.string(),
  nearest: z.union([nearestBranchSchema, z.null()]),
  pictures: z.number().int(),
  review_state: z.string()
})

export const branchCountsSchema = z.object({
  own: z.number().int(),
  records: z.number().int(),
  unplaced: z.number().int()
})

export const ownBranchSchema = z.object({
  id: z.string().uuid(),
  lat: z.number(),
  lng: z.number(),
  name: z.string()
})

export const branchListSchema = z.object({
  items: z.array(branchSchema),
  own: z.array(ownBranchSchema),
  unplaced: z.number().int()
})

export const bulkApproveResultSchema = z.object({
  approved: z.number().int()
})

export const campaignSchema = z.object({
  channel: z.string(),
  company_id: z.string().uuid(),
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  currency: z.union([z.string(), z.null()]),
  description: z.union([z.string(), z.null()]),
  ends_on: z.union([z.string(), z.null()]),
  id: z.string().uuid(),
  method: z.string(),
  name: z.string(),
  objective: z.union([z.string(), z.null()]),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  spend_estimate: z.union([z.string(), z.null()]),
  starts_on: z.string(),
  updated_at: z.string()
})

export const campaignCountsSchema = z.object({
  records: z.number().int(),
  upcoming: z.number().int()
})

export const campaignPageSchema = z.object({
  items: z.array(campaignSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const changeTextSchema = z.object({
  amount: z.union([z.string(), z.null()]).optional(),
  currency: z.union([z.string(), z.null()]).optional(),
  direction: z.union([z.enum(["up", "down"]), z.null()]).optional(),
  location_id: z.union([z.string().uuid(), z.null()]).optional(),
  name: z.string(),
  product_id: z.union([z.string().uuid(), z.null()]).optional()
})

export const companySchema = z.object({
  archived_at: z.union([z.string(), z.null()]),
  confidence: z.union([z.string(), z.null()]),
  country: z.union([z.string(), z.null()]),
  created_at: z.string(),
  id: z.string().uuid(),
  kind: z.enum(["own", "competitor"]),
  method: z.string(),
  name: z.string(),
  notes: z.union([z.string(), z.null()]),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string(),
  website: z.union([z.string(), z.null()])
})

export const latestPriceChangeSchema = z.object({
  change: z.string(),
  change_pct: z.union([z.string(), z.null()]),
  currency: z.string(),
  on: z.string(),
  product: z.string(),
  product_id: z.string().uuid()
})

export const companyFiguresSchema = z.object({
  branches: z.number().int(),
  id: z.string().uuid(),
  latest_price_change: z.union([latestPriceChangeSchema, z.null()]),
  name: z.string(),
  products: z.number().int(),
  running_campaigns: z.number().int()
})

export const companyPageSchema = z.object({
  items: z.array(companySchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const companyRefSchema = z.object({
  archived: z.boolean().optional(),
  company_id: z.string().uuid(),
  is_own: z.boolean(),
  name: z.string()
})

export const companyWorkSchema = z.object({
  awaiting_branches: z.number().int(),
  awaiting_campaigns: z.number().int(),
  awaiting_products: z.number().int(),
  branches_without_location: z.number().int(),
  id: z.string().uuid(),
  name: z.string(),
  products_without_price: z.number().int()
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

export const confirmRequestSchema = z.object({
  token_hash: z.string(),
  type: z.enum(["email", "recovery"])
})

export const currentPriceSchema = z.object({
  amount: z.string(),
  currency: z.string(),
  effective_from: z.string(),
  id: z.string().uuid()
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
  overall: z.boolean().optional(),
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

export const featureSchema = z.object({
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  description: z.union([z.string(), z.null()]),
  holds: z.boolean(),
  id: z.string().uuid(),
  method: z.string(),
  name: z.string(),
  product_id: z.string().uuid(),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string()
})

export const featurePageSchema = z.object({
  items: z.array(featureSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const fxRateSchema = z.object({
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  currency: z.string(),
  id: z.string().uuid(),
  method: z.string(),
  rate_to_base: z.string(),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string(),
  valid_from: z.string()
})

export const fxRatePageSchema = z.object({
  items: z.array(fxRateSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const headcountSchema = z.object({
  as_of: z.string(),
  company_id: z.string().uuid(),
  confidence: z.union([z.string(), z.null()]),
  count: z.number().int(),
  created_at: z.string(),
  id: z.string().uuid(),
  method: z.string(),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string()
})

export const headcountPageSchema = z.object({
  items: z.array(headcountSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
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
  email_erased: z.boolean(),
  email_status: z.enum(["sending", "sent", "failed"]),
  expires_at: z.string().datetime(),
  id: z.string().uuid(),
  invited_by: z.union([z.string().uuid(), z.null()]),
  invited_by_name: z.union([z.string(), z.null()]),
  locale: z.enum(["en", "ar"]),
  pending_assignments: z.array(pendingAssignmentSchema),
  revoked_at: z.union([z.string().datetime(), z.null()]),
  role: memberRoleSchema,
  skipped_regions: z.number().int(),
  status: z.enum(["pending", "accepted", "revoked", "superseded", "expired"]),
  superseded_by: z.union([z.string().uuid(), z.null()])
})

export const invitationAcceptSchema = z.object({
  email: z.union([z.string(), z.null()]).optional(),
  full_name: z.union([z.string(), z.null()]).optional(),
  password: z.union([z.string(), z.null()]).optional(),
  token: z.string()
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

export const invitationAcceptResultSchema = z.object({
  outcome: z.enum(["accepted", "account_required", "sign_in_required"]),
  role: z.union([memberRoleSchema, z.null()]).optional(),
  session: z.union([sessionResponseSchema, z.null()]).optional(),
  tenant_id: z.union([z.string().uuid(), z.null()]).optional()
})

export const invitationCreateSchema = z.object({
  email: z.string(),
  locale: z.union([z.enum(["en", "ar"]), z.null()]).optional(),
  pending_assignments: z.array(pendingAssignmentSchema).optional(),
  role: memberRoleSchema
})

export const invitationPageSchema = z.object({
  items: z.array(invitationSchema),
  next_cursor: z.union([z.string(), z.null()])
})

export const latestChangeSchema = z.object({
  company: z.string(),
  company_id: z.string().uuid(),
  id: z.string().uuid(),
  kind: z.enum(["price", "campaign", "branch", "picture"]),
  on: z.string(),
  text_data: changeTextSchema
})

export const locationSchema = z.object({
  address: z.union([z.string(), z.null()]),
  company_id: z.union([z.string().uuid(), z.null()]),
  confidence: z.union([z.string(), z.null()]),
  country: z.string(),
  created_at: z.string(),
  id: z.string().uuid(),
  lat: z.union([z.number(), z.null()]),
  long: z.union([z.number(), z.null()]),
  method: z.string(),
  name: z.string(),
  region_id: z.string().uuid(),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string()
})

export const magicLinkRequestSchema = z.object({
  email: z.string(),
  redirect_to: z.union([z.string(), z.null()]).optional()
})

export const marketShareSchema = z.object({
  category: z.union([z.string(), z.null()]),
  category_id: z.union([z.string().uuid(), z.null()]),
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  id: z.string().uuid(),
  method: z.string(),
  period: z.string(),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  subject_company_id: z.union([z.string().uuid(), z.null()]),
  subject_product_id: z.union([z.string().uuid(), z.null()]),
  subject_region_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string(),
  value: z.string()
})

export const marketSharePageSchema = z.object({
  items: z.array(marketShareSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const priceChangeCountsSchema = z.object({
  down: z.number().int(),
  records: z.number().int(),
  up: z.number().int()
})

export const workSchema = z.object({
  awaiting_companies: z.number().int(),
  awaiting_elsewhere: z.number().int(),
  awaiting_review: z.number().int(),
  branches_without_location: z.number().int(),
  companies: z.array(companyWorkSchema),
  products_without_price: z.number().int()
})

export const marketSummarySchema = z.object({
  as_of: z.string().datetime(),
  companies: z.array(companyFiguresSchema),
  competitor_branches: branchCountsSchema,
  latest_changes: z.array(latestChangeSchema),
  month: z.string(),
  price_changes: priceChangeCountsSchema,
  running_campaigns: campaignCountsSchema,
  work: z.union([workSchema, z.null()]).optional()
})

export const memberSchema = z.object({
  assignment_count: z.number().int(),
  created_at: z.string().datetime(),
  email: z.union([z.string(), z.null()]),
  full_name: z.union([z.string(), z.null()]),
  role: z.enum(["owner", "admin", "analyst", "field_supervisor", "viewer"]),
  user_id: z.string().uuid()
})

export const memberPageSchema = z.object({
  items: z.array(memberSchema),
  next_cursor: z.union([z.string(), z.null()])
})

export const messagingSchema = z.object({
  channel: z.string(),
  confidence: z.union([z.string(), z.null()]),
  content: z.string(),
  created_at: z.string(),
  id: z.string().uuid(),
  method: z.string(),
  product_id: z.string().uuid(),
  published_at: z.union([z.string(), z.null()]),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string()
})

export const messagingPageSchema = z.object({
  items: z.array(messagingSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const ownershipTransferSchema = z.object({
  to_user_id: z.string().uuid()
})

export const passwordResetRequestSchema = z.object({
  email: z.string()
})

export const previousPriceSchema = z.object({
  amount: z.string(),
  currency: z.string()
})

export const priceSchema = z.object({
  amount: z.string(),
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  currency: z.string(),
  effective_from: z.string(),
  id: z.string().uuid(),
  method: z.string(),
  product_id: z.string().uuid(),
  review_state: z.string(),
  source_kind: z.union([z.enum(["store_visit", "website", "campaign", "flyer", "other"]), z.null()]),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string()
})

export const priceChangeSchema = z.object({
  amount: z.string(),
  change: z.string(),
  change_pct: z.union([z.string(), z.null()]),
  company: z.string(),
  company_id: z.string().uuid(),
  currency: z.string(),
  effective_from: z.string(),
  id: z.string().uuid(),
  previous_amount: z.string(),
  product: z.string(),
  product_id: z.string().uuid()
})

export const priceChangePageSchema = z.object({
  items: z.array(priceChangeSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.number().int()
})

export const priceHistoryItemSchema = z.object({
  amount: z.string(),
  change: z.union([z.string(), z.null()]),
  change_pct: z.union([z.string(), z.null()]),
  currency: z.string(),
  effective_from: z.string(),
  id: z.string().uuid(),
  is_current: z.boolean(),
  previous: z.union([previousPriceSchema, z.null()]),
  source_kind: z.union([z.enum(["store_visit", "website", "campaign", "flyer", "other"]), z.null()]),
  source_locator: z.union([z.string(), z.null()]),
  upcoming: z.boolean()
})

export const priceHistoryPageSchema = z.object({
  items: z.array(priceHistoryItemSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.number().int()
})

export const pricedProductSchema = z.object({
  category: z.union([z.string(), z.null()]),
  category_id: z.union([z.string().uuid(), z.null()]),
  id: z.string().uuid(),
  name: z.string(),
  review_state: z.string(),
  sku: z.string()
})

export const problemSchema = z.object({
  detail: z.string().optional(),
  instance: z.string(),
  status: z.number().int(),
  title: z.string(),
  type: z.string()
})

export const productSchema = z.object({
  category: z.union([z.string(), z.null()]),
  category_id: z.union([z.string().uuid(), z.null()]),
  company_id: z.string().uuid(),
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  id: z.string().uuid(),
  method: z.string(),
  name: z.string(),
  review_state: z.string(),
  sku: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  updated_at: z.string()
})

export const productCategorySchema = z.object({
  id: z.string().uuid(),
  name: z.string()
})

export const productCategoryPageSchema = z.object({
  items: z.array(productCategorySchema),
  next_cursor: z.union([z.string(), z.null()])
})

export const productPageSchema = z.object({
  items: z.array(productSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const productPriceRowSchema = z.object({
  awaiting_review: z.boolean(),
  change: z.union([z.string(), z.null()]),
  change_pct: z.union([z.string(), z.null()]),
  current: z.union([currentPriceSchema, z.null()]),
  previous: z.union([previousPriceSchema, z.null()]),
  product: pricedProductSchema
})

export const productPricePageSchema = z.object({
  items: z.array(productPriceRowSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.number().int()
})

export const promotionSchema = z.object({
  campaign_id: z.union([z.string().uuid(), z.null()]),
  company_id: z.string().uuid(),
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  currency: z.union([z.string(), z.null()]),
  ends_on: z.union([z.string(), z.null()]),
  id: z.string().uuid(),
  location_id: z.union([z.string().uuid(), z.null()]),
  mechanic: z.enum(["discount", "bundle", "gift", "other"]),
  method: z.string(),
  product_id: z.union([z.string().uuid(), z.null()]),
  region_id: z.union([z.string().uuid(), z.null()]),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  starts_on: z.string(),
  title: z.string(),
  updated_at: z.string(),
  value: z.union([z.string(), z.null()]),
  value_kind: z.union([z.enum(["percent", "amount"]), z.null()])
})

export const promotionPageSchema = z.object({
  items: z.array(promotionSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const queueItemSchema = z.object({
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  dimension: z.string(),
  id: z.string().uuid(),
  method: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  state: z.string(),
  submitted_at: z.union([z.string(), z.null()]),
  submitted_by: z.union([z.string(), z.null()]),
  updated_at: z.string()
})

export const queuePageSchema = z.object({
  items: z.array(queueItemSchema),
  next_cursor: z.union([z.string(), z.null()])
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
  next_cursor: z.union([z.string(), z.null()])
})

export const regionUpdateSchema = z.object({
  country: z.union([z.string(), z.null()]).optional(),
  name_ar: z.union([z.string(), z.null()]).optional(),
  name_en: z.union([z.string(), z.null()]).optional(),
  parent_region_id: z.union([z.string().uuid(), z.null()]).optional()
})

export const reviewSchema = z.object({
  body: z.union([z.string(), z.null()]),
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  id: z.string().uuid(),
  method: z.string(),
  product_id: z.string().uuid(),
  rating: z.number().int(),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  title: z.union([z.string(), z.null()]),
  updated_at: z.string()
})

export const reviewPageSchema = z.object({
  items: z.array(reviewSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const roleChangeSchema = z.object({
  expected_role: z.union([z.enum(["owner", "admin", "analyst", "field_supervisor", "viewer"]), z.null()]).optional(),
  role: z.enum(["owner", "admin", "analyst", "field_supervisor", "viewer"])
})

export const signInRequestSchema = z.object({
  email: z.string(),
  password: z.string()
})

export const storeImageSchema = z.object({
  alt_text: z.union([z.string(), z.null()]),
  confidence: z.union([z.string(), z.null()]),
  created_at: z.string(),
  id: z.string().uuid(),
  location_id: z.union([z.string().uuid(), z.null()]),
  method: z.string(),
  product_id: z.union([z.string().uuid(), z.null()]),
  review_state: z.string(),
  source_locator: z.union([z.string(), z.null()]),
  source_upload_id: z.union([z.string().uuid(), z.null()]),
  src: z.union([z.string(), z.null()]),
  taken_on: z.union([z.string(), z.null()]),
  updated_at: z.string(),
  url: z.union([z.string(), z.null()])
})

export const storeImagePageSchema = z.object({
  items: z.array(storeImageSchema),
  next_cursor: z.union([z.string(), z.null()]),
  total: z.union([z.number().int(), z.null()]).optional()
})

export const transitionResultSchema = z.object({
  review_state: z.string()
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
  bulk_approve_reviews_bulk_approve_post: {
    method: 'POST'
    path: '/reviews/bulk-approve'
    contractStatus: 'draft'
    body: {
  "confidence_min": number | string
  "dimension": string
}
    response: BulkApproveResult
    responseStatus: 200
  }
  change_member_role_members__user_id__patch: {
    method: 'PATCH'
    path: '/members/{user_id}'
    contractStatus: 'stable'
    pathParams: {
    "user_id": string
    }
    body: RoleChange
    response: Member
    responseStatus: 200
  }
  comparison_analysis_comparison_get: {
    method: 'GET'
    path: '/analysis/comparison'
    contractStatus: 'stable'
    query: {
    "competitor_ids"?: Array<string>
    "granularity": string
    "period_start": string
    "product_category_id"?: string | null
    "project_id"?: string | null
    "region_id"?: string | null
    }
    response: ComparisonResponse
    responseStatus: 200
  }
  confirm_auth_confirm_post: {
    method: 'POST'
    path: '/auth/confirm'
    contractStatus: 'stable'
    body: ConfirmRequest
    response: SessionResponse
    responseStatus: 200
  }
  create_assignment_assignments_post: {
    method: 'POST'
    path: '/assignments'
    contractStatus: 'stable'
    body: AssignmentCreate
    response: AssignmentOut
    responseStatus: 201
  }
  create_campaign_campaigns_post: {
    method: 'POST'
    path: '/campaigns'
    contractStatus: 'stable'
    body: {
  "channel": string
  "company_id": string
  "confidence"?: number | string | null
  "currency"?: string | null
  "description"?: string | null
  "ends_on"?: string | null
  "method"?: "manual" | "mapped" | "ai"
  "name": string
  "objective"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "spend_estimate"?: number | string | null
  "starts_on": string
}
    response: Campaign
    responseStatus: 201
  }
  create_company_companies_post: {
    method: 'POST'
    path: '/companies'
    contractStatus: 'stable'
    body: {
  "confidence"?: number | string | null
  "country"?: string | null
  "kind": "own" | "competitor"
  "method"?: "manual" | "mapped" | "ai"
  "name": string
  "notes"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "website"?: string | null
}
    response: Company
    responseStatus: 201
  }
  create_feature_features_post: {
    method: 'POST'
    path: '/features'
    contractStatus: 'stable'
    body: {
  "confidence"?: number | string | null
  "description"?: string | null
  "holds"?: boolean
  "method"?: "manual" | "mapped" | "ai"
  "name": string
  "product_id": string
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Feature
    responseStatus: 201
  }
  create_fx_rate_fx_rates_post: {
    method: 'POST'
    path: '/fx-rates'
    contractStatus: 'stable'
    body: {
  "confidence"?: number | string | null
  "currency": string
  "expected_base_currency": string
  "method"?: "manual" | "mapped" | "ai"
  "rate_to_base": number | string
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "valid_from": string
}
    response: FxRate
    responseStatus: 201
  }
  create_headcount_headcount_post: {
    method: 'POST'
    path: '/headcount'
    contractStatus: 'stable'
    body: {
  "as_of": string
  "company_id": string
  "confidence"?: number | string | null
  "count": number
  "method"?: "manual" | "mapped" | "ai"
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Headcount
    responseStatus: 201
  }
  create_invitation_invitations_post: {
    method: 'POST'
    path: '/invitations'
    contractStatus: 'stable'
    body: InvitationCreate
    response: Invitation
    responseStatus: 201
  }
  create_location_locations_post: {
    method: 'POST'
    path: '/locations'
    contractStatus: 'stable'
    body: {
  "address"?: string | null
  "company_id"?: string | null
  "confidence"?: number | string | null
  "country": string
  "lat"?: number | null
  "long"?: number | null
  "method"?: "manual" | "mapped" | "ai"
  "name": string
  "region_id": string
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Location
    responseStatus: 201
  }
  create_market_share_market_share_post: {
    method: 'POST'
    path: '/market-share'
    contractStatus: 'stable'
    body: {
  "category"?: string | null
  "confidence"?: number | string | null
  "method"?: "manual" | "mapped" | "ai"
  "period": string
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "subject_company_id"?: string | null
  "subject_product_id"?: string | null
  "subject_region_id"?: string | null
  "value": number | string
}
    response: MarketShare
    responseStatus: 201
  }
  create_messaging_messaging_post: {
    method: 'POST'
    path: '/messaging'
    contractStatus: 'stable'
    body: {
  "channel": string
  "confidence"?: number | string | null
  "content": string
  "method"?: "manual" | "mapped" | "ai"
  "product_id": string
  "published_at"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Messaging
    responseStatus: 201
  }
  create_price_prices_post: {
    method: 'POST'
    path: '/prices'
    contractStatus: 'stable'
    body: {
  "amount": number | string
  "confidence"?: number | string | null
  "currency": string
  "effective_from": string
  "method"?: "manual" | "mapped" | "ai"
  "product_id": string
  "source_kind"?: "store_visit" | "website" | "campaign" | "flyer" | "other" | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Price
    responseStatus: 201
  }
  create_product_products_post: {
    method: 'POST'
    path: '/products'
    contractStatus: 'stable'
    body: {
  "category"?: string | null
  "company_id": string
  "confidence"?: number | string | null
  "method"?: "manual" | "mapped" | "ai"
  "name": string
  "sku": string
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Product
    responseStatus: 201
  }
  create_promotion_promotions_post: {
    method: 'POST'
    path: '/promotions'
    contractStatus: 'stable'
    body: {
  "campaign_id"?: string | null
  "company_id": string
  "confidence"?: number | string | null
  "currency"?: string | null
  "ends_on"?: string | null
  "location_id"?: string | null
  "mechanic": "discount" | "bundle" | "gift" | "other"
  "method"?: "manual" | "mapped" | "ai"
  "product_id"?: string | null
  "region_id"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "starts_on": string
  "title": string
  "value"?: number | string | null
  "value_kind"?: "percent" | "amount" | null
}
    response: Promotion
    responseStatus: 201
  }
  create_region_regions_post: {
    method: 'POST'
    path: '/regions'
    contractStatus: 'stable'
    body: RegionCreate
    response: RegionOut
    responseStatus: 201
  }
  create_review_reviews_post: {
    method: 'POST'
    path: '/reviews'
    contractStatus: 'stable'
    body: {
  "body"?: string | null
  "confidence"?: number | string | null
  "method"?: "manual" | "mapped" | "ai"
  "product_id": string
  "rating": number
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "title"?: string | null
}
    response: Review
    responseStatus: 201
  }
  create_store_image_store_images_post: {
    method: 'POST'
    path: '/store-images'
    contractStatus: 'stable'
    body: {
  "alt_text"?: string | null
  "confidence"?: number | string | null
  "location_id"?: string | null
  "method"?: "manual" | "mapped" | "ai"
  "product_id"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "taken_on"?: string | null
  "url": string
}
    response: StoreImage
    responseStatus: 201
  }
  delete_campaign_campaigns__id__delete: {
    method: 'DELETE'
    path: '/campaigns/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_company_companies__id__delete: {
    method: 'DELETE'
    path: '/companies/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_feature_features__id__delete: {
    method: 'DELETE'
    path: '/features/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_fx_rate_fx_rates__id__delete: {
    method: 'DELETE'
    path: '/fx-rates/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    headers: {
    "X-Expected-Base-Currency": string
    }
    response: unknown
    responseStatus: 204
  }
  delete_headcount_headcount__id__delete: {
    method: 'DELETE'
    path: '/headcount/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_location_locations__location_id__delete: {
    method: 'DELETE'
    path: '/locations/{location_id}'
    contractStatus: 'stable'
    pathParams: {
    "location_id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_market_share_market_share__id__delete: {
    method: 'DELETE'
    path: '/market-share/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_messaging_messaging__id__delete: {
    method: 'DELETE'
    path: '/messaging/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_price_prices__price_id__delete: {
    method: 'DELETE'
    path: '/prices/{price_id}'
    contractStatus: 'stable'
    pathParams: {
    "price_id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_product_products__id__delete: {
    method: 'DELETE'
    path: '/products/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_promotion_promotions__id__delete: {
    method: 'DELETE'
    path: '/promotions/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_region_regions__id__delete: {
    method: 'DELETE'
    path: '/regions/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: unknown
    responseStatus: 204
  }
  delete_review_reviews__id__delete: {
    method: 'DELETE'
    path: '/reviews/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  delete_store_image_store_images__id__delete: {
    method: 'DELETE'
    path: '/store-images/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "reason"?: string | null
}
    response: unknown
    responseStatus: 204
  }
  executive_dashboard_analysis_dashboard_executive_get: {
    method: 'GET'
    path: '/analysis/dashboard/executive'
    contractStatus: 'stable'
    query: {
    "competitor_ids"?: Array<string>
    "granularity": string
    "period_start": string
    "product_category_id"?: string | null
    "project_id"?: string | null
    "region_id"?: string | null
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
    response: AssignmentPage
    responseStatus: 200
  }
  list_branches_branches_get: {
    method: 'GET'
    path: '/branches'
    contractStatus: 'stable'
    query: {
    "company_id": string
    }
    response: BranchList
    responseStatus: 200
  }
  list_campaigns_campaigns_get: {
    method: 'GET'
    path: '/campaigns'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "channel"?: string | null
    "company_id"?: string | null
    "cursor"?: string | null
    "granularity"?: string | null
    "limit"?: number
    "period_start"?: string | null
    "status"?: "running" | "upcoming" | "ended" | null
    }
    response: CampaignPage
    responseStatus: 200
  }
  list_companies_companies_get: {
    method: 'GET'
    path: '/companies'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "cursor"?: string | null
    "limit"?: number
    }
    response: CompanyPage
    responseStatus: 200
  }
  list_features_features_get: {
    method: 'GET'
    path: '/features'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "category_id"?: string | null
    "company_id"?: string | null
    "cursor"?: string | null
    "limit"?: number
    "name"?: string | null
    "product_id"?: string | null
    }
    response: FeaturePage
    responseStatus: 200
  }
  list_fx_rates_fx_rates_get: {
    method: 'GET'
    path: '/fx-rates'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "currency"?: string | null
    "cursor"?: string | null
    "limit"?: number
    }
    response: FxRatePage
    responseStatus: 200
  }
  list_headcount_headcount_get: {
    method: 'GET'
    path: '/headcount'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "company_id"?: string | null
    "cursor"?: string | null
    "latest"?: boolean | null
    "limit"?: number
    }
    response: HeadcountPage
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
    response: InvitationPage
    responseStatus: 200
  }
  list_locations_locations_get: {
    method: 'GET'
    path: '/locations'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean | null
    "company_id"?: string | null
    "cursor"?: string | null
    "has_coordinates"?: boolean | null
    "limit"?: number
    "region_id"?: string | null
    "review_state"?: string | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  list_market_share_market_share_get: {
    method: 'GET'
    path: '/market-share'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "category_id"?: string | null
    "company_id"?: string | null
    "cursor"?: string | null
    "limit"?: number
    "overall"?: boolean | null
    "product_id"?: string | null
    "region_id"?: string | null
    }
    response: MarketSharePage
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
    response: MemberPage
    responseStatus: 200
  }
  list_messaging_messaging_get: {
    method: 'GET'
    path: '/messaging'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "company_id"?: string | null
    "cursor"?: string | null
    "limit"?: number
    "product_id"?: string | null
    }
    response: MessagingPage
    responseStatus: 200
  }
  list_price_changes_price_changes_get: {
    method: 'GET'
    path: '/price-changes'
    contractStatus: 'stable'
    query: {
    "cursor"?: string | null
    "limit"?: number
    "month": string
    }
    response: PriceChangePage
    responseStatus: 200
  }
  list_prices_prices_get: {
    method: 'GET'
    path: '/prices'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean | null
    "category_id"?: string | null
    "company_id"?: string | null
    "convertible"?: boolean | null
    "cursor"?: string | null
    "granularity"?: string
    "in_force_on"?: string | null
    "limit"?: number
    "period_start"?: string | null
    "product_id"?: string | null
    "review_state"?: string | null
    "uncategorised"?: boolean | null
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  list_product_categories_product_categories_get: {
    method: 'GET'
    path: '/product-categories'
    contractStatus: 'stable'
    query: {
    "cursor"?: string | null
    "limit"?: number
    }
    response: ProductCategoryPage
    responseStatus: 200
  }
  list_product_prices_product_prices_get: {
    method: 'GET'
    path: '/product-prices'
    contractStatus: 'stable'
    query: {
    "category_id"?: string | null
    "change"?: "up" | "down" | "none" | null
    "company_id": string
    "cursor"?: string | null
    "limit"?: number
    "q"?: string | null
    }
    response: ProductPricePage
    responseStatus: 200
  }
  list_products_products_get: {
    method: 'GET'
    path: '/products'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "category_id"?: string | null
    "company_id"?: string | null
    "cursor"?: string | null
    "limit"?: number
    }
    response: ProductPage
    responseStatus: 200
  }
  list_promotions_promotions_get: {
    method: 'GET'
    path: '/promotions'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "campaign_id"?: string | null
    "company_id"?: string | null
    "cursor"?: string | null
    "granularity"?: string | null
    "limit"?: number
    "period_start"?: string | null
    "product_id"?: string | null
    }
    response: PromotionPage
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
    response: RegionPage
    responseStatus: 200
  }
  list_reviews_reviews_get: {
    method: 'GET'
    path: '/reviews'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "category_id"?: string | null
    "company_id"?: string | null
    "cursor"?: string | null
    "limit"?: number
    "product_id"?: string | null
    }
    response: ReviewPage
    responseStatus: 200
  }
  list_store_images_store_images_get: {
    method: 'GET'
    path: '/store-images'
    contractStatus: 'stable'
    query: {
    "approved_only"?: boolean
    "company_id"?: string | null
    "cursor"?: string | null
    "limit"?: number
    "location_id"?: string | null
    "product_id"?: string | null
    }
    response: StoreImagePage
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
  market_summary_market_summary_get: {
    method: 'GET'
    path: '/market-summary'
    contractStatus: 'stable'
    query: {
    "month": string
    }
    response: MarketSummary
    responseStatus: 200
  }
  password_reset_auth_password_reset_post: {
    method: 'POST'
    path: '/auth/password-reset'
    contractStatus: 'stable'
    body: PasswordResetRequest
    response: unknown
    responseStatus: 204
  }
  product_price_history_products__id__price_history_get: {
    method: 'GET'
    path: '/products/{id}/price-history'
    contractStatus: 'stable'
    query: {
    "cursor"?: string | null
    "limit"?: number
    }
    pathParams: {
    "id": string
    }
    response: PriceHistoryPage
    responseStatus: 200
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
    response: AuditLogPage
    responseStatus: 200
  }
  read_campaign_campaigns__id__get: {
    method: 'GET'
    path: '/campaigns/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: Campaign
    responseStatus: 200
  }
  read_company_companies__id__get: {
    method: 'GET'
    path: '/companies/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: Company
    responseStatus: 200
  }
  read_feature_features__id__get: {
    method: 'GET'
    path: '/features/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: Feature
    responseStatus: 200
  }
  read_fx_rate_fx_rates__id__get: {
    method: 'GET'
    path: '/fx-rates/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: FxRate
    responseStatus: 200
  }
  read_headcount_headcount__id__get: {
    method: 'GET'
    path: '/headcount/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: Headcount
    responseStatus: 200
  }
  read_location_locations__location_id__get: {
    method: 'GET'
    path: '/locations/{location_id}'
    contractStatus: 'stable'
    query: {
    "review_state"?: string | null
    }
    pathParams: {
    "location_id": string
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_market_share_market_share__id__get: {
    method: 'GET'
    path: '/market-share/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: MarketShare
    responseStatus: 200
  }
  read_me_me_get: {
    method: 'GET'
    path: '/me'
    contractStatus: 'stable'
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_messaging_messaging__id__get: {
    method: 'GET'
    path: '/messaging/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: Messaging
    responseStatus: 200
  }
  read_price_prices__price_id__get: {
    method: 'GET'
    path: '/prices/{price_id}'
    contractStatus: 'stable'
    query: {
    "review_state"?: string | null
    }
    pathParams: {
    "price_id": string
    }
    response: Record<string, unknown>
    responseStatus: 200
  }
  read_product_products__id__get: {
    method: 'GET'
    path: '/products/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: Product
    responseStatus: 200
  }
  read_promotion_promotions__id__get: {
    method: 'GET'
    path: '/promotions/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: Promotion
    responseStatus: 200
  }
  read_review_reviews__id__get: {
    method: 'GET'
    path: '/reviews/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: Review
    responseStatus: 200
  }
  read_store_image_store_images__id__get: {
    method: 'GET'
    path: '/store-images/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    response: StoreImage
    responseStatus: 200
  }
  read_tenant_tenant_get: {
    method: 'GET'
    path: '/tenant'
    contractStatus: 'stable'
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
    query: {
    "expected_role"?: "owner" | "admin" | "analyst" | "field_supervisor" | "viewer" | null
    }
    pathParams: {
    "user_id": string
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
    response: Invitation
    responseStatus: 201
  }
  review_queue_reviews_queue_get: {
    method: 'GET'
    path: '/reviews/queue'
    contractStatus: 'draft'
    query: {
    "confidence_min"?: string | null
    "cursor"?: string | null
    "dimension"?: string | null
    "limit"?: number
    "method"?: string | null
    "state"?: string | null
    }
    response: QueuePage
    responseStatus: 200
  }
  revoke_assignment_assignments__id__delete: {
    method: 'DELETE'
    path: '/assignments/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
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
    body: OwnershipTransfer
    response: unknown
    responseStatus: 204
  }
  transition_record_route_reviews__dimension___id__transition_post: {
    method: 'POST'
    path: '/reviews/{dimension}/{id}/transition'
    contractStatus: 'draft'
    pathParams: {
    "dimension": string
    "id": string
    }
    body: {
  "reason"?: string | null
  "to_state": "draft" | "submitted" | "under_review" | "correction_requested" | "resubmitted" | "approved" | "rejected"
}
    response: TransitionResult
    responseStatus: 200
  }
  update_campaign_campaigns__id__patch: {
    method: 'PATCH'
    path: '/campaigns/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "channel"?: string
  "confidence"?: number | string | null
  "currency"?: string | null
  "description"?: string | null
  "ends_on"?: string | null
  "method"?: "manual" | "mapped" | "ai"
  "name"?: string
  "objective"?: string | null
  "reason"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "spend_estimate"?: number | string | null
  "starts_on"?: string
}
    response: Campaign
    responseStatus: 200
  }
  update_company_companies__id__patch: {
    method: 'PATCH'
    path: '/companies/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "confidence"?: number | string | null
  "country"?: string | null
  "kind"?: "own" | "competitor"
  "method"?: "manual" | "mapped" | "ai"
  "name"?: string
  "notes"?: string | null
  "reason"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "website"?: string | null
}
    response: Company
    responseStatus: 200
  }
  update_feature_features__id__patch: {
    method: 'PATCH'
    path: '/features/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "confidence"?: number | string | null
  "description"?: string | null
  "holds"?: boolean
  "method"?: "manual" | "mapped" | "ai"
  "name"?: string
  "reason"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Feature
    responseStatus: 200
  }
  update_fx_rate_fx_rates__id__patch: {
    method: 'PATCH'
    path: '/fx-rates/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "confidence"?: number | string | null
  "currency"?: string
  "expected_base_currency": string
  "method"?: "manual" | "mapped" | "ai"
  "rate_to_base"?: number | string
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "valid_from"?: string
}
    response: FxRate
    responseStatus: 200
  }
  update_headcount_headcount__id__patch: {
    method: 'PATCH'
    path: '/headcount/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "as_of"?: string
  "confidence"?: number | string | null
  "count"?: number
  "method"?: "manual" | "mapped" | "ai"
  "reason"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Headcount
    responseStatus: 200
  }
  update_location_locations__location_id__patch: {
    method: 'PATCH'
    path: '/locations/{location_id}'
    contractStatus: 'stable'
    pathParams: {
    "location_id": string
    }
    body: {
  "address"?: string | null
  "company_id"?: string | null
  "confidence"?: number | string | null
  "country"?: string
  "lat"?: number | null
  "long"?: number | null
  "method"?: "manual" | "mapped" | "ai"
  "name"?: string
  "reason"?: string | null
  "region_id"?: string
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Location
    responseStatus: 200
  }
  update_market_share_market_share__id__patch: {
    method: 'PATCH'
    path: '/market-share/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "category"?: string | null
  "confidence"?: number | string | null
  "method"?: "manual" | "mapped" | "ai"
  "period"?: string
  "reason"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "subject_company_id"?: string | null
  "subject_product_id"?: string | null
  "subject_region_id"?: string | null
  "value"?: number | string
}
    response: MarketShare
    responseStatus: 200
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
  update_messaging_messaging__id__patch: {
    method: 'PATCH'
    path: '/messaging/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "channel"?: string
  "confidence"?: number | string | null
  "content"?: string
  "method"?: "manual" | "mapped" | "ai"
  "published_at"?: string | null
  "reason"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Messaging
    responseStatus: 200
  }
  update_price_prices__price_id__patch: {
    method: 'PATCH'
    path: '/prices/{price_id}'
    contractStatus: 'stable'
    pathParams: {
    "price_id": string
    }
    body: {
  "amount"?: number | string
  "confidence"?: number | string | null
  "currency"?: string
  "effective_from"?: string
  "method"?: "manual" | "mapped" | "ai"
  "reason"?: string | null
  "source_kind"?: "store_visit" | "website" | "campaign" | "flyer" | "other" | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Price
    responseStatus: 200
  }
  update_product_products__id__patch: {
    method: 'PATCH'
    path: '/products/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "category"?: string | null
  "confidence"?: number | string | null
  "method"?: "manual" | "mapped" | "ai"
  "name"?: string
  "reason"?: string | null
  "sku"?: string
  "source_locator"?: string | null
  "source_upload_id"?: string | null
}
    response: Product
    responseStatus: 200
  }
  update_promotion_promotions__id__patch: {
    method: 'PATCH'
    path: '/promotions/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "campaign_id"?: string | null
  "confidence"?: number | string | null
  "currency"?: string | null
  "ends_on"?: string | null
  "location_id"?: string | null
  "mechanic"?: "discount" | "bundle" | "gift" | "other"
  "method"?: "manual" | "mapped" | "ai"
  "product_id"?: string | null
  "reason"?: string | null
  "region_id"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "starts_on"?: string
  "title"?: string
  "value"?: number | string | null
  "value_kind"?: "percent" | "amount" | null
}
    response: Promotion
    responseStatus: 200
  }
  update_region_regions__id__patch: {
    method: 'PATCH'
    path: '/regions/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: RegionUpdate
    response: RegionOut
    responseStatus: 200
  }
  update_review_reviews__id__patch: {
    method: 'PATCH'
    path: '/reviews/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "body"?: string | null
  "confidence"?: number | string | null
  "method"?: "manual" | "mapped" | "ai"
  "rating"?: number
  "reason"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "title"?: string | null
}
    response: Review
    responseStatus: 200
  }
  update_store_image_store_images__id__patch: {
    method: 'PATCH'
    path: '/store-images/{id}'
    contractStatus: 'stable'
    pathParams: {
    "id": string
    }
    body: {
  "alt_text"?: string | null
  "confidence"?: number | string | null
  "method"?: "manual" | "mapped" | "ai"
  "reason"?: string | null
  "source_locator"?: string | null
  "source_upload_id"?: string | null
  "taken_on"?: string | null
  "url"?: string
}
    response: StoreImage
    responseStatus: 200
  }
  update_tenant_tenant_patch: {
    method: 'PATCH'
    path: '/tenant'
    contractStatus: 'stable'
    body: {
  "ai_confidence_threshold"?: number | string
  "ai_external_allowed"?: boolean
  "approved_edit_policy"?: "reopen_review" | "allow_with_audit"
  "auto_approve_dimensions"?: Array<string>
  "auto_approve_enabled"?: boolean
  "base_currency"?: string
  "country"?: string
  "default_locale"?: "en" | "ar"
  "name"?: string
  "timezone"?: string
}
    response: Record<string, unknown>
    responseStatus: 200
  }
  upload_picture_store_images_upload_post: {
    method: 'POST'
    path: '/store-images/upload'
    contractStatus: 'stable'
    body: Record<string, never>
    response: StoreImage
    responseStatus: 201
  }
}

export type OperationId = keyof Operations

/** Operations whose request body the contract marks optional. */
export type OptionalBodyOperations = 'delete_campaign_campaigns__id__delete' | 'delete_company_companies__id__delete' | 'delete_feature_features__id__delete' | 'delete_headcount_headcount__id__delete' | 'delete_location_locations__location_id__delete' | 'delete_market_share_market_share__id__delete' | 'delete_messaging_messaging__id__delete' | 'delete_price_prices__price_id__delete' | 'delete_product_products__id__delete' | 'delete_promotion_promotions__id__delete' | 'delete_review_reviews__id__delete' | 'delete_store_image_store_images__id__delete'

/**
 * The request arguments of one operation, DERIVED from `Operations[K]` rather
 * than restated by hand. A query parameter the contract does not declare, or
 * one with the wrong type, is a compile error at the call site instead of a
 * value the API silently ignores.
 *
 * `headers` is the one field that is not the contract's alone: the declared
 * headers keep their types through the intersection, and any further header
 * (an Authorization bearer, a request id) is still accepted.
 *
 * `body` is optional here for the operations in `OptionalBodyOperations`
 * and keeps its `Operations` modifier everywhere else.
 */
export type OperationInit<K extends OperationId> = Omit<Operations[K],
  'method' | 'path' | 'contractStatus' | 'response' | 'responseStatus'
  | (K extends OptionalBodyOperations ? 'body' : never)> &
  (K extends OptionalBodyOperations ? Partial<Pick<Operations[K], 'body' & keyof Operations[K]>> : unknown) & {
  headers?: Record<string, string>
}

export const operationPaths = {
  accept_invitation_invitations_accept_post: {method: 'POST', path: '/invitations/accept'},
  bulk_approve_reviews_bulk_approve_post: {method: 'POST', path: '/reviews/bulk-approve'},
  change_member_role_members__user_id__patch: {method: 'PATCH', path: '/members/{user_id}'},
  comparison_analysis_comparison_get: {method: 'GET', path: '/analysis/comparison'},
  confirm_auth_confirm_post: {method: 'POST', path: '/auth/confirm'},
  create_assignment_assignments_post: {method: 'POST', path: '/assignments'},
  create_campaign_campaigns_post: {method: 'POST', path: '/campaigns'},
  create_company_companies_post: {method: 'POST', path: '/companies'},
  create_feature_features_post: {method: 'POST', path: '/features'},
  create_fx_rate_fx_rates_post: {method: 'POST', path: '/fx-rates'},
  create_headcount_headcount_post: {method: 'POST', path: '/headcount'},
  create_invitation_invitations_post: {method: 'POST', path: '/invitations'},
  create_location_locations_post: {method: 'POST', path: '/locations'},
  create_market_share_market_share_post: {method: 'POST', path: '/market-share'},
  create_messaging_messaging_post: {method: 'POST', path: '/messaging'},
  create_price_prices_post: {method: 'POST', path: '/prices'},
  create_product_products_post: {method: 'POST', path: '/products'},
  create_promotion_promotions_post: {method: 'POST', path: '/promotions'},
  create_region_regions_post: {method: 'POST', path: '/regions'},
  create_review_reviews_post: {method: 'POST', path: '/reviews'},
  create_store_image_store_images_post: {method: 'POST', path: '/store-images'},
  delete_campaign_campaigns__id__delete: {method: 'DELETE', path: '/campaigns/{id}'},
  delete_company_companies__id__delete: {method: 'DELETE', path: '/companies/{id}'},
  delete_feature_features__id__delete: {method: 'DELETE', path: '/features/{id}'},
  delete_fx_rate_fx_rates__id__delete: {method: 'DELETE', path: '/fx-rates/{id}'},
  delete_headcount_headcount__id__delete: {method: 'DELETE', path: '/headcount/{id}'},
  delete_location_locations__location_id__delete: {method: 'DELETE', path: '/locations/{location_id}'},
  delete_market_share_market_share__id__delete: {method: 'DELETE', path: '/market-share/{id}'},
  delete_messaging_messaging__id__delete: {method: 'DELETE', path: '/messaging/{id}'},
  delete_price_prices__price_id__delete: {method: 'DELETE', path: '/prices/{price_id}'},
  delete_product_products__id__delete: {method: 'DELETE', path: '/products/{id}'},
  delete_promotion_promotions__id__delete: {method: 'DELETE', path: '/promotions/{id}'},
  delete_region_regions__id__delete: {method: 'DELETE', path: '/regions/{id}'},
  delete_review_reviews__id__delete: {method: 'DELETE', path: '/reviews/{id}'},
  delete_store_image_store_images__id__delete: {method: 'DELETE', path: '/store-images/{id}'},
  executive_dashboard_analysis_dashboard_executive_get: {method: 'GET', path: '/analysis/dashboard/executive'},
  healthz_healthz_get: {method: 'GET', path: '/healthz'},
  list_assignments_assignments_get: {method: 'GET', path: '/assignments'},
  list_branches_branches_get: {method: 'GET', path: '/branches'},
  list_campaigns_campaigns_get: {method: 'GET', path: '/campaigns'},
  list_companies_companies_get: {method: 'GET', path: '/companies'},
  list_features_features_get: {method: 'GET', path: '/features'},
  list_fx_rates_fx_rates_get: {method: 'GET', path: '/fx-rates'},
  list_headcount_headcount_get: {method: 'GET', path: '/headcount'},
  list_invitations_invitations_get: {method: 'GET', path: '/invitations'},
  list_locations_locations_get: {method: 'GET', path: '/locations'},
  list_market_share_market_share_get: {method: 'GET', path: '/market-share'},
  list_members_members_get: {method: 'GET', path: '/members'},
  list_messaging_messaging_get: {method: 'GET', path: '/messaging'},
  list_price_changes_price_changes_get: {method: 'GET', path: '/price-changes'},
  list_prices_prices_get: {method: 'GET', path: '/prices'},
  list_product_categories_product_categories_get: {method: 'GET', path: '/product-categories'},
  list_product_prices_product_prices_get: {method: 'GET', path: '/product-prices'},
  list_products_products_get: {method: 'GET', path: '/products'},
  list_promotions_promotions_get: {method: 'GET', path: '/promotions'},
  list_regions_regions_get: {method: 'GET', path: '/regions'},
  list_reviews_reviews_get: {method: 'GET', path: '/reviews'},
  list_store_images_store_images_get: {method: 'GET', path: '/store-images'},
  magic_link_auth_magic_link_post: {method: 'POST', path: '/auth/magic-link'},
  market_summary_market_summary_get: {method: 'GET', path: '/market-summary'},
  password_reset_auth_password_reset_post: {method: 'POST', path: '/auth/password-reset'},
  product_price_history_products__id__price_history_get: {method: 'GET', path: '/products/{id}/price-history'},
  read_audit_log_audit_log_get: {method: 'GET', path: '/audit-log'},
  read_campaign_campaigns__id__get: {method: 'GET', path: '/campaigns/{id}'},
  read_company_companies__id__get: {method: 'GET', path: '/companies/{id}'},
  read_feature_features__id__get: {method: 'GET', path: '/features/{id}'},
  read_fx_rate_fx_rates__id__get: {method: 'GET', path: '/fx-rates/{id}'},
  read_headcount_headcount__id__get: {method: 'GET', path: '/headcount/{id}'},
  read_location_locations__location_id__get: {method: 'GET', path: '/locations/{location_id}'},
  read_market_share_market_share__id__get: {method: 'GET', path: '/market-share/{id}'},
  read_me_me_get: {method: 'GET', path: '/me'},
  read_messaging_messaging__id__get: {method: 'GET', path: '/messaging/{id}'},
  read_price_prices__price_id__get: {method: 'GET', path: '/prices/{price_id}'},
  read_product_products__id__get: {method: 'GET', path: '/products/{id}'},
  read_promotion_promotions__id__get: {method: 'GET', path: '/promotions/{id}'},
  read_review_reviews__id__get: {method: 'GET', path: '/reviews/{id}'},
  read_store_image_store_images__id__get: {method: 'GET', path: '/store-images/{id}'},
  read_tenant_tenant_get: {method: 'GET', path: '/tenant'},
  readyz_readyz_get: {method: 'GET', path: '/readyz'},
  remove_member_members__user_id__delete: {method: 'DELETE', path: '/members/{user_id}'},
  resend_invitation_invitations__id__resend_post: {method: 'POST', path: '/invitations/{id}/resend'},
  review_queue_reviews_queue_get: {method: 'GET', path: '/reviews/queue'},
  revoke_assignment_assignments__id__delete: {method: 'DELETE', path: '/assignments/{id}'},
  revoke_invitation_invitations__id__delete: {method: 'DELETE', path: '/invitations/{id}'},
  sign_in_auth_sign_in_post: {method: 'POST', path: '/auth/sign-in'},
  transfer_ownership_members_transfer_ownership_post: {method: 'POST', path: '/members/transfer-ownership'},
  transition_record_route_reviews__dimension___id__transition_post: {method: 'POST', path: '/reviews/{dimension}/{id}/transition'},
  update_campaign_campaigns__id__patch: {method: 'PATCH', path: '/campaigns/{id}'},
  update_company_companies__id__patch: {method: 'PATCH', path: '/companies/{id}'},
  update_feature_features__id__patch: {method: 'PATCH', path: '/features/{id}'},
  update_fx_rate_fx_rates__id__patch: {method: 'PATCH', path: '/fx-rates/{id}'},
  update_headcount_headcount__id__patch: {method: 'PATCH', path: '/headcount/{id}'},
  update_location_locations__location_id__patch: {method: 'PATCH', path: '/locations/{location_id}'},
  update_market_share_market_share__id__patch: {method: 'PATCH', path: '/market-share/{id}'},
  update_me_me_patch: {method: 'PATCH', path: '/me'},
  update_messaging_messaging__id__patch: {method: 'PATCH', path: '/messaging/{id}'},
  update_price_prices__price_id__patch: {method: 'PATCH', path: '/prices/{price_id}'},
  update_product_products__id__patch: {method: 'PATCH', path: '/products/{id}'},
  update_promotion_promotions__id__patch: {method: 'PATCH', path: '/promotions/{id}'},
  update_region_regions__id__patch: {method: 'PATCH', path: '/regions/{id}'},
  update_review_reviews__id__patch: {method: 'PATCH', path: '/reviews/{id}'},
  update_store_image_store_images__id__patch: {method: 'PATCH', path: '/store-images/{id}'},
  update_tenant_tenant_patch: {method: 'PATCH', path: '/tenant'},
  upload_picture_store_images_upload_post: {method: 'POST', path: '/store-images/upload'},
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
