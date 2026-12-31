-- 0074 — a Field Supervisor works in their assigned regions (ADR 0020; D77, D78,
-- D79; closes A31). Proven by `supabase/tests/574_supervisor_scope.sql`.
--
-- Before: a Field Supervisor read every record of the tenant, drafts included,
-- and wrote none (004 FR-008). Now:
--   * records with a place (branches, their pictures, offers, a region's market
--     share): the approved ones in the assigned regions and below them, and
--     whatever the supervisor sent in themselves;
--   * the catalogue (companies, products, features, prices, categories, product
--     pictures): approved records, as a Viewer. Exchange rates: unchanged;
--   * company-wide figures (revenue, headcount, messaging, reviews) and
--     campaigns: nothing;
--   * they send in records with a place, inside an assignment that allows it
--     (`can_submit`), and each enters review as `submitted`. They change their
--     own when a correction is asked for, approve nothing and delete nothing.
-- The other roles keep exactly the rows they had.

-- ---------------------------------------------------------------------------
-- 1. Which places
-- ---------------------------------------------------------------------------
-- Signature frozen by 0004; this is the body it announced. A branch is covered
-- by an assignment to its region, to a region above it, or to itself (D40).
create or replace function app.in_assigned_scope(p_tenant uuid, p_location uuid)
returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null or p_location is null then return false; end if;
  return exists (select 1 from public.user_assignments a
                  where a.tenant_id = p_tenant and a.user_id = app.current_uid()
                    and a.revoked_at is null and a.location_id = p_location)
      or exists (select 1 from public.locations l
                  where l.tenant_id = p_tenant and l.id = p_location
                    and l.region_id in (select app.assigned_region_ids(p_tenant)));
end $fn$;

comment on function app.in_assigned_scope(uuid, uuid) is
  'A live assignment of the caller covers this branch: directly, or through its '
  'region or a region above it. Says nothing about role: Owner, Admin and '
  'Analyst are not scope-limited, and each policy says so itself.';

-- The caller sent this record in. The same derivation as the self-approval ban:
-- the first `submitted` entry of the trail, which no client can write.
create function app.submitted_by_caller(p_tenant uuid, p_entity_type text, p_entity_id uuid)
returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  return coalesce((select r.actor_id = app.current_uid()
                     from public.record_reviews r
                    where r.tenant_id = p_tenant
                      and r.entity_type::text = p_entity_type
                      and r.entity_id = p_entity_id
                      and r.to_state = 'submitted'
                    order by r.created_at
                    limit 1), false);
end $fn$;

comment on function app.submitted_by_caller(uuid, text, uuid) is
  'The caller is the record''s submitter, by the review trail.';

-- The caller is a Field Supervisor who may send records in for this place:
-- `can_submit` is what tells this from reading. A branch must also be one they
-- can see, so a guessed id of a draft is refused like a branch elsewhere.
create function app.may_submit_for(p_tenant uuid, p_region uuid, p_location uuid)
returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
declare
  v_region uuid := p_region;
begin
  if not app.has_role(p_tenant, array['field_supervisor']::app.member_role[]) then
    return false;
  end if;
  if p_location is not null then
    select l.region_id into v_region
      from public.locations l
     where l.tenant_id = p_tenant and l.id = p_location
       and (l.review_state = 'approved'
            or app.submitted_by_caller(p_tenant, 'locations', l.id));
  end if;
  return v_region is not null and exists (
    select 1
      from public.user_assignments a
     cross join lateral app.region_descendants(p_tenant, a.region_id) as d(id)
     where a.tenant_id = p_tenant and a.user_id = app.current_uid()
       and a.revoked_at is null and a.can_submit and a.region_id is not null
       and d.id = v_region);
end $fn$;

comment on function app.may_submit_for(uuid, uuid, uuid) is
  'A Field Supervisor holds a live assignment with can_submit over this region, '
  'or over the region of this branch. False for every other role.';

