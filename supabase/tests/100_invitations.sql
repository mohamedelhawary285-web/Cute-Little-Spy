-- pgTAP: invitations and acceptance — T017, FR-014.
--
-- The governing rule is that `app.accept_invitation` raises ONE identical
-- `P0002` for every failure. Anything else turns the function into an oracle for
-- which addresses have been invited to which tenant, so most of this file is
-- about the errors being indistinguishable rather than about the happy path.

begin;
select plan(17);

select tests.create_user('admin@inv.example')   as admin_id \gset
select tests.create_user('invited@inv.example') as inv_id   \gset
select tests.create_user('wrong@inv.example')   as wrong_id \gset
-- The expired and revoked fixtures below are addressed to these two, so each
-- refusal is accepted by its own recipient: the email check passes and expiry
-- or revocation is the only thing left to fail on. Authenticating as someone
-- else would short the test onto the address mismatch and never reach the
-- branch it names.
select tests.create_user('expired@inv.example') as exp_id   \gset
select tests.create_user('revoked@inv.example') as rev_id   \gset
select tests.create_tenant('inv-acme', 'active')     as acme     \gset
select tests.create_tenant('inv-dormant', 'suspended') as dormant \gset
select tests.join(:'acme', :'admin_id', 'owner');

-- ---------------------------------------------------------------------------
-- 1. token_hash is not readable, by anyone
-- ---------------------------------------------------------------------------
-- A readable hash is a usable hash: `accept_invitation` takes exactly that value
-- as its argument, so a SELECT grant on it would let any admin accept on
-- someone else's behalf. INSERT is a different matter and is granted: the API
-- computes the digest and writes it when the invitation is created. UPDATE is
-- withheld too, so a live token cannot be swapped for a known one.
-- Scoped to the client-facing roles: the table owner necessarily holds every
-- privilege on every column, and counting those made this assert 2 and fail
-- while the grants were in fact correct.
select is((select count(*) from information_schema.column_privileges
            where table_schema = 'public' and table_name = 'invitations'
              and column_name = 'token_hash'
              and grantee in ('anon', 'authenticated', 'service_role')
              and privilege_type in ('SELECT', 'UPDATE')),
          0::bigint,
          'no client role may read or overwrite invitations.token_hash');

-- ---------------------------------------------------------------------------
-- 2. one live invitation per address per tenant
-- ---------------------------------------------------------------------------
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'acme', 'invited@inv.example', 'analyst',
          sha256('good'::bytea), now() + interval '2 days');

-- The three refusal fixtures, created here for the reason above.
insert into public.invitations (tenant_id, email, role, token_hash, expires_at, created_at)
  values (:'acme', 'expired@inv.example', 'viewer', sha256('stale'::bytea),
          now() - interval '1 hour', now() - interval '2 hours');
insert into public.invitations (tenant_id, email, role, token_hash, expires_at, revoked_at)
  values (:'acme', 'revoked@inv.example', 'viewer', sha256('gone'::bytea),
          now() + interval '1 day', now());
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'dormant', 'invited@inv.example', 'viewer', sha256('asleep'::bytea),
          now() + interval '1 day');

select throws_ok(
  format($$insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
           values (%L, 'invited@inv.example', 'viewer', sha256('dup'::bytea),
                   now() + interval '2 days')$$, :'acme'),
  '23505'::char(5), NULL::text,
  'a second live invitation for the same address is refused'::text);

-- ---------------------------------------------------------------------------
-- 3-7. every failure path raises the same P0002
-- ---------------------------------------------------------------------------
select tests.authenticate_as('wrong@inv.example');
select throws_ok(
  format('select app.accept_invitation(%L::bytea)', sha256('good'::bytea)),
  'P0002'::char(5), 'invitation is not usable'::text,
  'the wrong person cannot accept: P0002'::text);

select throws_ok(
  format('select app.accept_invitation(%L::bytea)', sha256('no-such-token'::bytea)),
  'P0002'::char(5), 'invitation is not usable'::text,
  'a token that was never issued: the same P0002'::text);

-- Expired. Accepted by its own recipient, so expiry is the sole cause.
select tests.authenticate_as('expired@inv.example');
select throws_ok(
  format('select app.accept_invitation(%L::bytea)', sha256('stale'::bytea)),
  'P0002'::char(5), 'invitation is not usable'::text,
  'an expired invitation: the same P0002'::text);

-- Revoked. Likewise accepted by its own recipient, so revocation is the sole cause.
select tests.authenticate_as('revoked@inv.example');
select throws_ok(
  format('select app.accept_invitation(%L::bytea)', sha256('gone'::bytea)),
  'P0002'::char(5), 'invitation is not usable'::text,
  'a revoked invitation: the same P0002'::text);

