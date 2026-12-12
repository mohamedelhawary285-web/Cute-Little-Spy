-- 0047_approved_edit_path.sql
--
-- Spec 005 T035 + T039: the controlled approved-record mutation path, and the
-- intent marker that makes the definer-boundary discriminator unforgeable.
--
-- WHY THIS MIGRATION IS BLOCKING (recorded on T035). Since 0045, an approved
-- record cannot be changed from ANY client session -- the row lock covers the
-- approved state -- and 0046 closes the cascade bypass. Together they leave
-- approved records correctable NOWHERE: the guards point every caller at
-- `app.edit_approved_record`, which did not exist. This file is that path.
--
-- The three open questions recorded on T035, settled here:
--
-- 1. `record_history.reason` was NOT NULL while `data-model.md` line 71 makes
--    the reopen_review note optional. The column becomes nullable: an omitted
--    note is a null, the same representation `record_reviews.reason` uses for
--    the same situation. A sentinel string would make "no note" and "an empty
--    note" indistinguishable, and the NOT NULL was never the requirement --
--    FR-009 demands the reason only under allow_with_audit, FR-010 for a
--    deletion, and the migration enforces each at its own gate.
-- 2. `app.try_auto_approve` had no caller. It is defined here and granted to
--    service_role ONLY: its caller is spec 007's AI ingest path (P2.6, not yet
--    written), which will invoke it after inserting an AI record. Defining it
--    now means the eligibility rules, the system attribution and the audit
--    action exist and are proven before that path lands, rather than being
--    invented inside it.
-- 3. The self-approval check could not name the editor of a pending edit,
--    because no writer of `record_history` existed -- `transition_record`'s
--    derivation (0030/0041) has read `record_history.editor_id` all along and
--    found it forever empty. Writing real history rows here makes that
--    derivation live; 491 proves the regression: the editor of a reopened
--    record cannot be the one who approves it (P0012).
--
-- THE MARKER (T039, option b). 0046 closed one instance of the cascade bypass
-- by guarding the parent; this closes the class. A custom GUC was measured and
-- rejected first: PG 17 accepts `revoke set on parameter "app.review_write_intent"
-- from public` but does not ENFORCE it for custom parameters -- a client's
-- `set_config` on the same name succeeds -- so a GUC marker is forgeable, and a
-- forged marker before a parent delete would hand the cascade privilege AND
-- marker and reopen the bypass. The marker that cannot be forged is a ROW in
-- a table no client role can write, keyed by (backend pid, transaction id):
-- no session other than the controlled functions' own transaction can make
-- their (pid, txid) pair appear in it, a rollback discards the mark with
-- everything else, and a committed mark lingers inertly -- no other
-- transaction can ever match its txid -- until the next controlled call
-- sweeps it.
--
-- The writer-context discriminator becomes: the withheld column privilege AND
-- (the intent marker OR a direct migration-role session). The exemption
-- clause is what keeps the migration role's own connections working -- the
-- nine pgTAP files that seed review states through a direct operator UPDATE
-- -- and it grants that role nothing it did not already hold: it owns every
-- table, so RLS was never applied to it and the guards were always open.
-- Measured on this stack: the migration role holds BYPASSRLS and NOT
-- rolsuper, so the trust flags are migration 0040's rule, not superuser
-- alone. What the clause cannot be reached by is any application context: a
-- client session cannot make `current_user = session_user` name the
-- migration role (`session_user` is fixed by the connection and `set role`
-- cannot climb to it), and a definer function running inside a client or
-- worker session has `current_user` = the owner but `session_user` = the
-- connection role, so it must set the marker -- which is exactly the opt-in
-- T039 asks of future definer paths.

-- ---------------------------------------------------------------------------
-- 0. The reopen_review note is optional; the column stops denying that.
-- ---------------------------------------------------------------------------
alter table public.record_history alter column reason drop not null;

comment on column public.record_history.reason is
  'The edit reason or note. Mandatory under allow_with_audit (FR-009) and for '
  'an approved deletion (FR-010, audited rather than versioned); optional '
  'under reopen_review per data-model.md line 71. Nullable since 0047: an '
  'omitted note is a null, as on record_reviews.reason -- the NOT NULL was an '
  'implementation artifact, not the requirement.';

