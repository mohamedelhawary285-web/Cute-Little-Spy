# Infrastructure, Environments and Operations

**Version:** 1.3 · **Date:** 2026-12-26 · Decisions: D1 (revised), D29, **D30 (region selected)**,
**D41**, **D46**. ADR 0007.

**v1.3 (26 Dec)** records the sign-in, invitation and email setting names of spec `002`
(`contracts/http-api.md` "Headers and settings"): names only, with no values.

**v1.2 (25 Dec)** records where the street map file is hosted and the settings it needs (§4, ADR 0016).

**v1.1 (2 Dec)** records the Data-API-off position per environment (**D41**), separates the selected
hosting region from the still-open residency approval (§9), and widens §4's secret list to one key
per selected AI provider (**D46**) with an explicit statement that platform AI credentials are
Platform Super Admin territory only.

## 1. Environments

| | **Development** | **Staging** | **Production** |
|---|---|---|---|
| Purpose | Feature work, migrations tried first, seeded fake data | Release candidate verification, load tests, UAT, internal pilot | Customer data only |
| Supabase | `cute-little-spy-dev` (`ntkpnqbpazmmgakhvwwp`, eu-central-1) | **not yet created** — blocked, see §2 | `cute-little-spy-prod` (`nlelmmvrnwsbufkhalcg`, eu-central-1) |
| Hostnames | `dev.littlecutespy.app`, `api.dev.littlecutespy.app` | `staging.littlecutespy.app`, `api.staging.littlecutespy.app` | `littlecutespy.app`, `api.littlecutespy.app` |
| Data | Generated seed + the product owner's sample files | Anonymised seed at production scale (20 competitors, 50k records). **Never a copy of production data** | Real customer data |
| Who may write | Claude Code, product owner | CI only (promotion) | CI only, after a gate |
| AI provider keys | dev key, low cap | dev key, low cap | prod key |
| Resend | dev key, test inboxes | dev key, test inboxes | prod key, real recipients |
| Auto-approve | may be toggled for testing | mirrors production defaults | off by default |
| Debug and seeding endpoints | enabled | disabled | **absent from the build** |
| **Supabase Data API** | **off** — exposed schemas: none | **off** | **off** |
| **`anon` privileges in `public`** | **none**, revoked by migration 1 and asserted by pgTAP | none | none |

**The Data API is off in every environment (D41, approved 2026-12-02 under action A18).** Decision D10 means the
browser never queries Postgres and Supabase JS is used for authentication only, so PostgREST serves
no purpose in this product. Leaving it on would make every table's RLS load-bearing against an
anonymous, internet-facing endpoint; setting exposed schemas to none removes that surface instead of
defending it. Turning it back on later would quietly re-expose every table in `public`, so it is a
decision rather than a setting. See `security.md` §1 (T1b) and §7.

**What is and is not captured as code.** `supabase/config.toml` holds the local-stack equivalent of
the hosted auth and API settings, so a laptop behaves like dev. The hosted projects are configured
through the dashboard or the Management API, which `config.toml` does not reach, so the P0
deliverable is the reviewed checklist in `design/p0-auth-and-contract.md` §2 applied to dev and
filed with the gate record. A drift check against the Management API is a **P1** candidate and is
listed as such rather than assumed.

**Why staging exists:** the pilot runs on production. Without a staging environment, verifying a
release candidate means testing unfinished work against customer data, which decision D29 forbids.
Staging is the only place a release candidate is exercised at production scale before promotion.

## 2. Blocked: the staging Supabase project

The organisation is on the **Free plan**, which allows two active projects. Dev and prod occupy
both; the old Sydney project is paused and should be deleted. Creating staging therefore requires
the **Pro plan** (about $25/month plus compute). Pro is needed before the pilot in any case, for
daily backups and because free projects pause after about a week of inactivity.

This is action **A3** in `../open-items.md` and is a prerequisite for Gate 2. No Supabase project
was created for staging in this revision, in line with the "do not provision" constraint on this
task.