-- Where each kind of record keeps its place. Any other kind has none.
create function app.may_submit_row(p_tenant uuid, p_entity_type text, p_row jsonb)
returns boolean
language sql stable security definer set search_path = '' as $fn$
  select case p_entity_type
    when 'locations'    then app.may_submit_for(p_tenant, (p_row ->> 'region_id')::uuid, null)
    when 'market_share' then app.may_submit_for(p_tenant, (p_row ->> 'subject_region_id')::uuid, null)
    when 'promotions'   then app.may_submit_for(p_tenant, (p_row ->> 'region_id')::uuid,
                                                (p_row ->> 'location_id')::uuid)
    when 'store_images' then app.may_submit_for(p_tenant, null, (p_row ->> 'location_id')::uuid)
    else false end
$fn$;

comment on function app.may_submit_row(uuid, text, jsonb) is
  'app.may_submit_for, for a record of a kind that has a place.';

-- ---------------------------------------------------------------------------
-- 2. Reading
-- ---------------------------------------------------------------------------
alter policy locations_select on public.locations using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer']::app.member_role[]))
  or (app.has_role(tenant_id, array['field_supervisor']::app.member_role[])
      and ((review_state = 'approved'
            and app.in_assigned_scope(tenant_id, id))
           or app.submitted_by_caller(tenant_id, 'locations', id))));

alter policy store_images_select on public.store_images using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer']::app.member_role[]))
  or (app.has_role(tenant_id, array['field_supervisor']::app.member_role[])
      and ((review_state = 'approved'
            and (product_id is not null or app.in_assigned_scope(tenant_id, location_id)))
           or app.submitted_by_caller(tenant_id, 'store_images', id))));

alter policy promotions_select on public.promotions using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer']::app.member_role[]))
  or (app.has_role(tenant_id, array['field_supervisor']::app.member_role[])
      and ((review_state = 'approved'
            and (region_id in (select app.assigned_region_ids(tenant_id))
                or app.in_assigned_scope(tenant_id, location_id)))
           or app.submitted_by_caller(tenant_id, 'promotions', id))));

alter policy market_share_select on public.market_share using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer']::app.member_role[]))
  or (app.has_role(tenant_id, array['field_supervisor']::app.member_role[])
      and ((review_state = 'approved'
            and subject_region_id in (select app.assigned_region_ids(tenant_id)))
           or app.submitted_by_caller(tenant_id, 'market_share', id))));

-- The catalogue: approved records, which is what a Viewer reads.
alter policy companies_select on public.companies using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer','field_supervisor']::app.member_role[])));
alter policy products_select on public.products using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer','field_supervisor']::app.member_role[])));
alter policy features_select on public.features using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer','field_supervisor']::app.member_role[])));
alter policy prices_select on public.prices using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer','field_supervisor']::app.member_role[])));

-- Company-wide figures: not the supervisor's.
alter policy revenue_select on public.revenue using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer']::app.member_role[])));
alter policy headcount_select on public.headcount using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer']::app.member_role[])));
alter policy messaging_select on public.messaging using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer']::app.member_role[])));
alter policy reviews_select on public.reviews using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'approved' and app.has_role(tenant_id, array['viewer']::app.member_role[])));

alter policy product_categories_select on public.product_categories using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (app.has_role(tenant_id, array['viewer','field_supervisor']::app.member_role[])
      and (exists (select 1 from public.products p
                    where p.tenant_id = product_categories.tenant_id
                      and p.category_id = product_categories.id
                      and p.review_state = 'approved')
           or exists (select 1 from public.market_share ms
                       where ms.tenant_id = product_categories.tenant_id
                         and ms.category_id = product_categories.id
                         and ms.review_state = 'approved'))));

-- ---------------------------------------------------------------------------
-- 3. Correcting one's own record
-- ---------------------------------------------------------------------------
-- USING is the check on the new row too, so a record cannot be moved out of the
-- area. There is no INSERT policy: a direct insert would be a draft, and a
-- supervisor's record is never one. Deleting stays with the editors.
alter policy locations_update on public.locations using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'correction_requested'
      and app.may_submit_for(tenant_id, region_id, null)
      and app.submitted_by_caller(tenant_id, 'locations', id)));
alter policy market_share_update on public.market_share using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'correction_requested'
      and app.may_submit_for(tenant_id, subject_region_id, null)
      and app.submitted_by_caller(tenant_id, 'market_share', id)));
alter policy promotions_update on public.promotions using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'correction_requested'
      and app.may_submit_for(tenant_id, region_id, location_id)
      and app.submitted_by_caller(tenant_id, 'promotions', id)));