-- ---------------------------------------------------------------------------
-- 1. The intent marker: a row only the definer paths can write.
-- ---------------------------------------------------------------------------
create table public.review_write_marks (
  pid       integer     not null,
  txid      bigint      not null,
  marked_at timestamptz not null default now(),
  constraint review_write_marks_key primary key (pid, txid)
);

-- House-rule posture for an untenantable mechanism table: RLS on, four deny
-- policies TO authenticated, and no grant of any kind to any client role.
-- The definer functions write it as the table owner; nothing else can.
alter table public.review_write_marks enable row level security;
create policy review_write_marks_select on public.review_write_marks
  for select to authenticated using (false);
create policy review_write_marks_insert on public.review_write_marks
  for insert to authenticated with check (false);
create policy review_write_marks_update on public.review_write_marks
  for update to authenticated using (false);
create policy review_write_marks_delete on public.review_write_marks
  for delete to authenticated using (false);

-- The mark is transaction-local in the only sense that matters: no OTHER
-- transaction can ever match it, because txid is assigned once per
-- transaction and (pid, txid) is unique. A committed mark therefore LINGERS
-- rather than corrupts -- the reader ignores it (different txid), and the
-- next controlled call sweeps rows older than a day.
--
-- A deferred constraint trigger was tried first and MEASURED NOT TO FIRE on
-- this stack: an AFTER INSERT DEFERRABLE INITIALLY DEFERRED constraint
-- trigger left its row in place across commit, via asyncpg AND via psycopg,
-- on a scratch table with nothing else attached -- so the cleanup cannot be
-- deferred-trigger based. The opportunistic sweep below is the substitute:
-- growth is bounded at roughly a day of controlled-path transactions, and a
-- crashed session's row is inert (its (pid, txid) can never match again)
-- until the next call sweeps it.
create or replace function app.begin_review_write() returns void
language plpgsql volatile security definer set search_path = '' as $fn$
begin
  delete from public.review_write_marks
   where marked_at < pg_catalog.now() - interval '1 day';
  -- txid_current() assigns the transaction id if it has none yet; a write is
  -- about to happen in this transaction regardless, so this is free.
  insert into public.review_write_marks (pid, txid)
  values (pg_backend_pid(), txid_current())
  on conflict (pid, txid) do nothing;
end $fn$;

create or replace function app.review_write_intent() returns boolean
language sql stable security invoker set search_path = '' as $fn$
  -- txid_current_if_assigned(): before this transaction's first write there
  -- is no id to match, and the answer is correctly false -- the guards only
  -- run during statements, which assign the id first. The marked_at window is
  -- hygiene for a row a crashed session left behind: it can never collide
  -- with a live (pid, txid) except across a 2^32 txid wrap on the same
  -- backend, and the window makes even that theoretical case inert.
  select exists (
    select 1
      from public.review_write_marks m
     where m.pid = pg_backend_pid()
       and m.txid = txid_current_if_assigned()
       and m.marked_at > pg_catalog.now() - interval '1 day')
$fn$;

-- The 0030-era privilege test, now a named primitive: system cascades (a
-- tenant wipe) hold the privilege as the referencing tables' owner but never
-- the intent, and must keep passing the child lock.
create or replace function app.review_privilege_context(p_relid oid)
returns boolean
language sql stable security invoker set search_path = '' as $fn$
  select pg_catalog.has_column_privilege(current_user, p_relid, 'review_state', 'UPDATE');
$fn$;

