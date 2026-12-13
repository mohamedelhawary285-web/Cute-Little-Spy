-- Migration 30 — spec 005 T008: the transition machine.
-- app.transition_record, the two per-dimension guards, and the removal of
-- spec 004's draft-only placeholder. Contract §3/§4, matrix per data-model §7.

-- ---------------------------------------------------------------------------
-- The definer-boundary discriminator.
-- ---------------------------------------------------------------------------
-- CORRECTION TO THE CONTRACT. contracts/sql-interface.md §4 and data-model.md
-- §6 both specify `current_user <> session_user` as the test for "am I inside
-- the definer function rather than a client session". That test is unsound
-- here, and it fails OPEN -- it would permit every client write it exists to
-- refuse.
--
-- A request in this system reaches the `authenticated` role by `set local role
-- authenticated` from the connection role, which is this repository's own
-- documented path (015_connection_role.sql: "api_user holds no privilege at
-- all until a request runs set local role authenticated"; PostgREST does the
-- same from its authenticator role). After that switch `current_user` is
-- `authenticated` while `session_user` is still the connection role -- so the
-- two DIFFER for an ordinary client request, and the guard would wave it
-- through. Measured, not assumed: `set local role authenticated` in this
-- database yields current_user=authenticated, session_user=postgres.
--
-- The discriminator used instead is the privilege on the column itself:
-- `review_state` is withheld from every client column grant in spec 004's
-- migrations, so no client role can update it, while the definer function's
-- owner -- which owns the tables -- can. Verified in this database:
-- authenticated, service_role and anon all have UPDATE on `name` and none has
-- it on `review_state`; the owner has both.
--
-- It cannot be forged. A client cannot grant itself a column privilege, which
-- is exactly the property `current_user <> session_user` lacked: a client can
-- reach a state where that expression is true simply by being a normal
-- request. And it is self-maintaining -- whoever may legitimately write the
-- column is, by definition, whoever was granted it.
create or replace function app.review_writer_context(p_relid oid)
returns boolean
language sql stable security invoker set search_path = '' as $fn$
  select pg_catalog.has_column_privilege(current_user, p_relid, 'review_state', 'UPDATE');
$fn$;

comment on function app.review_writer_context(oid) is
  'True inside a security-definer review path, false in any client session. '
  'Tests UPDATE on the withheld review_state column, which no client role holds '
  'and none can grant itself. Replaces the contract''s current_user <> '
  'session_user test, which is true for an ordinary request and so failed open.';

-- ---------------------------------------------------------------------------
-- Guard 1 — review_state is the transition function's column alone (FR-002).
-- ---------------------------------------------------------------------------
create or replace function app.tg_review_state_immutable() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if new.review_state is distinct from old.review_state
     and not app.review_writer_context(tg_relid) then
    raise exception
      'review_state on %.% may only be changed by app.transition_record',
      tg_table_schema, tg_table_name
      using errcode = '42501';
  end if;
  return new;
end $fn$;

-- ---------------------------------------------------------------------------
-- Guard 2 — a row under review is frozen to clients (FR-008).
-- ---------------------------------------------------------------------------
-- "Whatever the caller's role" is the point: the submitted field observation
-- is locked even against its own submitter asking for it back, because the
-- reviewer is looking at it. The transition function moves such a row because
-- it holds the definer context, not because it holds a role.
create or replace function app.tg_reviewed_row_lock() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if old.review_state in ('submitted', 'under_review', 'resubmitted')
     and not app.review_writer_context(tg_relid) then
    raise exception
      '%.% is under review (%) and cannot be % from a client session',
      tg_table_schema, tg_table_name, old.review_state, lower(tg_op)
      using errcode = '42501';
  end if;
  if tg_op = 'DELETE' then
    return old;
  end if;
  return new;
end $fn$;