alter policy store_images_update on public.store_images using (
  app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or (review_state = 'correction_requested'
      and app.may_submit_for(tenant_id, null, location_id)
      and app.submitted_by_caller(tenant_id, 'store_images', id)));

-- ---------------------------------------------------------------------------
-- 4. Sending a record in
-- ---------------------------------------------------------------------------
-- One statement for the caller: the row is born `submitted`, with its trail and
-- audit entries, or nothing happens. The place is checked before the insert, so
-- another tenant's region and a region elsewhere get one answer (P0028). The
-- columns are those `authenticated` may insert: definer rights widen who may
-- write here, never what.
create function app.submit_field_record(p_tenant uuid, p_entity_type text, p_values jsonb)
returns uuid
language plpgsql security definer set search_path = '' as $fn$
declare
  v_id    uuid;
  v_cols  text;
  v_exprs text;
  v_named integer;
begin
  if not app.has_role(p_tenant, array['field_supervisor']::app.member_role[]) then
    raise exception 'submit_field_record: requires a Field Supervisor' using errcode = '42501';
  end if;
  if p_entity_type is null
     or p_entity_type not in ('locations','store_images','promotions','market_share') then
    raise exception 'submit_field_record: this kind of record has no region'
      using errcode = '42501';
  end if;
  if p_values is null or pg_catalog.jsonb_typeof(p_values) <> 'object' then
    raise exception 'submit_field_record: values must be a JSON object' using errcode = 'P0013';
  end if;
  if app.may_submit_row(p_tenant, p_entity_type, p_values) is not true then
    raise exception 'submit_field_record: outside your assigned regions' using errcode = 'P0028';
  end if;

  select pg_catalog.string_agg(pg_catalog.format('%I', a.attname), ', ' order by a.attname),
         pg_catalog.string_agg(pg_catalog.format('($2 ->> %L)::%s', a.attname,
           pg_catalog.format_type(a.atttypid, a.atttypmod)), ', ' order by a.attname),
         count(*)
    into v_cols, v_exprs, v_named
    from pg_catalog.jsonb_object_keys(p_values) k
    join pg_catalog.pg_attribute a
      on a.attrelid = pg_catalog.format('public.%I', p_entity_type)::regclass
     and a.attname = k and a.attnum > 0 and not a.attisdropped
   where a.attname <> 'tenant_id'
     and pg_catalog.has_column_privilege('authenticated', a.attrelid, a.attnum, 'INSERT');
  if v_named <> (select count(*) from pg_catalog.jsonb_object_keys(p_values)) then
    raise exception 'submit_field_record: values name a column a client may not set'
      using errcode = 'P0013';
  end if;

  execute pg_catalog.format(
            'insert into public.%I (tenant_id, review_state, %s)'
            ' values ($1, ''submitted'', %s) returning id',
            p_entity_type, v_cols, v_exprs)
     into v_id using p_tenant, p_values;
  perform app.record_field_submission(p_tenant, p_entity_type, v_id);
  return v_id;
end $fn$;

comment on function app.submit_field_record(uuid, text, jsonb) is
  'A Field Supervisor sends in a branch, picture, offer or regional market share. '
  'It is stored as submitted, inside a region assigned to them with can_submit. '
  'P0028 outside it.';

-- The trail and audit entries of a record born `submitted`. from_state is null:
-- it was never a draft. Internal: the two definer paths call it.
create function app.record_field_submission(p_tenant uuid, p_entity_type text, p_entity_id uuid)
returns void
language plpgsql security definer set search_path = '' as $fn$
declare
  v_review uuid;
begin
  insert into public.record_reviews
         (tenant_id, entity_type, entity_id, actor_id, actor_type, from_state, to_state)
  values (p_tenant, p_entity_type::app.reviewable_dimension, p_entity_id,
          app.current_uid(), 'user', null, 'submitted')
  returning id into v_review;
  perform audit.write(p_tenant, 'review.submitted', p_entity_type, p_entity_id,
            pg_catalog.jsonb_build_object('from_state', null, 'to_state', 'submitted',
                                          'review_id', v_review, 'reason', null),
            'user'::app.actor_type, app.current_uid());
end $fn$;