-- THE REDEFINED DISCRIMINATOR (T039). Privilege alone was satisfied by any
-- context that happened to run as a table owner -- a client-initiated cascade
-- since the day 0030 landed, and any future definer function by default.
-- Privilege AND intent is the closed form: the controlled functions announce
-- themselves, a cascade cannot, and a direct superuser session is exempt
-- because it was never inside the guard's threat model (RLS does not apply to
-- it either).
create or replace function app.review_writer_context(p_relid oid)
returns boolean
language sql stable security invoker set search_path = '' as $fn$
  -- current_user / session_user are SQL grammar, not catalog objects, so
  -- they must stay UNqualified: pg_catalog.current_user parses as a table
  -- reference and the function refuses to build. The trust flags match
  -- migration 0040's rule -- BYPASSRLS or superuser -- measured on this
  -- stack: the migration role holds rolbypassrls and NOT rolsuper.
  select app.review_privilege_context(p_relid)
         and (app.review_write_intent()
              or (current_user = session_user
                  and exists (select 1 from pg_catalog.pg_roles r
                               where r.rolname = current_user
                                 and (r.rolbypassrls or r.rolsuper))))
$fn$;

comment on function app.review_writer_context(oid) is
  'True inside a controlled review path: the withheld review_state privilege '
  'AND a transaction-local intent marker that only the definer paths set. '
  'Measured first: a custom GUC is NOT a marker here, because PG 17 accepts '
  'revoke set on parameter for a custom name but does not enforce it, so a '
  'client can set_config it. The marker is a row in review_write_marks, which '
  'no client role can write. A direct migration-role session is exempt -- it '
  'owns the tables and was never in the threat model; no application context '
  'can reach the exemption: a definer call inside a client or worker session '
  'has current_user = the owner but session_user = the connection role.';

-- ---------------------------------------------------------------------------
-- 2. The child lock keeps a distinct rule: the parent is guarded, and the
--    CONTROLLED path is refused there too, not just the client.
-- ---------------------------------------------------------------------------
-- 0046's child lock skipped its protected-children check whenever the caller
-- held the privilege, which kept tenant cascades (owner context, no intent)
-- working. Under the redefined review_writer_context that skip would
-- silently stop matching -- a tenant wipe would run INTO the check. The
-- primitive it wants is the privilege WITHOUT the intent: system cascades
-- pass as before, a client (no privilege) faces the check, and the controlled
-- path (privilege AND intent) faces it too -- deleting a parent must not be
-- a way to cascade-destroy protected children without one gate, one reason
-- and one audit entry per child. app.delete_approved_record pre-checks the
-- same condition with a message that names the child; this trigger is the
-- backstop behind it.
create or replace function app.tg_reviewed_child_lock() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
declare
  v_spec  text;
  v_child text;
  v_col   text;
  v_found boolean;
begin
  foreach v_spec in array tg_argv loop
    v_child := pg_catalog.split_part(v_spec, ':', 1);
    v_col   := pg_catalog.split_part(v_spec, ':', 2);

    -- A system cascade (the tenant wipe): privileged, no intent. Skip.
    if app.review_privilege_context(
         ('public.' || pg_catalog.quote_ident(v_child))::regclass)
       and not app.review_write_intent() then
      continue;
    end if;

    execute pg_catalog.format(
      'select exists (select 1 from public.%I c
                       where c.tenant_id = $1 and c.%I = $2
                         and c.review_state in
                             (''submitted'', ''under_review'',
                              ''resubmitted'', ''approved''))',
      v_child, v_col)
      into v_found using old.tenant_id, old.id;

    if v_found then
      raise exception
        'deleting %.% would cascade to public.% rows that are under review or '
        'approved, which cannot be destroyed through a parent: resolve or '
        'reopen those records first, or delete each one through '
        'app.delete_approved_record, which gates on Owner/Admin, requires a '
        'reason and writes the audit entry (spec 005 FR-009/FR-010, T038/T039)',
        tg_table_schema, tg_table_name, v_child
        using errcode = '42501';
    end if;
  end loop;

  return old;
end $fn$;

-- ---------------------------------------------------------------------------
-- 3. transition_record: announce intent; name system approvals for what they
--    are. Body otherwise identical to 0041's.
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

comment on function app.transition_record(text, uuid, app.review_state, text) is
  'The only writer of review_state (FR-002). Validates entity, matrix, role and '
  'the self-approval ban, then updates the row, writes the review entry and the '
  'audit row in one transaction (spec 005 data-model section 6). A system '
  'transition is one with no end user on a TRUSTED connection (migration 0041); '
  'a client session with no identity is refused, not exempted. Sets the '
  'review-write intent marker at entry (0047) and writes review.auto_approved '
  'for a system approval.';