## 3. Promotion

```
feature branch ──PR──► main ──► dev (automatic)
                               └─► staging (automatic on green CI, tagged RC)
                                        └─► production (manual approval at a gate)
```

- Container images are built once per commit and promoted by tag; the same image runs in staging
  and production. No rebuild between environments.
- Migrations are forward-only and applied in order dev → staging → prod by CI, never by hand and
  never in the dashboard. A migration that has not run on staging cannot run on production.
- **Mandatory precondition on a fresh Supabase project (staging, production), before its first
  `db push` (A33):** the `search_path` of the role that runs the push must include `extensions`,
  because `0021` declares `geography(Point, 4326)` unqualified. Read
  `pg_db_role_setting`; set `alter database postgres set search_path to "$user", public, extensions;`
  and, if a role-level row for `postgres` exists without `extensions`, the same with
  `alter role postgres`; confirm `show search_path` from a **new** session; only then push. Migration
  `0057` then refuses a project where PostGIS or a PostGIS-typed column resolved outside
  `extensions`. New migrations name PostGIS types and functions with the `extensions.` prefix.
- Configuration differs only by environment variables and Supabase project, never by code branch.
- Production deploys require a human approval in the GitHub Actions `production` environment.

## 4. Secrets per environment

GitHub Actions **environment-scoped** secrets (`development`, `staging`, `production`), injected
into Bunny Magic Containers at deploy: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `API_DB_URL`
(the `api_user` DSN), `RESEND_API_KEY_*`, `JWT_JWKS_URL`, `WEB_PROXY_SECRET` (the web and api
containers must receive the same value), and **one key per selected AI provider —
`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`** (D26, D46), plus the AWS credentials for
the Bedrock switch if D30's residency position tightens.

**Platform AI credentials are Platform Super Admin territory only.** They live in the environment,
never in an application table, never in a response body, and no tenant user or tenant Admin can
read, set or rotate them. A tenant may express a *provider preference* and may supply its own
bring-your-own key, which is stored in **Supabase Vault** and referenced by name from
`tenant_ai_settings.byo_key_ref` — never the key itself. Per-tenant keys therefore do not live
here. Rotation is in the runbook; no secret is ever committed, and the product owner enters every
key value personally.

**Pictures (spec `015`, D70).** The API stores and signs product and branch pictures with
`SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`. Only the `api` container gets that key: never `web`,
never a browser, never a log.

| Environment | Where the key comes from |
|---|---|
| Local | the local stack; the tests and the live run sign their own and read no file |
| Development, staging, production | the environment's own secret, entered by the product owner |

Without the two values pictures cannot be added, and the pages say an existing one could not be
loaded. Everything else works.

**Addresses the `web` container reads when it runs** (not secrets, and not fixed in the image, so one
image still serves staging and production):

| Variable | Value | Without it |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | the Supabase project's address | nobody can sign in, and the browser refuses pictures |
| `NEXT_PUBLIC_MAP_TILES_URL` | the full address of the street map file (ADR 0016): `https://maps.littlecutespy.app/branches.pmtiles` | branches are shown in their places without streets |

`src/lib/public-addresses.ts` reads them and, through `proxy.ts`, allows the browser to load data and pictures only from the app itself and
these two addresses.

**Settings for sign-in, invitations and email** (spec `002`; names only — the product owner enters
every secret value):

| Name | Read by | Purpose |
|---|---|---|
| `X-Client-Address` | API | Visitor's address forwarded by the web server; used only when `X-Web-Proxy-Secret` matches and the value is a valid IP address. Never logged |
| `X-Web-Proxy-Secret` | API | Carries the shared secret with `X-Client-Address`. Never logged |
| `WEB_PROXY_SECRET` | web and API | Shared secret; without it the API ignores `X-Client-Address` and uses the connecting address |
| `CLIENT_ADDRESS_HEADER` | web | The header the edge overwrites with the visitor's address; unset means no address is sent |
| `RESEND_API_KEY` | API | Sends invitation and ownership emails; without it every send is marked `failed` |
| `MAIL_FROM` | API | Sender of those emails |
| `WEB_BASE_URL` | API | Base address of the links in invitation emails |
| `MAIL_API_URL` | API | Email service endpoint; defaults to Resend, tests point it at a stand-in |

