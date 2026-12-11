-- Migration 41 - P0 corrective: a system transition needs a trusted execution
--
-- Forward-only correction. Migrations 0001-0040 are applied and immutable; a
-- fix is a NEW file, never an edit. Every intended behavioural change here is
-- reproduced as an idempotent CREATE OR REPLACE, so a fresh install and an
-- already-migrated database converge on the same final state.
--
-- THE DEFECT
-- ----------
-- app.transition_record classified its caller with one line:
--
--     v_system := v_actor is null;
--
-- and used it to switch off the membership check, the whole role matrix and
-- the no-self-approval ban. "No identity" was read as "the trusted worker".
-- It is not: it is "no identity was supplied", and the application opens
-- exactly that session. apps/api/src/api/main.py opens the per-request
-- transaction for every request, and for one without a verifiable token it
-- opens it with no claims at all while still switching to the client role:
--
--     async with request_connection(
--         user_id=user.user_id if user else None, ...
--     ) as conn:
--
-- request_connection() then runs `set local role authenticated` with no
-- `request.jwt.claims`, so auth.uid() is null in a session whose role is
-- `authenticated`.
--
-- The function is SECURITY DEFINER and granted to `authenticated`, so RLS does
-- not filter inside it: the read at step 1 is a definer read, and p_entity_id
-- and p_to_state were the caller's to choose with every safeguard off.
--
-- VERIFIED against the built schema, as `authenticated` with no claims:
--
--   * app.transition_record('companies', <a draft record>, 'approved')
--     answered "draft -> approved is not a legal transition" -- it reached the
--     MATRIX, and the message told the caller the record's review state.
--   * The same call with an id that does not exist answered "no such record",
--     so an absent record was distinguishable from one that exists, and its
--     state was readable.
--   * app.transition_record('companies', <a draft record>, 'submitted') ran
--     the whole path: it passed the matrix, updated review_state and wrote the
--     review entry. The write was caught only by audit.write's own guard
--     (migration 0040), downstream of the transition, and with an error that
--     named the audit trail rather than the refusal.
--
-- Migration 0040 fixed the same class of defect in app.analysis_compute,
-- app.analysis_touch_read and audit.write, and this is the one instance of it
-- left in the schema -- it is the only 'v_system := v_actor is null' in the
-- migrations.
--
-- THE RULE
-- --------
-- The same rule, unchanged: trust is a property of the ROLE, not of the
-- absence of an identity. A role holding BYPASSRLS -- the table owner, the
-- service role, the worker -- is the trusted execution, and it is the system
-- actor: the auto-approval path (FR-011) and the worker legitimately
-- transition with no end user, attributed to actor_type = 'system' with a null
-- actor_id. Every other role is a client, and a client session with no
-- identity is a client with NO MEMBERSHIP: the membership check below refuses
-- it before the matrix.
--
-- That is what spec 005's data-model already says a null actor_id means:
-- "Null only for a system-attributed auto-approval (FR-011)".
--
-- WHAT IS PRESERVED
-- -----------------
-- Only the classification of the caller changes, and only for the case that
-- was wrong: a session with no identity that is NOT a trusted execution.
--
--   * A trusted execution with no end user -- the worker's enqueue path, the
--     migration role, the seed -- is still a system actor: v_system is still
--     true, and the auto-approval path and the worker are untouched.
--   * A client with an identity is unaffected: v_system was already false for
--     it, so the membership check, the role matrix and the self-approval ban
--     all still apply to it exactly as before.
--   * The self-approval ban (FR-005) is still skipped for a system actor --
--     there is no actor to be the submitter -- and still enforced for every
--     client, including one that arrives with no identity.
--
-- The one thing that changes for a client session with no identity is that it
-- is refused at the membership check rather than being waved through the
-- matrix, which is the safeguard the check was written for: "Checked before
-- the matrix so a non-member learns nothing about the record's state."
--
-- The grants are not touched. CREATE OR REPLACE keeps the existing ACL, and
-- the function's EXECUTE for `authenticated` and `service_role` (0030) is
-- correct: the function is reachable by a client, and the caller guard inside
-- it is what makes the reachability safe.
--
-- The worker's role is unchanged: the worker connects as the service role,
-- which holds BYPASSRLS, so it remains the trusted execution these guards
-- exempt (D56).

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
  --
  -- CORRECTED (migration 0041): the discriminator is the ROLE, not the
  -- presence of an identity, for the reason app.analysis_compute's is
  -- (migration 0040). "No identity" is not "the trusted worker": the API
  -- opens an `authenticated` session with no claims for every request
  -- without a verifiable token, so a null uid is reachable by an end user --
  -- and as a system actor this function skipped the membership check, the
  -- whole role matrix, AND the self-approval ban. Measured against the built
  -- schema, as `authenticated` with no claims: the caller walked the matrix
  -- and read a record's review state out of the error message ("draft ->
  -- approved is not a legal transition"), which also told an absent record
  -- from one that exists. The write itself was caught only by
  -- audit.write's own guard, downstream, with an error that named the audit
  -- trail rather than the refusal.
  --
  -- A trusted execution -- a role holding BYPASSRLS: the table owner, the
  -- service role, the worker -- is the system actor, and only it. A client
  -- session with no identity is a client with no membership, so the check
  -- below refuses it before the matrix. That is what spec 005's data-model
  -- means by a null actor_id: "Null only for a system-attributed
  -- auto-approval (FR-011)".
  v_system := v_actor is null and app.is_trusted_execution();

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
  'audit row in one transaction (spec 005 data-model section 6). A system '
  'transition is one with no end user on a TRUSTED connection (migration 0041); '
  'a client session with no identity is refused, not exempted.';