-- ---------------------------------------------------------------------------
-- 4. app.edit_approved_record (contract §5, FR-009).
-- ---------------------------------------------------------------------------
create or replace function app.edit_approved_record(
  p_entity_type text,
  p_entity_id   uuid,
  p_changes     jsonb,
  p_reason      text default null
) returns jsonb
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_type      app.reviewable_dimension;
  v_tenant    uuid;
  v_from      app.review_state;
  v_actor     uuid := auth.uid();
  v_system    boolean;
  v_policy    app.approved_edit_policy;
  v_before    jsonb;
  v_after     jsonb;
  v_version   integer;
  v_set_sql   text;
  v_history   uuid;
begin
  perform app.begin_review_write();

  begin
    v_type := p_entity_type::app.reviewable_dimension;
  exception when others then
    raise exception 'edit_approved_record: % is not a reviewable dimension', p_entity_type
      using errcode = 'P0011';
  end;

  v_system := v_actor is null and app.is_trusted_execution();

  -- The row, read FOR UPDATE so a concurrent edit of the same record
  -- serialises here and the version number it reads is the one it writes
  -- after. The whole-row capture is the version row's "before" (§4:
  -- to_jsonb of the old row).
  execute pg_catalog.format(
            'select t.tenant_id, t.review_state, to_jsonb(t) from public.%I t'
            ' where t.id = $1 for update',
            v_type)
     into v_tenant, v_from, v_before
    using p_entity_id;

  if v_tenant is null then
    raise exception 'edit_approved_record: no such record'
      using errcode = 'P0002';
  end if;

  -- Tenant visibility is checked BEFORE the record's state is reported, and
  -- an out-of-tenant id now answers exactly what an unminted one answers.
  -- Reporting the state first let a caller distinguish "exists in another
  -- tenant, and is draft" (P0011) from "does not exist" (P0002), handing them
  -- a record's existence AND its review state for a guessed uuid, with no
  -- membership and outside RLS -- the read path's whole isolation story. The
  -- old 42501 "not a member of tenant %" also echoed the tenant id back.
  -- Found in review 2026-12-12: 491 assertions 32-33 had codified the leak
  -- while the comment above them claimed a cross-tenant id tells the caller
  -- nothing.
  if not v_system and not app.is_member(v_tenant) then
    raise exception 'edit_approved_record: no such record'
      using errcode = 'P0002';
  end if;

  if v_from <> 'approved' then
    raise exception 'edit_approved_record: the record is not approved (found %)',
      coalesce(v_from::text, 'null')
      using errcode = 'P0011';
  end if;

  -- Who may edit an approved record at all: the dimension writers. The
  -- version row's editor_id is who the self-approval ban will hold to, so an
  -- edit is not a side door around review -- the editor loses the record to
  -- their own ban (P0012, proven in 491).
  if not v_system
     and not app.has_role(v_tenant, array['owner','admin','analyst']::app.member_role[]) then
    raise exception 'edit_approved_record: editing an approved record requires Analyst, Admin or Owner'
      using errcode = '42501';
  end if;

  -- The changes must name real, editable columns. A protected column or an
  -- unknown key is refused rather than ignored: an ignored key would answer
  -- a narrower question than the caller believes they asked.
  if p_changes is null or not pg_catalog.jsonb_typeof(p_changes) = 'object' then
    raise exception 'edit_approved_record: changes must be a JSON object'
      using errcode = 'P0013';
  end if;

  if exists (select 1 from pg_catalog.jsonb_object_keys(p_changes) k
              where k = any (array['tenant_id','id','review_state',
                                   'created_at','updated_at','archived_at'])) then
    raise exception
      'edit_approved_record: tenant_id, id, review_state, created_at, updated_at and archived_at cannot be changed by an approved edit'
      using errcode = 'P0013';
  end if;

  select coalesce(pg_catalog.string_agg(
           pg_catalog.format('%1$I = ($2::jsonb ->> %1$L)::%2$s',
                             a.attname,
                             pg_catalog.format_type(a.atttypid, a.atttypmod)),
           ', ' order by a.attname), '')
    into v_set_sql
    from pg_catalog.jsonb_object_keys(p_changes) k
    join pg_catalog.pg_attribute a
      on a.attrelid = pg_catalog.format('public.%I', v_type)::regclass
     and a.attname = k and a.attnum > 0
   where a.attname <> all (array['tenant_id','id','review_state',
                                'created_at','updated_at','archived_at']);

  if (select count(*) from pg_catalog.jsonb_object_keys(p_changes))
     <> (select count(*)
           from pg_catalog.jsonb_object_keys(p_changes) k
           join pg_catalog.pg_attribute a
             on a.attrelid = pg_catalog.format('public.%I', v_type)::regclass
            and a.attname = k and a.attnum > 0
          where a.attname <> all (array['tenant_id','id','review_state',
                                       'created_at','updated_at','archived_at'])) then
    raise exception 'edit_approved_record: changes name a column that % does not have',
      v_type
      using errcode = 'P0013';
  end if;

  if v_set_sql = '' then
    raise exception 'edit_approved_record: no changes were supplied'
      using errcode = 'P0013';
  end if;

  select t.approved_edit_policy into v_policy
    from public.tenants t where t.id = v_tenant;

  -- The next version number, read under the row lock taken above.
  select coalesce(max(h.version_no), 0) + 1 into v_version
    from public.record_history h
   where h.tenant_id = v_tenant and h.entity_type = v_type
     and h.entity_id = p_entity_id;

  if v_policy = 'allow_with_audit' then
    -- Admin/Owner only, reason mandatory (FR-009). The record stays approved
    -- and contributing: the figures never blink, and the version row plus the
    -- audit entry are the whole record of what changed.
    if not v_system
       and not app.has_role(v_tenant, array['owner','admin']::app.member_role[]) then
      raise exception 'edit_approved_record: allow_with_audit requires Admin or Owner'
        using errcode = '42501';
    end if;
    if p_reason is null or p_reason !~ '[^[:space:]]' then
      raise exception 'edit_approved_record: allow_with_audit requires a reason'
        using errcode = 'P0013';
    end if;

    execute pg_catalog.format('update public.%I set %s where id = $1',
                              v_type, v_set_sql)
      using p_entity_id, p_changes;

    execute pg_catalog.format('select to_jsonb(t) from public.%I t where t.id = $1',
                              v_type)
      into v_after using p_entity_id;

    insert into public.record_history
           (tenant_id, entity_type, entity_id, version_no,
            "before", "after", editor_id, reason)
    values (v_tenant, v_type, p_entity_id, v_version,
            v_before, v_after, v_actor, p_reason)
    returning id into v_history;

    perform audit.write(
              v_tenant, 'review.approved_edited', v_type::text, p_entity_id,
              pg_catalog.jsonb_build_object('policy', 'allow_with_audit',
                                            'version_no', v_version,
                                            'reason', p_reason),
              case when v_system then 'system' else 'user' end::app.actor_type,
              v_actor);

    return pg_catalog.jsonb_build_object(
             'history_id', v_history, 'version_no', v_version,
             'policy', 'allow_with_audit', 'review_state', 'approved');
  end if;

  -- reopen_review (the default). The reason is OPTIONAL here (data-model.md
  -- line 71): the version row's job is the before/after and the editor, not
  -- the note. The record moves to under_review and leaves every approved view
  -- in the same transaction -- FR-009's immediate-visibility rule.
  execute pg_catalog.format(
            'update public.%I set %s, review_state = ''under_review''::app.review_state'
            ' where id = $1',
            v_type, v_set_sql)
    using p_entity_id, p_changes;

  execute pg_catalog.format('select to_jsonb(t) from public.%I t where t.id = $1',
                            v_type)
    into v_after using p_entity_id;

  insert into public.record_history
         (tenant_id, entity_type, entity_id, version_no,
          "before", "after", editor_id, reason)
  values (v_tenant, v_type, p_entity_id, v_version,
          v_before, v_after, v_actor, p_reason)
  returning id into v_history;

  -- The review entry, shaped exactly like a transition's: the reviewer who
  -- next claims the record sees who reopened it and why.
  insert into public.record_reviews
         (tenant_id, entity_type, entity_id, actor_id, actor_type,
          from_state, to_state, reason)
  values (v_tenant, v_type, p_entity_id, v_actor,
          case when v_system then 'system' else 'user' end::app.actor_type,
          'approved', 'under_review', p_reason);

  perform audit.write(
            v_tenant, 'review.reopened', v_type::text, p_entity_id,
            pg_catalog.jsonb_build_object('policy', 'reopen_review',
                                          'version_no', v_version,
                                          'reason', p_reason),
            case when v_system then 'system' else 'user' end::app.actor_type,
            v_actor);

  return pg_catalog.jsonb_build_object(
           'history_id', v_history, 'version_no', v_version,
           'policy', 'reopen_review', 'review_state', 'under_review');