GitHub holds the Resend key as `RESEND_API_KEY_DEV` and `RESEND_API_KEY_PROD`, and the deployment
passes the right one to the api container as `RESEND_API_KEY` (`invitations.md`, the table of
secret places).

### The street map file

**Decision (product owner, 25 Dec 2026):** one static file behind a CDN, on **Bunny Storage with Bunny
CDN** in front, as ADR 0016 chose. Bunny already runs our containers and CDN, so this adds no
supplier. **Supabase Storage** is the alternative, and only after the organisation is on Pro (action
**A3**): the Free plan refuses files over 50 MB, Pro allows up to 500 GB, and the file is 1.3 GB.

| | |
|---|---|
| Storage zone | `lccs-maps`, region Frankfurt (DE) |
| Public address | `https://maps.littlecutespy.app/branches.pmtiles`: our own hostname, a CNAME to the Bunny pull zone, with TLS |
| Upload | Approved and done, 25 Dec 2026, after the product owner confirmed the zone name, the public address and the range and CORS checks |

**State on 25 Dec 2026:** the storage zone, the pull zone (also named `lccs-maps`), the DNS record (in
Cloudflare, "DNS only", so Cloudflare does not proxy it) and the certificate exist, with the settings
below. The small `range-test.pmtiles` passed the checks of step 2 for all four app addresses, the product
owner confirmed them, and **the real map is uploaded** as `branches.pmtiles` (1,348,245,508 bytes; a
full download has the SHA-256 of ADR 0016). A first request deep in it answers `206` in about 1.3
seconds and a repeated one in 0.2. No deployed environment has `NEXT_PUBLIC_MAP_TILES_URL` yet.

**The storage password and any Bunny API key are never committed**, written in a document or pasted in
a chat. The upload reads the password from the environment variable `BUNNY_STORAGE_PASSWORD`, set only
in the terminal that uploads. The app never needs it.

**One name, one content.** `branches.pmtiles` is uploaded once and never overwritten, because it is
cached for a year: after an overwrite the CDN and browsers would mix pieces of the old and the new
file. The first file's name has no date, unlike ADR 0016's rule; each later file gets one
(`branches-20270324.pmtiles`), and the switch is the value of `NEXT_PUBLIC_MAP_TILES_URL`.

The browser reads small pieces of the file with `Range` requests, from another address than the
page's. The settings below make that work.

