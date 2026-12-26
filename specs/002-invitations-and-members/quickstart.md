# Quickstart: check that it works

Contracts: [http-api.md](./contracts/http-api.md) · [sql-interface.md](./contracts/sql-interface.md) · [ui-contract.md](./contracts/ui-contract.md)

## Prepare

Docker must be running. From the repository root:

```bash
pnpm install && uv sync
pnpm run db:start
pnpm run db:verify
```

Set `API_AUTH_URL`, the Supabase keys and the new settings in `http-api.md` from your local stack. No real Resend key is needed: the tests start a stand-in. Supabase's own emails arrive in the local mail inbox that `supabase status` shows.

## Automatic checks

```bash
pnpm run db:verify
uv run pytest apps/api
uv run pytest apps/worker
pnpm lint && pnpm typecheck && pnpm test
pnpm gen:client        # must leave no change
pnpm e2e               # mock API, English and Arabic
pnpm e2e:prod          # real sign-in, invitations and joining
```

## By hand

| # | Do | Expect |
|---|---|---|
| 1 | Sign in with a wrong password, then with an unknown address | The same message |
| 2 | Use a sign-in link twice | The second time nobody is signed in, and a new link is offered |
| 3 | Invite a new address in Arabic | An Arabic email; the list shows pending, then sent |
| 4 | Send it again, then open the first link | "Cannot be used" |
| 5 | Join with the new link | Choose a password, enter a name, land in the tenant |
| 6 | Join as a Field Supervisor with one region | "My area" shows it |
| 7 | Change that member's role while they are signed in | It applies on their next click |
| 8 | Open a form in one tab, switch tenant in another, save the form | The save is refused |
| 9 | Transfer ownership | Both people get an email; the roles are swapped |
| 10 | Download the filtered audit log and open it in Excel | The same entries, Arabic readable |

## On each hosted project, before release

Each of these changes a hosted project, so each needs the product owner's approval.

1. Apply the migrations through the normal pipeline.
2. Set the two changed email templates and the session limits (the limits need Pro).
3. Enter the secrets: `RESEND_API_KEY`, `WEB_PROXY_SECRET`. Set `CLIENT_ADDRESS_HEADER`, then confirm that a made-up header from outside is ignored.
4. Confirm that `select jobname from cron.job` lists `invitation-housekeeping`.
5. Send ten real invitations and compare the arrival times with SC-002.