end $fn$;

comment on function app.edit_approved_record(text, uuid, jsonb, text) is
  'The controlled path for changing an approved record (FR-009). Applies the '
  'tenant approved_edit_policy: reopen_review (default) writes the version row '
  'and moves the record to under_review, leaving every approved view at once; '
  'allow_with_audit (Admin/Owner, reason mandatory) applies the change and '
  'keeps the record contributing. The editor is recorded and becomes the '
  'self-approval ban''s last editor. The reason is optional under reopen_review '
  'and mandatory otherwise; P0013 is the missing-input refusal.';

-- ---------------------------------------------------------------------------
-- 5. app.delete_approved_record (FR-010).
-- ---------------------------------------------------------------------------
create or replace function app.delete_approved_record(
  p_entity_type text,
  p_entity_id   uuid,
  p_reason      text
) returns bigint
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_type    app.reviewable_dimension;
  v_tenant  uuid;
  v_from    app.review_state;
  v_actor   uuid := auth.uid();
  v_system  boolean;
  v_before  jsonb;
  v_fk      record;
  v_found   boolean;
  v_audit   bigint;
begin
  perform app.begin_review_write();

  begin
    v_type := p_entity_type::app.reviewable_dimension;
  exception when others then
    raise exception 'delete_approved_record: % is not a reviewable dimension', p_entity_type
      using errcode = 'P0011';
  end;

  v_system := v_actor is null and app.is_trusted_execution();

  execute pg_catalog.format(
            'select t.tenant_id, t.review_state, to_jsonb(t) from public.%I t'
            ' where t.id = $1 for update',
            v_type)
     into v_tenant, v_from, v_before
    using p_entity_id;

  if v_tenant is null then
    raise exception 'delete_approved_record: no such record'
      using errcode = 'P0002';
  end if;

  -- Same ordering fix as edit_approved_record above: this path had no
  -- membership check at all before reporting state -- has_role() came later,
  -- so the state report was reached first.
  if not v_system and not app.is_member(v_tenant) then
    raise exception 'delete_approved_record: no such record'
      using errcode = 'P0002';
  end if;

  if v_from <> 'approved' then
    raise exception 'delete_approved_record: the record is not approved (found %)',
      coalesce(v_from::text, 'null')
      using errcode = 'P0011';
  end if;

  -- FR-010: Admin or Owner, whatever the approved-edit policy says.
  if not v_system
     and not app.has_role(v_tenant, array['owner','admin']::app.member_role[]) then
    raise exception 'delete_approved_record: deleting an approved record requires Admin or Owner'
      using errcode = '42501';
  end if;

  if p_reason is null or p_reason !~ '[^[:space:]]' then
    raise exception 'delete_approved_record: a reason is mandatory (FR-010)'
      using errcode = 'P0013';
  end if;

  -- A parent delete must not be a way to cascade-destroy protected children
  -- without one gate, one reason and one audit entry per child. The pairs are
  -- derived from the FK catalog exactly as 0046 derived them; the child lock
  -- is the backstop behind this check, with a message that names the child.
  for v_fk in
    select src.relname as child, x.childcol as col
      from pg_constraint con
      join pg_class src on src.oid = con.conrelid
      cross join lateral (
        select a.attname as childcol
          from unnest(con.conkey) u(att)
          join pg_attribute a
            on a.attrelid = con.conrelid and a.attnum = u.att
         where a.attname <> 'tenant_id'
      ) x
     where con.contype = 'f'
       and con.confdeltype = 'c'
       and con.confrelid = pg_catalog.format('public.%I', v_type)::regclass
       and exists (select 1 from pg_attribute ra
                    where ra.attrelid = con.conrelid
                      and ra.attname = 'review_state' and ra.attnum > 0)
  loop
    execute pg_catalog.format(
              'select exists (select 1 from public.%I c
                                where c.tenant_id = $1 and c.%I = $2
                                  and c.review_state in
                                      (''submitted'', ''under_review'',
                                       ''resubmitted'', ''approved''))',
              v_fk.child, v_fk.col)
      into v_found using v_tenant, p_entity_id;
    if v_found then
      raise exception
        'delete_approved_record: deleting this % would cascade to public.% rows that are under review or approved; resolve or reopen those records first',
        v_type, v_fk.child
        using errcode = '42501';
    end if;
  end loop;

  execute pg_catalog.format('delete from public.%I where id = $1', v_type)
    using p_entity_id;

  -- SELECT INTO, not PERFORM INTO: plpgsql treats a trailing INTO on PERFORM
  -- as part of the QUERY, which makes the statement a SELECT INTO TABLE that
  -- tries to CREATE unqualified under the empty search_path and dies 3F000
  -- ("no schema has been selected to create in") -- found by 491 test 37.
  select audit.write(
           v_tenant, 'review.deleted_approved', v_type::text, p_entity_id,
           pg_catalog.jsonb_build_object('reason', p_reason,
                                         'before', v_before),
           case when v_system then 'system' else 'user' end::app.actor_type,
           v_actor)
    into v_audit;

  return v_audit;
