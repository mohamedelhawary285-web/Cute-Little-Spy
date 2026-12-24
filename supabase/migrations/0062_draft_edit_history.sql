-- Migration 62 -- spec 015 T123 (A36, research R13): the last editor of a
-- pending record can no longer approve it.
--
-- Constitution X: nobody approves their own work. `app.transition_record`
-- already refuses the most recent editor in `record_history` (P0012), but only
-- approved-record edits (0047) were written there. An Analyst could edit a
-- colleague's draft and then approve it.
--
-- One trigger now writes a version for an edit of a record that is not
-- approved. `app.transition_record` needs no change.
--
-- HOW AN APPROVED EDIT IS LEFT ALONE. Not through app.review_write_intent():
-- that marker lasts to the end of the transaction, so an ordinary edit made
-- after any review step in the same transaction would go unrecorded. The rows
-- answer it instead. The approved-edit functions act only on a row that WAS
-- approved, and app.transition_record changes nothing but the state.
--
-- Edits made before this migration left no trace and cannot be recovered.

create or replace function app.tg_draft_edit_history() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare
  v_editor uuid := auth.uid();
  v_before jsonb := pg_catalog.to_jsonb(old);
  v_after  jsonb := pg_catalog.to_jsonb(new);
begin
  -- A job is nobody's edit; an empty editor would hide the last real one.
  if v_editor is null then
    return null;
  end if;

  if v_before - 'review_state' - 'updated_at'
     = v_after - 'review_state' - 'updated_at' then
    return null;
  end if;

  -- This UPDATE holds the row lock, so two edits of one record take their
  -- numbers in turn, as in app.edit_approved_record.
  insert into public.record_history
         (tenant_id, entity_type, entity_id, version_no,
          "before", "after", editor_id, reason)
  select new.tenant_id, tg_table_name, new.id,
         coalesce(max(h.version_no), 0) + 1,
         v_before, v_after, v_editor, 'Draft edit'
    from public.record_history h
   where h.tenant_id = new.tenant_id
     and h.entity_type = tg_table_name
     and h.entity_id = new.id;
  return null;
end $fn$;

comment on function app.tg_draft_edit_history() is
  'Writes a record_history version when a user edits a record that is not '
  'approved, so app.transition_record can refuse the last editor (Constitution '
  'X, A36). Approved edits write their own version in app.edit_approved_record.';

revoke all on function app.tg_draft_edit_history() from public;

-- The eleven reviewable tables of 0030. fx_rates is review-exempt. A later
-- reviewable table adds this trigger in its own migration;
-- 560_draft_edit_history.sql fails if one does not.
do $do$
declare t text;
begin
  foreach t in array array['companies','products','features','prices','revenue',
                           'market_share','reviews','messaging','headcount',
                           'locations','store_images']
  loop
    execute pg_catalog.format(
      'create trigger tg_%s_draft_edit_history
         after update on public.%I
         for each row when (old.review_state <> ''approved'')
         execute function app.tg_draft_edit_history()', t, t);
  end loop;
end $do$;