-- ---------------------------------------------------------------------------
-- The transition function.
-- ---------------------------------------------------------------------------
create or replace function app.transition_record(
  p_entity_type text,
  p_entity_id   uuid,
  p_to_state    app.review_state,
  p_reason      text default null
) returns uuid
language plpgsql volatile security definer set search_path = '' as $fn$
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
begin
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

  -- A system transition is one with no end user: the auto-approval path
  -- (FR-011) and the worker. It is attributed to actor_type = 'system' with a
  -- null actor_id, and the self-approval ban does not apply to it -- there is
  -- no actor to be the submitter.
  v_system := v_actor is null;

  -- 1. Known entity. The row is read with FOR UPDATE so two reviewers racing
  -- for the same record serialise here rather than both passing validation
  -- against the same from_state and writing two entries.
  execute pg_catalog.format(
            'select tenant_id, review_state from public.%I where id = $1 for update',
            v_type)
     into v_tenant, v_from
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
  -- matrix so a non-member learns nothing about the record's state.
  if not v_system and not app.is_member(v_tenant) then
    raise exception 'transition_record: not a member of tenant %', v_tenant
      using errcode = '42501';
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
    -- edit", i.e. through app.edit_approved_record, which writes the version
    -- row in the same transaction. Routing it through here directly would move
    -- the record out of every approved view with no version recorded, so it is
    -- refused until that function lands (spec 005 T011).
    raise exception
      'transition_record: an approved record moves only through app.edit_approved_record (spec 005 T011)'
      using errcode = 'P0011';

  elsif v_from = 'draft' and p_to_state = 'submitted' then
    if not v_system and not app.has_role(v_tenant,
         array['owner','admin','analyst','field_supervisor']::app.member_role[]) then
      raise exception 'transition_record: submitting requires a write role'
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
    -- A note is required (data-model.md §7). An in-scope Field Supervisor may
    -- ask for a correction -- the one reviewer-ish act the role has -- which is
    -- why app.in_assigned_scope is consulted only on this branch.
    if p_reason is null or pg_catalog.btrim(p_reason) = '' then
      raise exception 'transition_record: a correction request requires a note'
        using errcode = 'P0011';
    end if;
    if not v_system and not app.has_role(v_tenant, v_reviewers) then
      -- FR-006's field-sourced scope check is NOT wired to app.in_assigned_scope
      -- here, and deliberately so. That function's signature is
      -- (p_tenant, p_location) -- it answers "does a live assignment cover this
      -- store?" -- and no reviewable dimension carries a location id, so there
      -- is nothing to pass it: handing it p_entity_id would be a type-correct
      -- call asking a different question. Its frozen P0 body also returns false
      -- for every row that can exist, because user_assignments still carries
      -- CHECK (location_id is null) until spec 008.
      --
      -- So the outcome is identical either way -- a Field Supervisor's
      -- correction request is refused -- and this states the reason instead of
      -- implying a scope model that does not exist yet. Spec 008 owns the
      -- locations model, replaces in_assigned_scope's body under the same
      -- signature, and is where this branch starts resolving scope for real.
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
    v_action := 'review.resubmitted';

  elsif v_from in ('under_review', 'resubmitted')
        and p_to_state in ('approved', 'rejected') then
    if not v_system and not app.has_role(v_tenant, v_reviewers) then
      raise exception 'transition_record: approving or rejecting requires Analyst, Admin or Owner'
        using errcode = '42501';
    end if;
    if p_to_state = 'rejected'
       and (p_reason is null or pg_catalog.btrim(p_reason) = '') then
      raise exception 'transition_record: a rejection requires a reason'
        using errcode = 'P0011';
    end if;

    -- 4. The no-self-approval ban (FR-005). The actor must be neither the
    -- submitter nor the most recent editor. After a correction the ban
    -- evaluates against the RESUBMITTER, not the original submitter: the
    -- resubmitter is who vouched for the current content, and they are the one
    -- who must not also approve it.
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

    v_action := case p_to_state when 'approved' then 'review.approved'
                                else 'review.rejected' end;
  else
    raise exception 'transition_record: % -> % is not a legal transition',
      coalesce(v_from::text, 'null'), p_to_state
      using errcode = 'P0011';
  end if;

  -- 5. Write, all in the caller's transaction (FR-007). The update passes the
  -- immutability guard because this function holds the definer context, not
  -- because of anything about the caller's role.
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
end $fn$;

comment on function app.transition_record(text, uuid, app.review_state, text) is
  'The only writer of review_state (FR-002). Validates entity, matrix, role and '
  'the self-approval ban, then updates the row, writes the review entry and the '
  'audit row in one transaction (spec 005 data-model section 6).';

-- ---------------------------------------------------------------------------
-- Attach the guards, and drop spec 004's placeholder in the same transaction.
-- ---------------------------------------------------------------------------
-- Research R2: the draft-only guard and these two are one swap, not two
-- migrations. Between them there must be no window in which review_state is
-- both writable by a client and unguarded -- a migration that dropped the old
-- guard and failed before attaching the new one would leave exactly that.
do $do$
declare t text;
begin
  foreach t in array array['companies','products','features','prices','revenue',
                           'market_share','reviews','messaging','headcount',
                           'locations','store_images']
  loop
    -- fx_rates is absent: review-exempt (spec 004 §4.12), so it keeps its
    -- draft-only guard and gains neither of these.
    execute pg_catalog.format(
      'drop trigger if exists tg_%s_review_state_draft_only on public.%I', t, t);
    execute pg_catalog.format(
      'create trigger tg_%s_review_state_immutable
         before update of review_state on public.%I
         for each row execute function app.tg_review_state_immutable()', t, t);
    execute pg_catalog.format(
      'create trigger tg_%s_reviewed_row_lock
         before update or delete on public.%I
         for each row execute function app.tg_reviewed_row_lock()', t, t);
  end loop;
end $do$;

-- Explicit function grants (the rule 1a posture of spec 010 §5, applied here
-- too): CREATE FUNCTION grants PUBLIC EXECUTE by default and no earlier
-- blanket revoke reaches a function created now.
revoke all on function app.review_writer_context(oid) from public;
revoke all on function app.transition_record(text, uuid, app.review_state, text) from public;
revoke all on function app.tg_review_state_immutable() from public;
revoke all on function app.tg_reviewed_row_lock() from public;

-- The two trigger functions get no grant at all: Postgres does not check
-- EXECUTE on a function invoked by a trigger.
--
-- transition_record is granted to authenticated and service_role. It guards
-- itself on every path -- membership first, then the matrix, then the role,
-- then the ban -- which is what makes a grant to authenticated safe: the
-- arguments are the caller's to pass and not theirs to be trusted with.
grant execute on function app.transition_record(text, uuid, app.review_state, text)
  to authenticated, service_role;
grant execute on function app.review_writer_context(oid)
  to authenticated, service_role;