end $fn$;

comment on function app.delete_approved_record(text, uuid, text) is
  'The controlled path for deleting an approved record (FR-010). Admin or '
  'Owner only, a mandatory reason, an audit entry naming it, and a refusal '
  'when ON DELETE CASCADE children are still protected -- each child must be '
  'resolved through its own gate first. Returns the audit row id.';

-- ---------------------------------------------------------------------------
-- 6. app.try_auto_approve (FR-011).
-- ---------------------------------------------------------------------------
-- Eligibility is decided per data-model §2 and FR-011: the tenant has enabled
-- auto-approval, a threshold is set, the dimension is listed, the record is
-- AI-extracted and at or above the threshold, and it is sitting at submitted.
-- An ineligible record returns FALSE -- "try" semantics: the AI ingest path
-- calls this after every insert, and ineligibility is the ordinary case, not
-- an error. An eligible record walks the matrix exactly as a human approval
-- does -- submitted -> under_review -> approved, through transition_record,
-- as the system actor -- so the review entries, the audit rows and the
-- self-approval semantics are the human path's, with actor_type = 'system'
-- and the audit action review.auto_approved.
--
-- The caller is spec 007's AI ingest path and is granted to service_role
-- only. Nothing in this schema invokes it yet; that is the recorded answer to
-- T035's "no caller" question -- the function and its rules exist and are
-- proven before the path that needs them lands.
create or replace function app.try_auto_approve(
  p_entity_type text,
  p_entity_id   uuid
) returns boolean
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_type       app.reviewable_dimension;
  v_tenant     uuid;
  v_from       app.review_state;
  v_method     text;
  v_confidence  numeric;
  v_enabled    boolean;
  v_threshold   numeric;
  v_dimensions  text[];