comment on function app.record_field_submission(uuid, text, uuid) is
  'Internal to the paths a Field Supervisor sends records in by (0074).';

-- A picture's file: the same rule, beside the editors' own.
create or replace function app.add_stored_picture(p_tenant_id uuid, p_location_id uuid,
  p_product_id uuid, p_extension text, p_alt_text text, p_taken_on date)
returns table (id uuid, storage_path text)
language plpgsql security definer set search_path = '' as $fn$
declare
  v_id    uuid := pg_catalog.gen_random_uuid();
  v_field boolean := app.has_role(p_tenant_id, array['field_supervisor']::app.member_role[]);
begin
  if v_field then
    if app.may_submit_for(p_tenant_id, null, p_location_id) is not true then
      raise exception 'add_stored_picture: outside your assigned regions' using errcode = 'P0028';
    end if;
  elsif not app.has_role(p_tenant_id, array['owner','admin','analyst']::app.member_role[]) then
    raise exception 'add_stored_picture: requires Owner, Admin, Analyst or Field Supervisor'
      using errcode = '42501';
  end if;
  return query
  insert into public.store_images as s
         (id, tenant_id, location_id, product_id, storage_path, alt_text, taken_on, method,
          review_state)
  values (v_id, p_tenant_id, p_location_id, p_product_id,
          p_tenant_id::text || '/' || v_id::text || '.' || p_extension,
          pg_catalog.btrim(p_alt_text), p_taken_on, 'manual',
          case when v_field then 'submitted' else 'draft' end::app.review_state)
  returning s.id, s.storage_path;
  if v_field then
    perform app.record_field_submission(p_tenant_id, 'store_images', v_id);
  end if;
end $fn$;

