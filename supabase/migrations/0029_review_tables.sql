-- Migration 29 — spec 005 T005: record_reviews and record_history.
-- Fields per 005 data-model.md §3 and §4.
--
-- Both are append-only trails, and both take their posture from audit_log
-- (migration 0009): a security-definer function is the only writer, every
-- client write policy denies, no client write grant exists, and the row
-- carries created_at with NO updated_at.
--
-- HOUSE RULE 8 IS SATISFIED BY OMISSION HERE, deliberately. data-model.md §1
-- says all nine house rules apply and §3/§4 then list created_at alone; the
-- lists are right and the blanket statement is loose. An updated_at on an
-- append-only trail would be a column that can never differ from created_at,
-- and a tg_set_updated_at trigger on a table nothing ever updates is dead
-- code that implies a mutability the write policies forbid. audit_log is the
-- precedent and carries neither. House rule 4 DOES apply to both --
-- 020_rls_coverage's assertion 6 requires app.tg_tenant_id_immutable on every
-- table carrying tenant_id, and says nothing about updated_at.

-- The closed vocabulary of reviewable dimension names (contract §2). A domain
-- rather than a CHECK repeated on two tables and re-spelled in the transition
-- function: one definition, one place to extend, and the transition function
-- can cast to it to validate its own argument. fx_rates is ABSENT on purpose --
-- it is tenant-maintained operational config, exempt from the review gate by
-- spec 004 §4.12, and giving it a review entry would imply a gate it does not
-- pass through.
create domain app.reviewable_dimension as text
  check (value in ('companies','products','features','prices','revenue',
                   'market_share','reviews','messaging','headcount',
                   'locations','store_images'));

-- ---------------------------------------------------------------------------
-- record_reviews — one row per ACCEPTED transition (FR-007).
-- ---------------------------------------------------------------------------
create table public.record_reviews (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants(id) on delete cascade,
  -- The dimension's table name, from the same closed vocabulary the audit
  -- trail's entity_type uses. No foreign key: entries span twelve tables, so
  -- the (type, id) pair is the pointer -- exactly as on audit_log, and for the
  -- same reason. A polymorphic FK is impossible and an exclusive arc of twelve
  -- nullable columns would be worse than the pair.
  entity_type app.reviewable_dimension not null,
  entity_id   uuid not null,
  -- Null ONLY for a system-attributed auto-approval (FR-011), which is why the
  -- column is nullable while actor_type is not: a system entry is identical in
  -- shape to a human one, so a reader of the trail sees the same row with
  -- actor_type = 'system' rather than a missing entry.
  --
  -- ON DELETE RESTRICT, not SET NULL: a null actor_id means "the system did
  -- this", so letting a user deletion blank the column would silently
  -- reattribute a human decision to the system and corrupt the self-approval
  -- ban that reads this trail.
  actor_id    uuid null references auth.users(id) on delete restrict,
  actor_type  app.actor_type not null default 'user',
  -- Null for the very first entry of a record created directly at submitted
  -- (data-model.md §3): there is no prior state to name, and writing 'draft'
  -- would assert a transition that never happened.
  from_state  app.review_state null,
  to_state    app.review_state not null,
  -- The rejection reason or correction note where the lifecycle requires one.
  -- Nullable here because an approval requires none; transition_record is what
  -- enforces presence per transition, since the requirement is per-transition
  -- and a CHECK cannot see which transition it is without duplicating the
  -- matrix.
  reason      text null,
  created_at  timestamptz not null default now(),
  constraint record_reviews_tenant_id_unique unique (tenant_id, id)
);

-- The per-record trail read, and the queue's state filter (data-model.md §3).
create index record_reviews_tenant_entity_idx
  on public.record_reviews (tenant_id, entity_type, entity_id);
create index record_reviews_tenant_to_state_idx
  on public.record_reviews (tenant_id, to_state);
-- The submitter derivation of research R1 -- the actor of a record's EARLIEST
-- to_state = 'submitted' entry -- is read on every approval, to enforce the
-- self-approval ban. Without created_at in the index that is a scan of the
-- record's whole trail each time.
create index record_reviews_submitter_idx
  on public.record_reviews (tenant_id, entity_type, entity_id, created_at)
  where to_state in ('submitted', 'resubmitted');

create trigger tg_record_reviews_tenant_id_immutable
  before update of tenant_id on public.record_reviews
  for each row execute function app.tg_tenant_id_immutable();

alter table public.record_reviews enable row level security;

-- Read: Owner, Admin, Analyst (data-model.md §3). A Viewer is excluded because
-- the trail names non-approved states and their reasons, which
-- roles-and-permissions.md §2 rule 3 makes invisible to a Viewer; a Field
-- Supervisor is excluded because the trail spans the whole tenant.
--
-- No `OR app.is_platform_admin()`, unlike audit_log: membership and
-- platform-admin status are mutually exclusive, and a platform admin reads no
-- tenant business data. The review trail is business data.
create policy record_reviews_select on public.record_reviews
  for select to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy record_reviews_insert on public.record_reviews
  for insert to authenticated with check (false);
create policy record_reviews_update on public.record_reviews
  for update to authenticated using (false);
create policy record_reviews_delete on public.record_reviews
  for delete to authenticated using (false);

revoke all on public.record_reviews from anon, authenticated;
grant select on public.record_reviews to authenticated;

-- ---------------------------------------------------------------------------
-- record_history — the version log for approved-record edits (FR-009), and
-- the last-editor source for the self-approval ban (research R1).
-- ---------------------------------------------------------------------------
create table public.record_history (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants(id) on delete cascade,
  entity_type app.reviewable_dimension not null,
  entity_id   uuid not null,
  -- 1-based per (tenant, type, id). Under reopen_review the next version IS
  -- the record's new pending state; under allow_with_audit it is the applied
  -- one. Either way the number is the record's own sequence, not a global one.
  version_no  integer not null check (version_no >= 1),
  -- The row's client-writable columns before and after the edit. jsonb rather
  -- than a typed shadow table because twelve dimensions would need twelve
  -- shadow tables kept in step with their originals forever.
  "before"    jsonb not null,
  "after"     jsonb not null,
  editor_id   uuid null references auth.users(id) on delete restrict,
  -- NOT NULL, unlike record_reviews.reason: every path that writes a version
  -- requires a reason. It is mandatory under allow_with_audit (FR-009) and an
  -- accepted note under reopen_review, so there is no version without one.
  reason      text not null,
  created_at  timestamptz not null default now(),
  constraint record_history_tenant_id_unique unique (tenant_id, id),
  -- One version number per record. Without this a concurrent pair of edits
  -- could both write version 2 and the log would no longer be a sequence.
  constraint record_history_version_unique
    unique (tenant_id, entity_type, entity_id, version_no)
);

create index record_history_tenant_entity_version_idx
  on public.record_history (tenant_id, entity_type, entity_id, version_no);

create trigger tg_record_history_tenant_id_immutable
  before update of tenant_id on public.record_history
  for each row execute function app.tg_tenant_id_immutable();

alter table public.record_history enable row level security;

create policy record_history_select on public.record_history
  for select to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy record_history_insert on public.record_history
  for insert to authenticated with check (false);
create policy record_history_update on public.record_history
  for update to authenticated using (false);
create policy record_history_delete on public.record_history
  for delete to authenticated using (false);

revoke all on public.record_history from anon, authenticated;
grant select on public.record_history to authenticated;