begin
  begin
    v_type := p_entity_type::app.reviewable_dimension;
  exception when others then
    return false;
  end;

  -- An absent or cross-tenant id is indistinguishable from an ineligible one:
  -- false, and nothing about the record is disclosed.
  execute pg_catalog.format(
            'select tenant_id, review_state, method, confidence from public.%I'
            ' where id = $1',
            v_type)
     into v_tenant, v_from, v_method, v_confidence
    using p_entity_id;

  if v_tenant is null then
    return false;
  end if;

  select t.auto_approve_enabled, t.ai_confidence_threshold, t.auto_approve_dimensions
    into v_enabled, v_threshold, v_dimensions
    from public.tenants t where t.id = v_tenant;

  if not coalesce(v_enabled, false)
     or v_threshold is null
     -- coalesce(..., false), not a bare NOT: `x = any (array[null])` is NULL,
     -- `not NULL` is NULL, and a NULL disjunct leaves the whole OR-chain NULL
     -- when every other test is false -- `if NULL then` does not fire, so the
     -- refusal was SKIPPED and an UNLISTED dimension auto-approved. Measured:
     -- `auto_approve_dimensions = array[null]::text[]` stores fine, there is
     -- no constraint against it. Latent only because method='ai' is still
     -- refused ("provenance method not yet supported"), so this would have
     -- gone live with spec 007 rather than failing now.
     or not coalesce(v_type::text = any (coalesce(v_dimensions, array[]::text[])), false)
     or v_method <> 'ai'
     or v_confidence is null or v_confidence < v_threshold
     or v_from <> 'submitted' then
    return false;
  end if;

  -- The human path, walked by the system. Both calls run as the system actor
  -- (no auth.uid on a service connection), so the role checks and the
  -- self-approval ban are bypassed by design and the entries are attributed
  -- to actor_type = 'system' -- "identical in shape to a human approval"
  -- (FR-011), with the audit action review.auto_approved for the approval.
  perform app.transition_record(v_type, p_entity_id, 'under_review');
  perform app.transition_record(v_type, p_entity_id, 'approved');
  return true;
