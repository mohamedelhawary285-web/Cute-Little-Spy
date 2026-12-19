-- Migration 56 - spec 005 wave 5 backlog: transition_record answers a
-- cross-tenant id exactly as an absent one.
--
-- Source of the body: 0047_approved_edit_path.sql (the last definition), copied
-- verbatim except for the membership block below. 0047 made the same correction
-- for app.edit_approved_record and app.delete_approved_record; this closes the
-- third definer entry point. The function is granted to authenticated, so the API
-- route's pre-read is not the only way to reach it.
--
-- Forward-only: this is a new file and 0047 is untouched.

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
    if p_reason is null or p_reason !~ '[^[:space:]]' then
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
end $fn$;

-- create or replace keeps the ACL; re-asserted so the file states the surface.
revoke all on function app.transition_record(text, uuid, app.review_state, text) from public;
grant execute on function app.transition_record(text, uuid, app.review_state, text)
  to authenticated, service_role;