-- ---------------------------------------------------------------------------
-- 5. The review path: 0056's function, with two changes marked 0074
-- ---------------------------------------------------------------------------
-- A Field Supervisor could submit ANY draft of the tenant by its id, and send
-- back a correction for a region they had since lost.
CREATE OR REPLACE FUNCTION app.transition_record(p_entity_type text, p_entity_id uuid, p_to_state app.review_state, p_reason text DEFAULT NULL::text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_type        app.reviewable_dimension;
  v_tenant      uuid;
  v_from        app.review_state;
  v_actor       uuid := auth.uid();
  v_system      boolean;
  v_submitter   uuid;
  v_last_editor uuid;
  v_review_id   uuid;
  v_action      text;
  v_reviewers   app.member_role[] := array['owner','admin','analyst']::app.member_role[];
  v_row         jsonb;
begin
  -- The controlled path announces itself (T039): this function is the only
  -- writer of review_state, and from 0047 the guards admit a writer context
  -- only with the marker. Set before any write; idempotent per transaction.
  perform app.begin_review_write();

  -- 0. The entity type must be a reviewable dimension. Casting to the domain
  -- validates against the closed vocabulary of 0029, so the name can then be
  -- interpolated with %I without being an injection vector: the cast has
  -- already refused anything that is not one of eleven literal table names.
  begin
    v_type := p_entity_type::app.reviewable_dimension;
  exception when others then
    raise exception 'transition_record: % is not a reviewable dimension', p_entity_type
      using errcode = 'P0011';
  end;

  -- A system transition is one with no end user on a TRUSTED connection
  -- (migration 0041): a role holding BYPASSRLS. It is attributed to
  -- actor_type = 'system' with a null actor_id, and the self-approval ban
  -- does not apply to it -- there is no actor to be the submitter.
  v_system := v_actor is null and app.is_trusted_execution();

  -- 1. Known entity. The row is read with FOR UPDATE so two reviewers racing
  -- for the same record serialise here rather than both passing validation
  -- against the same from_state and writing two entries.
  execute pg_catalog.format(
            'select t.tenant_id, t.review_state, pg_catalog.to_jsonb(t)'
            ' from public.%I t where t.id = $1 for update',
            v_type)
     into v_tenant, v_from, v_row
    using p_entity_id;

  if v_tenant is null then
    -- Absent and cross-tenant are deliberately indistinguishable (contract §3):
    -- a caller who may not see a record must not learn it exists. This function
    -- is definer, so RLS did NOT filter the read above -- the equivalence has to
    -- be produced here, on purpose, rather than inherited from a policy.
    -- P0002 is plpgsql's own no_data_found, not a code invented here; the API
    -- maps it to 404 the same way it does for 0010's invitation lookup.
    raise exception 'transition_record: no such record'
      using errcode = 'P0002';
  end if;

  -- 2. The actor must be a member of the record's tenant. Checked before the
  -- matrix so a non-member learns nothing about the record's state -- and the
  -- refusal is the ABSENT-row one (P0002), exactly as 0047 made the edit and
  -- delete paths answer: a distinguishable 42501 confirmed the id existed and
  -- echoed the foreign tenant back. The read above is definer, so RLS did not
  -- filter it; this equivalence is produced here on purpose.
  if not v_system and not app.is_member(v_tenant) then
    raise exception 'transition_record: no such record'
      using errcode = 'P0002';
  end if;

  -- 3. The matrix (data-model.md §7). Every cell not listed falls through to
  -- the P0011 at the end, so a new review_state value cannot silently acquire
  -- transitions by omission.
  if p_to_state = 'draft' then
    raise exception 'transition_record: no transition returns a record to draft'
      using errcode = 'P0011';
  elsif v_from = 'rejected' then
    raise exception 'transition_record: rejected is terminal'
      using errcode = 'P0011';
  elsif v_from = 'approved' then
    -- The matrix's approved -> under_review cell is reached "via reopen_review
    -- edit", i.e. through app.edit_approved_record (0047), which writes the
    -- version row in the same transaction. Routing it through here directly
    -- would move the record out of every approved view with no version
    -- recorded.
    raise exception
      'transition_record: an approved record moves only through app.edit_approved_record (spec 005 T035)'
      using errcode = 'P0011';

  elsif v_from = 'draft' and p_to_state = 'submitted' then
    -- 0074 (ADR 0020): not a Field Supervisor. Every draft is somebody else's:
    -- their own records enter review in app.submit_field_record.
    if not v_system and not app.has_role(v_tenant, v_reviewers) then
      raise exception 'transition_record: submitting a draft requires Analyst, Admin or Owner'
        using errcode = '42501';
    end if;
    v_action := 'review.submitted';

  elsif v_from = 'submitted' and p_to_state = 'under_review' then
    if not v_system and not app.has_role(v_tenant, v_reviewers) then
      raise exception 'transition_record: claiming a review requires Analyst, Admin or Owner'
        using errcode = '42501';
    end if;
    v_action := 'review.claimed';

  elsif v_from = 'under_review' and p_to_state = 'correction_requested' then
    -- A note is required (data-model.md §7).
    if p_reason is null or p_reason !~ '[^[:space:]]' then
      raise exception 'transition_record: a correction request requires a note'
        using errcode = 'P0011';
    end if;
    if not v_system and not app.has_role(v_tenant, v_reviewers) then
      -- A Field Supervisor's correction request (005 FR-006) stays with spec
      -- 008: since 0074 a supervisor sees no record of another person before
      -- it is approved, so there is nothing here they could ask to correct.
      raise exception
        'transition_record: requesting a correction requires Analyst, Admin or Owner; '
        'Field Supervisor scope arrives with spec 008'
        using errcode = '42501';
    end if;
    v_action := 'review.correction_requested';

  elsif v_from = 'correction_requested' and p_to_state = 'resubmitted' then
    -- The original submitter, or any Analyst/Admin/Owner.
    select r.actor_id into v_submitter
      from public.record_reviews r
     where r.tenant_id = v_tenant and r.entity_type = v_type
       and r.entity_id = p_entity_id and r.to_state = 'submitted'
     order by r.created_at
     limit 1;
    if not v_system
       and (v_actor is distinct from v_submitter)
       and not app.has_role(v_tenant, v_reviewers) then
      raise exception 'transition_record: only the original submitter or a reviewer may resubmit'
        using errcode = '42501';
    end if;
    -- 0074 (ADR 0020): a Field Supervisor's area must still cover the record.
    if not v_system
       and app.has_role(v_tenant, array['field_supervisor']::app.member_role[])
       and not app.may_submit_row(v_tenant, v_type::text, v_row) then
      raise exception 'transition_record: the record is outside your assigned regions'
        using errcode = '42501';
    end if;
    v_action := 'review.resubmitted';

  elsif v_from in ('under_review', 'resubmitted')
        and p_to_state in ('approved', 'rejected') then
    if not v_system and not app.has_role(v_tenant, v_reviewers) then
      raise exception 'transition_record: approving or rejecting requires Analyst, Admin or Owner'
        using errcode = '42501';
    end if;
    if p_to_state = 'rejected'
       and (p_reason is null or p_reason !~ '[^[:space:]]') then
      raise exception 'transition_record: a rejection requires a reason'
        using errcode = 'P0011';
    end if;

    -- 4. The no-self-approval ban (FR-005). The actor must be neither the
    -- submitter nor the most recent editor. After a correction the ban
    -- evaluates against the RESUBMITTER, not the original submitter: the
    -- resubmitter is who vouched for the current content, and they are the one
    -- who must not also approve it. The editor side of the ban reads
    -- record_history -- live since 0047, which is the writer T035's open
    -- question waited on.
    if not v_system then
      if v_from = 'resubmitted' then
        select r.actor_id into v_submitter
          from public.record_reviews r
         where r.tenant_id = v_tenant and r.entity_type = v_type
           and r.entity_id = p_entity_id and r.to_state = 'resubmitted'
         order by r.created_at desc
         limit 1;
      else
        select r.actor_id into v_submitter
          from public.record_reviews r
         where r.tenant_id = v_tenant and r.entity_type = v_type
           and r.entity_id = p_entity_id and r.to_state = 'submitted'
         order by r.created_at
         limit 1;
      end if;

      select h.editor_id into v_last_editor
        from public.record_history h
       where h.tenant_id = v_tenant and h.entity_type = v_type
         and h.entity_id = p_entity_id
       order by h.version_no desc
       limit 1;

      if v_actor = v_submitter or v_actor = v_last_editor then
        raise exception
          'transition_record: you submitted or last edited this record and cannot %',
          p_to_state
          using errcode = 'P0012';
      end if;
    end if;

    -- A system approval is an auto-approval (FR-011): the registry keeps
    -- review.auto_approved distinct from review.approved on purpose, so a
    -- reader of the trail can tell a machine decision from a human one
    -- without inspecting actor_type.
    v_action := case p_to_state
                  when 'approved' then
                    case when v_system then 'review.auto_approved'
                         else 'review.approved' end
                  else 'review.rejected' end;
  else
    raise exception 'transition_record: % -> % is not a legal transition',
      coalesce(v_from::text, 'null'), p_to_state
      using errcode = 'P0011';
  end if;

  -- 5. Write, all in the caller's transaction (FR-007). The update passes the
  -- guards because this function holds the marker, not because of anything
  -- about the caller's role.
  execute pg_catalog.format(
            'update public.%I set review_state = $1, updated_at = now() where id = $2',
            v_type)
    using p_to_state, p_entity_id;

  insert into public.record_reviews
         (tenant_id, entity_type, entity_id, actor_id, actor_type,
          from_state, to_state, reason)
  values (v_tenant, v_type, p_entity_id, v_actor,
          case when v_system then 'system' else 'user' end::app.actor_type,
          v_from, p_to_state, p_reason)
  returning id into v_review_id;

  perform audit.write(
            v_tenant, v_action, v_type::text, p_entity_id,
            pg_catalog.jsonb_build_object(
              'from_state', v_from, 'to_state', p_to_state,
              'review_id', v_review_id, 'reason', p_reason),
            case when v_system then 'system' else 'user' end::app.actor_type,
            v_actor);

  return v_review_id;
end $function$;

-- ---------------------------------------------------------------------------
-- 6. Grants
-- ---------------------------------------------------------------------------
revoke all on function app.submitted_by_caller(uuid, text, uuid),
                       app.may_submit_for(uuid, uuid, uuid),
                       app.may_submit_row(uuid, text, jsonb),
                       app.submit_field_record(uuid, text, jsonb),
                       app.record_field_submission(uuid, text, uuid)
  from public, anon, authenticated;
grant execute on function app.submitted_by_caller(uuid, text, uuid),
                          app.may_submit_for(uuid, uuid, uuid),
                          app.submit_field_record(uuid, text, jsonb)
  to authenticated;