| Where | Setting | Why |
|---|---|---|
| Storage zone | `lccs-maps`, main region Frankfurt (DE); no other region needed | ADR 0016. Uploads over HTTP may be up to 130 GB |
| Pull zone, origin | The storage zone, on `maps.littlecutespy.app` with TLS, HTTPS only | |
| Pull zone, caching | **Optimize for large object delivery** (also called "for video"): on | Without it, a range of a file that is not cached yet makes the CDN fetch all 1.3 GB first |
| Pull zone, edge rule for `*.pmtiles` | **Override Cache Time** and **Override Browser Cache Time**: one year (31536000 seconds) | Smart Cache does not know this extension and would send every request to the storage zone. A year is safe because a file is never overwritten |
| Pull zone, caching | Ignore the query string | One cached copy of each piece |
| Pull zone, compression | None for `.pmtiles`; upload as `application/octet-stream` | The pieces are already compressed, and compressing again breaks byte positions |
| Every answer to a `Range` request | **`206 Partial Content`**, never `200` with the whole file | The map library refuses a `200` that is longer than the piece it asked for |
| Pull zone, edge rule for `OPTIONS` on `*.pmtiles` | **Set Status Code**: 204 | Bunny answers `405` without it, and a browser that asks for permission first would be refused |
| Pull zone, logs | Keep IP addresses anonymised (Bunny's default) | A request shows roughly which area someone looks at |

**CORS**, on every answer for `*.pmtiles`:

| Header | Value |
|---|---|
| `Access-Control-Allow-Origin` | The asking app's own address, one of `http://localhost:3000`, `https://dev.littlecutespy.app`, `https://staging.littlecutespy.app` and `https://littlecutespy.app`. Never `*` (ADR 0016) |
| `Vary` | `Origin`, so a browser does not reuse one environment's answer in another |
| `Access-Control-Allow-Methods` | `GET, HEAD, OPTIONS` |
| `Access-Control-Allow-Headers` | `Range` |
| `Access-Control-Expose-Headers` | `Content-Range, Accept-Ranges, Content-Length, ETag` |

The header holds one address, so use one edge rule (**Set Response Header**) per app address, matched
on the request's `Origin`. Bunny's own CORS switch is off: it works by file extension, and its
documentation does not say that it can be limited to our addresses. Bunny sends no `ETag` while large
object delivery is on. The map library works without one, which is one more reason never to overwrite
a file. This is a browser rule, not a lock: the file is public
street data and anyone with its address can download it.

**The app's own policy (`connect-src`).** A page may only fetch from the app itself and from the host of
`NEXT_PUBLIC_MAP_TILES_URL`; `proxy.ts` adds that host when the server runs. Setting the variable to the
public address therefore adds `https://maps.littlecutespy.app` to `connect-src`, in that environment
only. It is not written into the code, so an environment without a map allows no extra host.

**If Supabase Storage is used instead:** a public bucket, with the project's file size limit raised
above 1.3 GB. It answers range requests. Supabase has said that a bucket's CORS cannot be changed and
allows every address, so ADR 0016's "only our own web addresses" would need a decision first.

**Making and uploading a file.** `node scripts/build_map_tiles.mjs` cuts the area of ADR 0016 from the
newest free build, checks it, and writes its size and SHA-256 beside it. The upload is a manual step
that needs the product owner's approval each time:

1. Apply the settings above. Upload a small file as `range-test.pmtiles`, never as `branches.pmtiles`:
   the test copy would stay cached under the real name. `apps/web/e2e/fixtures/riyadh.pmtiles` will do.
2. Check it with each of the four app addresses as `Origin`:

   ```bash
   curl -s -o /dev/null -D - -H "Origin: https://littlecutespy.app" -H "Range: bytes=0-99" \
     https://maps.littlecutespy.app/range-test.pmtiles
   ```

   - it answers `206` with `Content-Length: 100`, `Content-Range` and the CORS headers above;
   - asked again, it comes from the cache (`CDN-Cache: HIT`);
   - `-X OPTIONS` with `Access-Control-Request-Method: GET` and `Access-Control-Request-Headers: range`
     is allowed;
   - another website's `Origin` gets no `Access-Control-Allow-Origin`, or one of our addresses that the
     CDN kept from an earlier answer. A browser refuses both.
3. The product owner confirms the zone name, the public address and these results.
4. Upload the real file under a new dated name, `branches-<build>.pmtiles`. First look at the zone's file
   list: that name must not be there, because an upload replaces a file without asking. The zone's page
   also shows the address to upload to. Then, in the folder the script wrote to, with its build date:

   ```bash
   (
     set -euo pipefail
     BUILD=20270324   # the date in the new file's name
     : "${BUNNY_STORAGE_PASSWORD:?is not set}"
     SHA256=$(node -p 'JSON.parse(fs.readFileSync(process.argv[1], "utf8")).sha256.toUpperCase()' "gulf-$BUILD.json")
     printf 'AccessKey: %s\n' "$BUNNY_STORAGE_PASSWORD" | curl --fail-with-body -H @- \
       -H "Checksum: $SHA256" -H "Content-Type: application/octet-stream" \
       -T "gulf-$BUILD.pmtiles" "https://storage.bunnycdn.com/lccs-maps/branches-$BUILD.pmtiles"
   )
   ```

   The checksum comes from the script's `.json` file, in the capitals Bunny asks for, and Bunny refuses an
   upload that does not match it. Without the checksum or the password, nothing is sent. The password goes
   to `curl` through its input, so that it is not in the list of running programs.
5. Download it from the public address and compare its SHA-256 with the written one. Repeat step 2 on
   it, and ask once for a range near its end: that must answer `206` within a second or two.
6. Only then set `NEXT_PUBLIC_MAP_TILES_URL` to the new address and restart `web`. To go back, set the old
   value and restart `web` again.

## 5. Deployment topology

Three Bunny Magic Containers apps per environment, all in **Frankfurt** (the nearest regions to
the Gulf are Istanbul and Tel Aviv; Frankfurt keeps compute beside the database and keeps the EU
residency story simple):

| App | Public | Health | Scaling |
|---|---|---|---|
| `web` | yes, behind Bunny CDN (the Dubai PoP serves Gulf users) | `/healthz` | 2+ instances in prod |
| `api` | yes | `/healthz`, `/readyz` | 2+ instances in prod |
| `worker` | no public endpoint | internal heartbeat on the `jobs` table | 1 in dev/staging, 2 in prod |

## 6. Monitoring and alerting

- Structured JSON logs shipped from all three apps; errors to an error tracker with release tags.
- Uptime checks on `/healthz` for web and api in each environment.
- Alerts: API 5xx rate, p95 latency, queue depth, dead-lettered jobs, failed deploys, Supabase
  advisor errors, AI spend above the daily threshold, certificate expiry.
- A daily digest of failed jobs and pending reviews per tenant goes to the Platform Super Admin.

## 7. Backups, restore and rollback

| Item | Policy |
|---|---|
| Database backups | Supabase Pro daily backups on production; point-in-time recovery evaluated before R1 |
| Restore testing | a full restore into a scratch project **before the pilot**, then quarterly; the runbook records the measured restore time |
| Storage | bucket contents included in the backup plan; a sample restore verified in the same test |
| Code rollback | redeploy the previous image tag; no rebuild needed |
| Schema rollback | **forward-fix only.** Migrations are written so a bad one is corrected by a new migration, never by a down-migration against customer data |
| Incident | runbook: deploy, rollback, rotate secrets, restore backup, suspend a tenant, onboard a tenant |

A release is not "done" at a gate until rollback has been exercised at least once on staging.

## 8. Pilot release control

The pilot runs on production, so it is gated rather than open:

1. Invite-only: the Platform Super Admin creates the pilot tenant and invites its Owner. Public
   sign-up stays disabled.
2. Feature flags per tenant for anything still settling, so a feature can be withdrawn without a
   deploy.
3. A staging rehearsal of the same release candidate, including the onboarding path, before any
   customer touches it.
4. Daily review of failed jobs, pending reviews and AI spend during the first two weeks.
5. An explicit rollback decision point 48 hours after the pilot opens.

## 9. Data residency

**Region selected: EU / Frankfurt (D30, confirmed 2 Dec).** Database and storage in Supabase
`eu-central-1`, compute in Bunny Magic Containers Frankfurt. This is the product owner's recorded
region selection and the architecture is built on it.

**The selection is not the residency approval.** It does not confirm Saudi PDPL compliance and does
not approve international personal-data transfers. If PDPL in-Kingdom residency applies to a pilot
customer, the hosting model must change **before their data is loaded**. Supabase has no Saudi
region, so the realistic options are EU hosting with the appropriate transfer basis, or a
self-managed Postgres in-Kingdom — a material change to the plan. The legal confirmation is
conflict **C9** / action **A4**, and it gates **customer data**, not Phase 0 or Gate 0.