end $fn$;

comment on function app.try_auto_approve(text, uuid) is
  'System auto-approval of an eligible AI record (FR-011). Eligibility: tenant '
  'enabled, threshold set, dimension listed, method ai, confidence at or above '
  'the threshold, record at submitted. Ineligible returns false (the ordinary '
  'case for the ingest path); eligible walks submitted -> under_review -> '
  'approved through transition_record as the system actor. The caller is spec '
  '007''s AI ingest path; the grant is service_role only.';

-- ---------------------------------------------------------------------------
-- Grants.
-- ---------------------------------------------------------------------------
-- `create function` grants EXECUTE to PUBLIC; nothing in `app` may be
-- executable by anon (010_grants assertion 6).
revoke all on function app.begin_review_write() from public;
revoke all on function app.review_write_intent() from public;
revoke all on function app.review_privilege_context(oid) from public;
revoke all on function app.review_writer_context(oid) from public;
revoke all on function app.tg_reviewed_child_lock() from public;
revoke all on function app.transition_record(text, uuid, app.review_state, text) from public;
revoke all on function app.edit_approved_record(text, uuid, jsonb, text) from public;
revoke all on function app.delete_approved_record(text, uuid, text) from public;
revoke all on function app.try_auto_approve(text, uuid) from public;

-- The read helpers keep 0030's posture: callable so a session can ask the
-- question the guards ask. begin_review_write gets NO grant to any role: it
-- is called only from inside definer functions, which run as the owner and
-- need no grant, and a direct client call would be exactly the forge the
-- marker exists to make impossible. The child lock needs none -- Postgres
-- does not check EXECUTE on a function invoked by a trigger.
grant execute on function app.review_write_intent() to authenticated, service_role;
grant execute on function app.review_privilege_context(oid) to authenticated, service_role;
grant execute on function app.review_writer_context(oid) to authenticated, service_role;

-- transition_record and the two controlled functions guard themselves on
-- every path -- membership, then roles, then the reason -- which is what
-- makes a grant to authenticated safe: the arguments are the caller's to
-- pass and not theirs to be trusted with (0030's posture, unchanged).
grant execute on function app.transition_record(text, uuid, app.review_state, text)
  to authenticated, service_role;
grant execute on function app.edit_approved_record(text, uuid, jsonb, text)
  to authenticated, service_role;
grant execute on function app.delete_approved_record(text, uuid, text)
  to authenticated, service_role;

-- try_auto_approve: the ingest path only. Not granted to authenticated -- a
-- client has no business triggering auto-approval, whatever the tenant's
-- settings, because the decision is the system's.
grant execute on function app.try_auto_approve(text, uuid) to service_role;