-- A suspended tenant. Acceptance into a tenant that cannot be used is not a
-- success, and must not be distinguishable from any other refusal. The 'asleep'
-- token is addressed to invited@inv.example, so this is accepted as that person.
select tests.authenticate_as('invited@inv.example');
select throws_ok(
  format('select app.accept_invitation(%L::bytea)', sha256('asleep'::bytea)),
  'P0002'::char(5), 'invitation is not usable'::text,
  'an invitation into a suspended tenant: the same P0002'::text);

-- ---------------------------------------------------------------------------
-- 8-10. the happy path
-- ---------------------------------------------------------------------------
select lives_ok(
  format('select app.accept_invitation(%L::bytea)', sha256('good'::bytea)),
  'the invited person accepts');
select is((select role::text from public.memberships
            where tenant_id = :'acme' and user_id = :'inv_id'),
          'analyst',
          'the membership carries the invited role');

-- ---------------------------------------------------------------------------
-- 10. accepting twice is the same refusal, not a second membership
-- ---------------------------------------------------------------------------
-- This is the idempotence FR-014 relies on. The row lock plus `accepted_at`
-- plus the unique `(tenant_id, user_id)` key mean a replayed acceptance cannot
-- produce a second membership, and the error must not reveal that the first
-- attempt succeeded.
select throws_ok(
  format('select app.accept_invitation(%L::bytea)', sha256('good'::bytea)),
  'P0002'::char(5), 'invitation is not usable'::text,
  'a replayed acceptance: the same P0002'::text);

-- ---------------------------------------------------------------------------
-- 10b. FR-030: only an owner may mint an owner — through an invitation too
-- ---------------------------------------------------------------------------
-- The memberships guard fires on update and delete only, and the membership is
-- INSERTed inside a security-definer function, so the invitation row is where
-- the owner mint is gated, at INSERT: `invitations_insert` refuses an
-- owner-role invitation from a non-owner, and `tg_invitations_stamp_inviter`
-- overwrites `invited_by` with the principal that actually inserted the row.
-- Acceptance deliberately does NOT re-derive the rule from `invited_by`: that
-- column is nullable, client-supplied and ON DELETE SET NULL, so a later
-- demotion or account deletion would strand a live invitation forever.
select tests.create_user('trueadmin@inv.example') as tadmin_id \gset
select tests.join(:'acme', :'tadmin_id', 'admin');
select tests.create_user('victim@inv.example') as victim_id \gset

-- The forgery attempt: the owner creates an owner-role invitation while naming
-- someone else as the inviter — `inv_id`, the analyst who accepted above.
-- The insert is admitted, because the inserting user really is an owner, but
-- the named provenance is discarded.
select tests.authenticate_as('admin@inv.example');
select lives_ok(
  format($$insert into public.invitations (tenant_id, email, role, token_hash, invited_by, expires_at)
          values (%L, 'victim@inv.example', 'owner', sha256('poison'::bytea), %L,
                  now() + interval '2 days')$$, :'acme', :'inv_id'),
  'the owner can create an owner-role invitation');
select is((select invited_by from public.invitations
            where tenant_id = :'acme' and email = 'victim@inv.example'),
          :'admin_id'::uuid,
          'invited_by is stamped with the inserting principal, not the named one');

select tests.authenticate_as('trueadmin@inv.example');
select throws_ok(
  format($$insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
          values (%L, 'secondown@inv.example', 'owner', sha256('blocked'::bytea),
                  now() + interval '2 days')$$, :'acme'),
  '42501'::char(5), NULL::text,
  'an admin cannot create an owner-role invitation: 42501');
select lives_ok(
  format($$insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
          values (%L, 'thirdcol@inv.example', 'analyst', sha256('allowed'::bytea),
                  now() + interval '2 days')$$, :'acme'),
  'an admin can still invite every role except owner');

-- ---------------------------------------------------------------------------
-- 11-13. the record, read as the owner
-- ---------------------------------------------------------------------------
-- `invitations_select` and `audit_log_select` are owner-or-admin, and the person
-- who just accepted is an analyst, so these are checked as the owner. The
-- invitation is also located by address rather than by `token_hash`: that column
-- carries no select grant for any client role, and naming it in a WHERE clause
-- is itself a read, so filtering on it is refused outright.
select tests.authenticate_as('admin@inv.example');

select isnt((select accepted_at from public.invitations
              where tenant_id = :'acme' and email = 'invited@inv.example'), NULL,
          'the invitation is stamped accepted');
select is((select count(*) from public.memberships
            where tenant_id = :'acme' and user_id = :'inv_id'),
          1::bigint,
          'exactly one membership exists');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'invitation.accepted'),
          1::bigint,
          'acceptance wrote its audit row');

select * from finish();
rollback;
