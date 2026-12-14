-- 0050 — erasure disables the account and replaces its address (spec 001 T077,
-- FR-045a).
--
-- FR-045a: "The erased person's account MUST be retained and disabled, with
-- their email address replaced by a unique value that can receive no mail —
-- never deleted." Migration 0006's `app.erase_person` pseudonymised the
-- PROFILE only. The `auth.users` row kept the person's real address and stayed
-- able to sign in, so an "erased" person was neither erased nor locked out:
-- the address — the most identifying detail held — survived the erasure, and
-- the account remained usable. Found by `supabase/tests/140_erasure.sql`,
-- written first and failing 3 of 13 against 0006's body.
--
-- What changes, all inside the one call and under the same FOR UPDATE lock
-- that already makes erasure idempotent:
--   * `auth.users.email` → `erased+<user id>@erased.invalid`. `.invalid` is
--     reserved by RFC 6761 and can never resolve, so no mail can be delivered;
--     the user id makes it unique per account, as FR-045a requires, and is
--     already the account's identity, so it discloses nothing new.
--   * `auth.users.banned_until` → now() + 1000 years: GoTrue refuses sign-in
--     and token refresh for a banned user, which is how Supabase disables an
--     account. Finite, NOT 'infinity': GoTrue scans this column into a Go
--     `time.Time`, which cannot hold an infinite timestamp, so an infinite
--     ban would make every admin read that touches the row fail with a scan
--     error (Supabase's own ban API takes a finite `ban_duration` for this
--     reason).
--   * the name GoTrue copied into `raw_user_meta_data`, and the address held
--     in `auth.identities.identity_data`, are removed too — otherwise the
--     detail erased from the profile and the account would survive one table
--     over.
--   * live sessions are ended, so a token issued before the erasure cannot be
--     refreshed into a session after it.
-- The account row itself is retained: it is the only thing that keeps two
-- erased people distinguishable in the audit trail (FR-045), which is why
-- `audit_log.actor_id` is ON DELETE RESTRICT (D50). Pending email-change and
-- recovery tokens are cleared with it, since each would carry or deliver to
-- the old address.
--
-- Forward-only: 0006 is on `main`, so the body is replaced here under the same
-- signature. `create or replace` keeps the ACL (service_role only; 0006 and the
-- blanket revoke from PUBLIC), which `110_profiles.sql` asserts.

create or replace function app.erase_person(p_user uuid) returns void
language plpgsql security definer set search_path = '' as $fn$
declare
  v_existing    timestamptz;
  v_placeholder text := 'erased+' || p_user::text || '@erased.invalid';
begin
  if p_user is null then
    raise exception 'erase_person requires a user id' using errcode = '22004';
  end if;

  -- FOR UPDATE, so a second concurrent call blocks here and then reads the
  -- committed `erased_at` rather than its own stale snapshot (0006).
  select erased_at into v_existing from public.profiles
    where user_id = p_user for update;
  if not found then
    raise exception 'no profile for %', p_user using errcode = 'P0003';
  end if;
  if v_existing is not null then
    return;   -- idempotent: erasure is one-way and never re-stamped
  end if;

  update public.profiles
     set full_name      = 'Erased person',
         last_tenant_id = null,
         erased_at      = pg_catalog.now()
   where user_id = p_user;

  -- FR-045a: retained, disabled, and unable to receive mail.
  update auth.users
     set email                      = v_placeholder,
         banned_until               = now() + interval '1000 years',
         raw_user_meta_data         = coalesce(raw_user_meta_data, '{}'::jsonb)
                                        - 'full_name' - 'name' - 'email',
         email_change               = '',
         email_change_token_new     = '',
         email_change_token_current = '',
         recovery_token             = '',
         confirmation_token         = '',
         updated_at                 = pg_catalog.now()
   where id = p_user;

  update auth.identities
     set identity_data = pg_catalog.jsonb_set(identity_data, '{email}',
                                              pg_catalog.to_jsonb(v_placeholder))
                         - 'full_name' - 'name'
   where user_id = p_user and identity_data ? 'email';

  delete from auth.sessions where user_id = p_user;

  perform audit.write_platform('person.erased', 'profile', p_user,
                               pg_catalog.jsonb_build_object('erased_at', pg_catalog.now()));
end $fn$;
