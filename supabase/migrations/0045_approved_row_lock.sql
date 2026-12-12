-- 0045_approved_row_lock.sql
-- Spec 005, FR-008/FR-009/FR-010: close the approved half of the reviewed-row
-- lock.
--
-- THE DEFECT. `app.tg_reviewed_row_lock()`, as shipped in
-- `0030_review_transition.sql`, refuses a client-session write only when the
-- row's state is one of `submitted`, `under_review`, `resubmitted`. An
-- **approved** row was not in that list, and the per-dimension policies grant
-- DELETE and UPDATE to `analyst` (and `admin`, `owner`) for ordinary work. The
-- two facts together meant an Analyst could permanently delete an approved
-- record straight through PostgREST: no Owner/Admin gate, no mandatory reason,
-- no `review.deleted_approved` audit row. Verified against the live stack on
-- 2026-12-12 -- `DELETE 1`, snapshot count 1 -> 0 -- not inferred from the
-- policy text.
--
-- Spec 005 never intended the raw client path to reach an approved record:
-- `data-model.md` section 6 and `contracts/sql-interface.md` section 5 route
-- every approved change through `app.edit_approved_record`, which applies the
-- tenant's `approved_edit_policy`, demands a reason, and writes the audit entry
-- in the same transaction. The guard was simply never widened to match. The
-- registry has carried the audit actions for this since spec 005 landed
-- (`review.approved_edited`, `review.deleted_approved`), which is the clearest
-- evidence the omission was an oversight rather than a decision.
--
-- WHY THE SAME DISCRIMINATOR, NOT A ROLE TEST. The new branch reuses
-- `app.review_writer_context(tg_relid)` -- `has_column_privilege(current_user,
-- relid, 'review_state', 'UPDATE')` -- exactly as the in-review branch does.
-- Only `postgres` holds that privilege; no client role has it and none can
-- grant itself one. So a security-definer function owned by that role passes
-- and every client session is refused, whatever its membership role. That
-- matters for the Owner case: an Owner *may* delete an approved record, but the
-- authority is the reason and the audit row the controlled function writes, not
-- the role, so the raw path is closed to them too. It also means
-- `app.edit_approved_record` will pass this guard unchanged the moment it is
-- written, the same way `app.transition_record` already does -- a role test
-- would have had to be revisited then.
--
-- SCOPE, STATED PLAINLY. Until `app.edit_approved_record` exists (T035), an
-- approved record cannot be changed from any client session at all. That is a
-- real reduction in capability and it is deliberate: the alternative is leaving
-- irreversible deletion open to a role the spec never granted it to. It costs
-- nothing today -- the API exposes no dimension PATCH or DELETE route (only
-- `/analysis/comparison`, the executive dashboard, `/tenant`, `/healthz`,
-- `/readyz`), so no shipped path mutates a dimension row -- but it makes T035
-- genuinely blocking rather than merely desirable, and T035 records that.
--
-- Forward-only: `0030` is on this branch and `0041` already re-created
-- `app.transition_record`, so the function is replaced in a NEW file rather
-- than edited. `create or replace function` keeps every existing trigger
-- pointing at it; no trigger is dropped or re-attached, and the eleven
-- attachments `0030` made are asserted intact by
-- `supabase/tests/480_approved_row_lock.sql` test 9.
--
-- Proof of effect: withholding this file fails 5 of that file's 9 assertions
-- (1-5). The other four -- a draft row still deletable, an in-review row still
-- frozen, a writer context still able to mutate, the lock attached to all
-- eleven dimensions -- pass before and after, which is what shows the change
-- adds a state rather than widening into ordinary work.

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

  -- Added in 0045. Separate branch, and a separate message: "under review" is
  -- not true of an approved record, and the reader needs to be told which path
  -- to use rather than only that they were refused.
  if old.review_state = 'approved'
     and not app.review_writer_context(tg_relid) then
    raise exception
      '%.% is approved and cannot be % from a client session; an approved '
      'record changes only through app.edit_approved_record, which applies the '
      'tenant approved_edit_policy, requires a reason and writes the audit '
      'entry (spec 005 FR-009/FR-010)',
      tg_table_schema, tg_table_name, lower(tg_op)
      using errcode = '42501';
  end if;

  if tg_op = 'DELETE' then
    return old;
  end if;
  return new;
end $fn$;

comment on function app.tg_reviewed_row_lock() is
  'Refuses a client-session UPDATE or DELETE of a row that is under review '
  '(submitted / under_review / resubmitted) or approved. Approved was added in '
  '0045: it had been omitted, and the dimension policies grant DELETE to '
  'analyst, so an approved record could be deleted with no Owner/Admin gate, '
  'no reason and no audit entry. The discriminator is '
  'app.review_writer_context, not the caller''s role, so the controlled path '
  'app.edit_approved_record will pass unchanged once it exists (T035).';
