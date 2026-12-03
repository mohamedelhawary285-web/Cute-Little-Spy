# Feature Specification: Foundation — Tenancy, Roles, Regions and Assignment Scope

**Feature Branch**: `001-foundation-tenancy-roles`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "read phase 0 from docs/implementation-plan.md and docs/project-plan.md, according to the best practices of github's speckit, create the first spec from phase 0"

**Phase**: P0 (Thu 3 Dec → Sun 13 Dec 2026, Gate 0 Thu 17 Dec) and P1 (Sun 20 → Thu 31 Dec 2026)
**Requirements source**: FB-001 · **Spec order**: first of fifteen (`implementation-plan.md` §7)
**Governing decisions**: D6, D10, D18, D19, D24, D25, D29, D30, D36, D38, D40, D41 ·
ADR 0002, 0007, 0010 · Constitution 1.4.0 Principles I and VI

---

## Clarifications

### Session 2026-12-02

- Q: When someone repeatedly tries to reach another tenant's data, should the product just refuse them, or also raise an alarm? → A: Option C — **record every refused cross-tenant and out-of-scope attempt to an operator-side security log**, kept separate from the tenant audit trail so an attacker's probe does not land in the victim tenant's own log. Thresholds, alert routing and retention are deferred to the hardening spec `014`; what this spec fixes is that the signal exists at the moment of refusal, because retrofitting it later would mean touching every authorisation path.
- Q: How many failed sign-in attempts should the product tolerate before it starts refusing, and for how long? → A: Option B — **10 failed attempts per email address per hour**, with a short escalating delay after the fifth, clearing automatically with no administrator involvement; plus a **separate cap per request origin** so one source cannot cycle through many addresses. Chosen because it stops automated guessing while a mistyped password never needs a human to unlock it.
- Q: When a person exercises a right to have their personal data erased, what happens to the audit records that name them? → A: Option B — **pseudonymise, never delete**. Achieved without weakening FR-040: an audit entry references the actor indirectly and never copies their name or email, so erasing the identifying fields on the person record leaves every audit entry intact but no longer tied to an identifiable human. **No audit record is ever modified**, so append-only remains absolute rather than gaining an exception.
- Q: When a Field Supervisor is given a different role, should their live region assignments be withdrawn, or kept dormant in case they return to that role? → A: Option A — **withdraw them**, recorded in the audit trail. Returning someone to Field Supervisor does not restore anything: an administrator must grant the regions again deliberately. Chosen because it is the only option in which region access can never result from an action nobody took, consistent with FR-035.
- Q: What should the customer organisation be called throughout the specs, given that "company" already means something different elsewhere in this product? → A: Option A — **"tenant"** is canonical for the customer organisation, glossed as "one customer company" on first use. **"Company" is reserved exclusively for market-research subjects** (our own company and competitors), which is what the `companies` entity holds from spec `004` onward. The only surviving uses of the word "Company" in this spec are the two role names, **Company Owner** and **Company Admin**, which are proper nouns.

**Canonical terms, settled by the first question above.**

| Term | Means | Never means |
|---|---|---|
| **Tenant** | One customer organisation — one customer company. The unit of data isolation and of billing | A competitor, or the customer's own company *profile* |
| **Company** | A market-research subject: the customer's own company profile, or a competitor. Specified in `004` onward | The customer organisation itself |
| **Company Owner**, **Company Admin** | Two of the five membership roles. Proper nouns, retained as-is | — |
| **Person** | One human with one account, who may be a member of several tenants | A membership |
| **Membership** | The fact that a person belongs to a tenant, with one role there | The person, or the role in the abstract |

This distinction matters because a tenant *has* exactly one "our company" profile and many
competitor companies, so the two words sit side by side in later specs and must not be
interchangeable.

### Session 2026-12-03

- Q: The hosting platform sells breached-password checking only on a paid tier, and production is currently allocated to a free one — so the rule that breached passwords are refused cannot hold where real credentials live. How should it be met? → A: **Production moves to the paid tier and uses the platform's own protection.** The product does **not** build its own breach checker. The 10-character minimum applies in every environment and is tested at Gate 0 on development; breached-password protection is enabled and verified **in production**, and is never treated as verified in an environment whose plan does not provide it. FR-017 is not recorded as satisfied until the upgrade, the enablement and the verification on all three password-setting paths are all done. **The upgrade is a release-gate dependency for the customer pilot, not a documentation note** — recorded as action **A23** and conflict **C12**, and carried as an exit criterion at Gate 3 / R1 and as a precondition of the customer pilot in `roadmap.md` §3 and §5.
- Q: FR-021b caps sign-in attempts per request origin but never says how many, or what an origin is. What should the cap be? → A: **Two caps per internet address, both independent of the per-address limit: 100 failed attempts per hour, and 20 distinct email addresses tried per hour.** An "origin" is the internet address a request arrives from. Counting *distinct addresses* is what actually detects one password being tried across many accounts, and it catches that sweep long before a raw attempt count would — while a shared office connection, where each person types their own address, never approaches 20 distinct addresses in an hour. Chosen over a single tighter counter precisely so a field team behind one connection cannot be locked out mid-shift.
- Q: The data store refuses silently — a protected query returns nothing and reports nothing — so which refusals can the security log actually contain? → A: **Every refusal the application decides**: not a member of the stated tenant, role does not permit the action, Field Supervisor outside assigned scope, or an identifier belonging to another tenant. Those four are where a refusal is made, so recording all four is a real and verifiable 100%, and SC-014 is worded to that scope rather than to a figure nobody could check. Making every empty result ask "does this exist in another tenant?" was rejected: it would add a privileged lookup to all normal use and create a fresh way to leak existence.
- Q: Nothing is literally constant-time, so what counts as proof that a refusal is indistinguishable by timing? → A: **One shared code path, proven two ways** — the two responses are byte-identical, and their median response times differ by less than **10%** across **200** paired samples. A fixed minimum response time was rejected because it slows every innocent refusal for every user and is still not constant-time; a 5% bound was rejected because ordinary noise on shared build machines exceeds it, and a flaky security test gets muted.
- Q: When someone's personal details are erased, is their sign-in account kept or deleted? → A: **Kept, disabled, with the email address replaced by a unique non-routable placeholder.** The account reference is the only thing distinguishing one erased person from another in the audit trail, so deleting it would collapse every erased actor into one — exactly what FR-045 forbids. The product therefore refuses any deletion that would break that, and erasure remains pseudonymisation rather than deletion.

## Why this is the first spec

Every other spec in the programme stores or reads data that belongs to exactly one tenant.
Until the rule "data belongs to one tenant and is never visible to another" is built and
proven, nothing else can be built safely on top of it — a defect here is the one class of defect
that cannot be recovered after customers have loaded real data. This specification covers that
foundation, the six roles that act on it, and the way a person's access is narrowed to the regions
they are responsible for.

**Deliberately not in this specification.** The enabling work of Phase 0 — the repository scaffold,
the automated build and test pipeline, the design tokens, the generated schema documentation and the
repository hygiene tasks — delivers no user-visible behaviour and is tracked task-by-task in
`phase-0-execution-checklist.md` instead. The programme's spec list (`implementation-plan.md` §7)
deliberately contains no spec for them. Also excluded: the invitation workflow and the member and
assignment administration screens (spec `002`), and the bilingual application shell and sign-in
screens (spec `003`). This specification defines the rules those three specs must obey.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A tenant's data is invisible to every other tenant (Priority: P1)

A person who works at one tenant can reach that tenant's information and nothing else.
If they belong to two tenants, they act in one at a time, and the information they can
reach changes completely when they switch. No sequence of actions, no guessed identifier and no
direct request to the data store reveals that another tenant's records exist, let alone their
contents.

**Why this priority**: This is the product's central promise and the one defect class that is
unrecoverable once real customer data exists. Every later feature inherits it. Nothing else in this
specification matters if this fails.

**Independent Test**: Create two tenants with overlapping-looking data and a person in each.
Attempt every read and write available in the product as each person against the other tenant's
records, by identifier and by listing. Every attempt is refused or returns nothing, and no response
distinguishes "this record belongs to someone else" from "this record does not exist".

**Acceptance Scenarios**:

1. **Given** a person who is a member of tenant A only, **When** they request a record belonging to
   tenant B by its exact identifier, **Then** the response is indistinguishable from the response
   for an identifier that was never issued — no error text, status or timing reveals that the record
   exists.
2. **Given** a person who is a member of both tenant A and tenant B, **When** they are acting in
   tenant A, **Then** every list they can see contains only tenant A records, and **When** they
   switch to acting in tenant B, **Then** the same lists contain only tenant B records.
3. **Given** any record in the product, **When** an attempt is made to change which tenant it
   belongs to, **Then** the change is refused, whoever makes it and by whatever route.
4. **Given** a person with no membership of any tenant, **When** they attempt any read or write of
   tenant-owned data, **Then** every attempt is refused.
5. **Given** an unauthenticated request that reaches the data store directly, **When** it attempts
   any read, **Then** it has no privilege to read anything and no public data endpoint exists to
   serve it.
6. **Given** a person who repeatedly attempts to reach another tenant's records, **When** each
   attempt is refused, **Then** each refusal is recorded on the operator side with who, what, which
   tenant and when — and **Then** none of it appears in the targeted tenant's own audit trail.
7. **Given** that a refusal is being recorded, **When** the caller inspects the response, **Then**
   it is still indistinguishable from the response for a record that does not exist.

---

### User Story 2 - Access reflects today's permissions, not yesterday's (Priority: P1)

Every action a person takes states which tenant they are acting in, and the product confirms their
membership and role from the stored record of it at that moment. When an administrator removes a
member, changes someone's role, or the operator suspends a tenant, the effect is immediate: the
very next action the affected person takes is governed by the new state, not by a cached or
previously issued credential.

**Why this priority**: Revocation that does not take effect is indistinguishable from no revocation
at all. An administrator who removes a member expects that person to lose access, and a role
downgrade that leaves the old permissions in place for up to an hour is a security defect, not a
delay.

**Independent Test**: While a person is actively using the product, change their role, then remove
their membership, then suspend the tenant. Each change takes effect on their next action without
them signing out and in again, and each produces a distinct, accurate outcome.

**Acceptance Scenarios**:

1. **Given** a person acting in a tenant, **When** an administrator changes their role from one
   that may edit to one that may only read, **Then** their next attempt to edit is refused, with no
   sign-out required.
2. **Given** a person acting in a tenant, **When** their membership is removed, **Then** their next
   action is refused as "not a member of this tenant".
3. **Given** a member of a tenant the operator has suspended, **When** they attempt to use the
   product, **Then** they are told clearly that the tenant is suspended — a different and
   distinguishable outcome from "not a member" — and they can still see that the tenant exists and
   is suspended, so the message can be shown at all.
4. **Given** any action, **When** it does not state which tenant the person is acting in, **Then**
   it is refused; the product never infers the tenant from the person's only membership, from their
   most recent choice, or from any other convenience.
5. **Given** an action stating a tenant identifier that does not exist, **When** it is processed,
   **Then** the outcome is the same as for a tenant that exists but that the person is not a member
   of — neither response reveals which case occurred.
6. **Given** a person whose credential has expired, **When** they take any action, **Then** it is
   refused as unauthenticated, separately from any question of membership.

---

### User Story 3 - Accounts exist only by invitation (Priority: P1)

Nobody can create an account for themselves. The platform operator creates each tenant
and invites its first Owner; Owners and Administrators then invite colleagues. A person proves who
they are with their own email address, using either a password or a single-use sign-in link, under a
password and session policy that is applied to everyone and cannot be weakened per person.

**Why this priority**: A product holding one customer's competitive intelligence cannot have a
self-service door. This is also the gate that makes User Story 1 meaningful: isolation between
tenants is only as strong as the control over who gets an account at all.

**Independent Test**: Attempt to create an account by every self-service route the product exposes;
every attempt fails. Then complete the operator-driven path end to end and confirm it is the only
one that works.

**Acceptance Scenarios**:

1. **Given** the product as deployed, **When** anyone attempts to register an account without an
   invitation, **Then** no account is created by any available route.
2. **Given** a person with no account, **When** they attempt to use the product anonymously,
   **Then** no anonymous identity is issued and they can reach nothing.
3. **Given** a new password, **When** it is shorter than the published minimum length or appears in
   known breach data, **Then** it is refused with a clear reason.
4. **Given** a person who requests a single-use sign-in link, **When** the link is older than its
   published lifetime, **Then** it no longer signs anyone in.
5. **Given** a successful sign-in, **When** the session is later used, **Then** the strength of
   authentication used to establish it is recorded, so a future policy can require more.
6. **Given** a sign-in attempt that redirects after success, **When** the destination is not on the
   published list of permitted destinations, **Then** the redirect is refused.
7. **Given** ten failed sign-in attempts for one email address within an hour, **When** an eleventh
   is made, **Then** it is refused — and **When** the hour has elapsed, **Then** sign-in works again
   with no administrator involvement.
8. **Given** a single origin attempting sign-in across many different email addresses, **When** each
   address stays under its own limit, **Then** the origin is still capped and refused.
9. **Given** a refusal caused by rate limiting, **When** the response is inspected, **Then** it does
   not reveal whether the email address belongs to an existing account.

---

### User Story 4 - Six roles, each with enumerated permissions (Priority: P2)

Each person holds exactly one role in each tenant they belong to, and may hold a different role in
each. The roles are Company Owner, Company Admin, Analyst, Field Supervisor and Viewer; the Platform
Super Admin is separate and is never a member of a tenant. What each role may do is
enumerated, not inferred from a ranking, so no role silently acquires a permission because it sits
"above" another.

**Why this priority**: The role set is what every later feature's permission checks refer to.
Building it after the features would mean retrofitting authorization, which is how permissions get
missed. It is P2 rather than P1 because isolation and revocation must be right first — a correct
role model on top of leaky isolation is worthless.

**Independent Test**: For each of the five membership roles, attempt every action in the permission
matrix and confirm each is permitted or refused exactly as documented, with no cell behaving
differently from its specification.

**Acceptance Scenarios**:

1. **Given** each of the five membership roles, **When** every action in the permission matrix is
   attempted, **Then** the outcome matches the matrix in every cell.
2. **Given** a person who is an Owner in one tenant and a Viewer in another, **When** they act in
   each, **Then** they hold exactly the permissions of that tenant's role and no others.
3. **Given** the Platform Super Admin, **When** they attempt to read a tenant's business
   data, **Then** it is refused; their powers are the tenant lifecycle, accounts, usage and
   platform configuration, not customer data.
4. **Given** any authorization decision, **When** it is made, **Then** it names the roles it permits
   explicitly, and no decision is reached by comparing one role as greater or lesser than another.
5. **Given** the Platform Super Admin, **When** an attempt is made to record them as a member of a
   tenant, **Then** it is refused — that status cannot be represented as a membership.

---

### User Story 5 - A Field Supervisor sees only their assigned area (Priority: P2)

A Field Supervisor is responsible for particular regions, and sees and records information only for
those regions. Regions form a hierarchy — a country contains areas, an area contains districts — and
being assigned to a region covers everything beneath it. An administrator grants and withdraws these
assignments, and a withdrawal takes effect immediately. Assignment to an individual store is part of
the contract from the start but is refused with a clear, documented reason until the store
information it depends on exists.

**Why this priority**: Field staff are the largest and least privileged group of users, and scope is
the only thing standing between a supervisor and the whole tenant's field data. The capability must
exist before field work is built on it in a later phase.

**Independent Test**: Build a region hierarchy several levels deep, assign a supervisor to a middle
region, and confirm they can reach everything beneath it and nothing outside it. Withdraw the
assignment and confirm access ends on the next action.

**Acceptance Scenarios**:

1. **Given** a region hierarchy and a Field Supervisor assigned to a region partway down it,
   **When** they list what they can reach, **Then** it includes that region and every region beneath
   it, and excludes every region outside that branch.
2. **Given** a Field Supervisor with no assignments at all, **When** they attempt to reach any
   scoped information, **Then** they reach nothing — absence of an assignment grants nothing.
3. **Given** a Field Supervisor with a live assignment, **When** an administrator withdraws it,
   **Then** their next action is refused, and the withdrawn assignment remains on record for audit
   rather than being erased.
4. **Given** an attempt to assign scope at the level of an individual store, **When** it is
   submitted, **Then** it is refused with a specific, documented reason stating that store-level
   scope arrives with the store information in a later phase — not a generic failure.
5. **Given** an attempt to make a region its own ancestor, directly or through a chain of parents,
   **When** it is submitted, **Then** it is refused.
6. **Given** an attempt to create a region hierarchy deeper than the published maximum of eight
   levels, **When** it is submitted, **Then** it is refused.
7. **Given** an attempt to set a region's parent to a region belonging to another tenant, **When**
   it is submitted, **Then** it is refused.
8. **Given** a Field Supervisor holding live region assignments, **When** an administrator changes
   their role to anything else, **Then** every one of those assignments is withdrawn and the
   withdrawal is recorded in the audit trail.
9. **Given** a person whose Field Supervisor assignments were withdrawn by an earlier role change,
   **When** they are made a Field Supervisor again, **Then** they hold no region scope until an
   administrator grants it afresh.

---

### User Story 6 - A tenant never loses its last Owner (Priority: P3)

Every tenant has at least one Owner at all times. An Owner can hand ownership to another member.
The product refuses any action — removal, role change, or two administrators acting at the same
moment — that would leave a tenant with no Owner.

**Why this priority**: A tenant with no Owner cannot administer itself and needs operator
intervention to recover. It is P3 because it is a narrow, recoverable-by-support condition rather
than a data-exposure risk, but it must be enforced before real administration begins.

**Independent Test**: In a tenant with one Owner, attempt to remove them and to downgrade them;
both are refused. Add a second Owner, then repeat; both now succeed. Then have two administrators
attempt to remove the two remaining Owners simultaneously and confirm exactly one succeeds.

**Acceptance Scenarios**:

1. **Given** a tenant with exactly one Owner, **When** an attempt is made to remove that member,
   **Then** it is refused with a reason naming the last-Owner rule.
2. **Given** a tenant with exactly one Owner, **When** an attempt is made to change that member's
   role to anything else, **Then** it is refused.
3. **Given** a tenant with two Owners, **When** one is removed, **Then** it succeeds and one Owner
   remains.
4. **Given** a tenant with two Owners and two simultaneous requests to remove each of them,
   **When** both are processed, **Then** exactly one succeeds and the tenant still has an Owner.
5. **Given** an Owner, **When** they transfer ownership to another member, **Then** that member
   becomes an Owner and the tenant has an Owner throughout — at no instant does it have none.
6. **Given** a Company Admin, **When** they attempt to remove or re-role an Owner, **Then** it is
   refused; Admins administer everyone except Owners.

---

### Edge Cases

- **A person belonging only to a suspended tenant signs in.** They authenticate successfully —
  identity is not tenant-specific — and are then told the tenant is suspended. They see no
  business data. This resolves a conflict with FB-001, which said such users "cannot sign in"; see
  Assumptions.
- **Two people are invited at the same email address to the same tenant.** One live invitation per
  email address per tenant; the second is refused.
- **A region is deleted while a supervisor is assigned to it.** The assignment cannot be left
  pointing at a region that no longer exists; either the deletion is refused or the assignment is
  withdrawn with it, and whichever is chosen is recorded in the audit trail.
- **A person's role is changed while they are mid-task.** The change applies to their next action.
  Work already saved under the old role stands; the audit trail records who held which role when.
- **An administrator grants an assignment to a member whose role is not Field Supervisor.**
  Refused — the permission matrix narrows scope only in that role's column.
- **A Field Supervisor is temporarily covering another role and then returns.** Their assignments
  were withdrawn on the way out (FR-036a) and must be granted again on the way back. This is
  deliberate: it costs an administrator one action and removes any possibility of scope reviving
  without someone authorising it.
- **The last Platform Super Admin is removed.** No tenant can then be created. The
  platform must retain at least one, or recovery requires direct operator access to the data store.
- **A tenant identifier is reused or guessed.** Identifiers are opaque and unguessable, and a
  wrong guess is indistinguishable from a tenant the person cannot reach.
- **Audit entries for actions with no tenant.** Operator actions such as suspending a tenant
  belong to no tenant, and are recorded separately from tenant-scoped audit entries so
  that no tenant-scoped record ever lacks its tenant.
- **An audit entry is edited or deleted.** Refused for every role, including Owner and the operator,
  and including whoever owns the data store.
- **A stale bookmark produces a refused cross-tenant request.** It is recorded like any other
  refusal. Distinguishing an innocent stale link from a deliberate probe is a matter of volume and
  pattern, which is why thresholds belong to `014` and not here.
- **A Field Supervisor mistypes their password repeatedly in the field.** They are delayed, then
  refused, and recover on their own within the hour. No administrator and no support request is
  required — a lockout that needs a human is a lockout that strands field staff mid-shift.
- **An attacker tries one password against a thousand email addresses.** Each address stays under
  its own limit, so the per-origin caps are what refuse them — and the **distinct-address** cap
  fires first, at the twenty-first address, long before the hundred-attempt cap (FR-021b, FR-021d).
- **A whole field team shares one office connection.** Six people each mistyping twice is twelve
  attempts across six addresses — far inside both per-origin caps, so an ordinary bad morning never
  locks out an office. This is why the origin limits are set where they are rather than tighter.
- **A person asks to be erased.** Their identifying details are cleared from their person record and
  their account is retained but disabled, with an address that can receive no mail (FR-045a).
  Every audit entry they appear in survives unchanged and still shows that a distinct individual
  took that action, but no longer shows who. No audit record is touched, so FR-040 is not weakened.
- **Someone attempts to delete an erased person's account outright.** Refused while audit records
  still refer to it. Deleting it would merge that person's actions with every other erased person's,
  which is the one thing FR-045 exists to prevent.
- **Two different people are both erased.** Their audit entries remain distinguishable from one
  another, so the trail never collapses two people's actions into one anonymous actor.

## Requirements *(mandatory)*

### Functional Requirements

**Isolation and the tenant boundary**

- **FR-001**: Every record of tenant-owned data MUST belong to exactly one tenant, and that
  belonging MUST NOT be changeable after the record is created, by any role or route.
- **FR-002**: The product MUST refuse every attempt by a person to read or change data
  belonging to a tenant they are not currently acting in, and MUST enforce this independently at
  the data store as well as in the application, so that neither alone is the only safeguard.
- **FR-003**: Responses for information the requester may not reach MUST be indistinguishable from
  responses for information that does not exist.
- **FR-003a**: Indistinguishability MUST be achieved by a single shared refusal path rather than by
  matching two paths after the fact, and MUST be demonstrated two ways: the two responses are
  byte-identical, and their median response times differ by less than **10%** across **200** paired
  samples.
- **FR-004**: An unauthenticated party MUST hold no privilege to read or change anything, and the
  product MUST expose no public endpoint that serves tenant-owned data directly from the data
  store.
- **FR-005**: Every collection of tenant-owned data MUST have isolation enforced at the data
  store, verified by a check that inspects every collection that actually exists rather than a
  maintained list of known ones, so that a collection added later without protection is detected
  the day it is added.
- **FR-006**: A reference from one record to another MUST be constrained so that it can never point
  at a record belonging to a different tenant.

**Acting tenant, membership and revocation**

- **FR-007**: Every action MUST state which tenant the person is acting in, and MUST be refused if
  it does not. The product MUST NOT infer it from a sole membership, a remembered preference, or any
  other default.
- **FR-008**: The product MUST determine the person's membership and role from the stored record at
  the time of each action, and MUST NOT rely on membership or role carried inside a sign-in
  credential.
- **FR-009**: A change to a membership, a role, an assignment, or a tenant's status MUST take
  effect on the affected person's next action, without requiring them to sign out.
- **FR-010**: The product MUST distinguish, with different outcomes, between: not authenticated; not
  a member of the stated tenant; the stated tenant is suspended; and the stated tenant or record
  does not exist — while ensuring the last two cases cannot be told apart by an unauthorised person.
- **FR-011**: A member of a suspended tenant MUST be able to learn that the tenant is suspended,
  and MUST be unable to reach any of its business data.
- **FR-012**: Where the product caches a membership or role for performance, the cache MUST expire
  within 30 seconds, MUST be discarded immediately when the underlying record changes, and MUST NOT
  be used for any decision about approval rights or operator powers.
- **FR-013**: A person MUST be able to belong to several tenants with a different role in each,
  and MUST act in exactly one at a time.

**Accounts and authentication**

- **FR-014**: The product MUST provide no route by which a person can create their own account;
  accounts MUST originate only from an invitation.
- **FR-015**: The product MUST NOT issue anonymous identities.
- **FR-016**: A person MUST be able to prove their identity using their own email address with
  either a password or a single-use sign-in link.
- **FR-017**: Passwords MUST be at least 10 characters in **every** environment, and MUST be
  refused if they appear in known breach data in every environment whose hosting plan provides
  breach checking. The product MUST NOT implement its own breach checker, and MUST NOT treat breach
  checking as satisfied in an environment that does not provide it.
- **FR-017a**: Breach checking MUST be enabled in production before the product stores any real
  customer credential, and MUST be verified there on each of the three paths by which a password is
  set: first sign-in from an invitation, password reset, and password change. FR-017 MUST NOT be
  recorded as satisfied until all three verifications pass in production.
- **FR-018**: A single-use sign-in link MUST stop working one hour after it is issued.
- **FR-019**: The product MUST record the strength of authentication used for each session, even
  while no feature requires a stronger one.
- **FR-020**: The product MUST refuse to redirect after sign-in to any destination outside a
  published, fixed list.
- **FR-021**: The product MUST refuse further sign-in attempts for an email address after **10
  failures within one hour**, and MUST apply a short, increasing delay to attempts after the fifth
  failure.
- **FR-021a**: A refusal under FR-021 MUST clear by itself once the hour has elapsed, and MUST NOT
  require an administrator, a support request or a password reset to lift.
- **FR-021b**: The product MUST additionally cap sign-in attempts per request origin — the internet
  address a request arrives from — independently of the per-address limit, so that one source cannot
  cycle through many email addresses while staying under each address's own limit. Two caps apply
  per origin per hour: **100 failed attempts**, and **20 distinct email addresses attempted**.
  Reaching either refuses further attempts from that origin until the hour elapses.
- **FR-021d**: The distinct-address cap MUST be counted and enforced separately from the attempt
  cap, because a sweep of one password across many addresses is visible in the number of addresses
  tried long before it is visible in the number of attempts made.
- **FR-021c**: A refusal under FR-021 or FR-021b MUST NOT reveal whether the email address belongs
  to an existing account.
- **FR-022**: Each person MUST have exactly one profile record created automatically when their
  account is created — never zero, never two.

**Roles**

- **FR-023**: A tenant membership MUST carry exactly one of five roles: Company Owner, Company
  Admin, Analyst, Field Supervisor, Viewer.
- **FR-024**: Platform Super Admin status MUST be held separately from tenant membership and MUST
  NOT be representable as one.
- **FR-025**: Every authorization decision MUST name the permitted roles explicitly, and MUST NOT be
  reached by treating roles as ranked or ordered.
- **FR-026**: The product MUST enforce the documented permission matrix for all five membership roles
  across every area it covers.
- **FR-027**: The Platform Super Admin MUST NOT be able to read a tenant's business
  information by virtue of that status alone.
- **FR-028**: A tenant MUST always retain at least one Owner; the product MUST refuse any removal
  or role change that would leave none, including when two such requests are made simultaneously.
- **FR-029**: An Owner MUST be able to transfer ownership to another member, with the tenant having
  an Owner at every instant during the transfer.
- **FR-030**: A Company Admin MUST be able to administer every role except Owner.

**Regions and assignment scope**

- **FR-031**: An administrator MUST be able to organise a tenant's territory as a hierarchy of
  regions, each named in both English and Arabic.
- **FR-032**: A region's parent MUST belong to the same tenant, and the product MUST refuse any
  hierarchy that forms a cycle or exceeds eight levels of depth.
- **FR-033**: An administrator MUST be able to assign a Field Supervisor to one or more regions, and
  to withdraw an assignment.
- **FR-034**: An assignment to a region MUST grant scope over that region and every region beneath
  it.
- **FR-035**: A Field Supervisor with no live assignment MUST reach no scoped information; the
  absence of an assignment MUST NOT be treated as unrestricted access.
- **FR-036**: A withdrawn assignment MUST stop granting access on the next action and MUST be
  retained on record rather than erased.
- **FR-036a**: Changing a member's role away from Field Supervisor MUST withdraw every live
  assignment they hold, and MUST record each withdrawal in the audit trail. Returning a person to
  Field Supervisor MUST NOT restore any previously withdrawn assignment; scope MUST be granted
  afresh by an administrator.
- **FR-037**: Assignment scope MUST be enforced both in the application and at the data store, not
  in the interface alone.
- **FR-038**: An attempt to assign scope at the level of an individual store MUST be refused with a
  specific reason stating that store-level scope arrives in a later phase, and the shape of the
  request that will later succeed MUST be accepted into the contract now and MUST NOT change when
  the behaviour is enabled.

**Audit**

- **FR-039**: Every change to a membership, role, region, assignment, tenant setting or tenant
  status MUST be recorded with who did it, what changed and when.
- **FR-040**: Audit records MUST be append-only: no role, including Owner and the platform operator,
  and including the owner of the data store itself, may change or delete one.
- **FR-041**: Actions that belong to no tenant MUST be recorded separately from
  tenant-scoped actions, so that every tenant-scoped audit record names its tenant.
- **FR-042**: An administrator MUST be able to read and export their own tenant's audit trail.
- **FR-043**: An audit record MUST identify the actor by an indirect reference to their person
  record, and MUST NOT copy their name, email address or any other identifying detail into the
  record itself.
- **FR-044**: When a person's identifying details are erased, every audit record naming them MUST
  remain readable, complete and unmodified, and MUST no longer identify a living individual. The
  erasure MUST operate on the person record, never on an audit record, so that FR-040 holds without
  exception.
- **FR-045**: An erased person record MUST remain distinguishable from every other erased person
  record, so that the audit trail still shows that two different people took two different
  actions.
- **FR-045a**: The erased person's account MUST be retained and disabled, with their email address
  replaced by a unique value that can receive no mail — never deleted. The reference to that account
  is the only thing distinguishing one erased person from another in the audit trail, so the product
  MUST refuse any deletion that would remove it while audit records still refer to it.

**Security signal**

- **FR-046**: The product MUST record, to a security log held on the operator side and separate from
  any tenant's audit trail, **every refusal it decides**: that the person is not a member of the
  stated tenant, that their role does not permit the action, that a Field Supervisor is outside
  their assigned scope, or that a requested identifier belongs to another tenant.
- **FR-046a**: Refusals produced by the data store filtering rows out of a result MUST NOT be
  counted against FR-046. Such filtering returns an empty result and reports nothing, so there is no
  refusal event to record; the four decisions in FR-046 are where a refusal is actually made. The
  product MUST NOT add an existence check to empty results in order to manufacture one, because
  that would both burden every ordinary request and create a new way to learn that a record
  exists.
- **FR-047**: Each such record MUST carry who attempted it, what was attempted, which tenant was
  targeted and when.
- **FR-048**: These records MUST NOT appear in the targeted tenant's audit trail, so that a probe
  against one tenant is not disclosed to that tenant's administrators as though it were their own
  activity.
- **FR-049**: Recording a refusal MUST NOT change the refusal itself: the response the caller
  receives MUST remain indistinguishable from the response for data that does not exist (FR-003).

**Operator foundations**

- **FR-050**: A tenant MUST be created only by the platform operator; the product MUST
  provide no other route.
- **FR-051**: At least one platform operator account MUST exist before any tenant can be created,
  and establishing the first one MUST NOT require storing a credential or a personal identifier in
  the product's change history.
- **FR-052**: The identity the product uses to reach its own data store MUST hold the least
  privilege that works: it MUST NOT be able to bypass isolation, and MUST NOT inherit any privilege
  beyond that of an ordinary signed-in person.

### Key Entities

- **Tenant**: One customer organisation — one customer company. Carries its status — active or suspended — its
  settings, and its chosen currency and language. Created only by the platform operator. Owns every
  piece of business information in the product.
- **Person (Profile)**: One human with one account, identified by their email address. Holds a
  display name, language preference and theme preference. Exists independently of any tenant and
  may belong to several. Once erased, the record is retained with its identifying fields cleared
  and its account disabled, so the audit trail keeps naming a distinct individual without naming a
  person.
- **Membership**: The fact that a person belongs to a tenant, carrying the single role they hold
  there. The only authority on membership and role. One per person per tenant.
- **Platform Administrator**: The record that a person is a platform operator. Deliberately not a
  membership, and confers no access to customer business information.
- **Region**: A named area within one tenant, optionally inside a parent region of the same
  tenant, forming a hierarchy at most eight levels deep. Named in English and Arabic.
- **Assignment**: The fact that a Field Supervisor is responsible for a region, including everything
  beneath it, and whether they may submit within it. Retained after withdrawal for audit. Targets an
  individual store in a later phase.
- **Invitation**: A pending offer of membership at a given role, addressed to an email address,
  expiring after seven days. Defined here as the only origin of an account; its workflow is specified
  in `002`.
- **Security Event**: An operator-side record that an attempt to cross a tenant boundary or exceed
  an assigned scope was refused, naming who, what, which tenant and when. Deliberately not part of
  any tenant's audit trail.
- **Audit Entry**: An immutable record of who changed what, when. Tenant-scoped entries always name
  their tenant; operator actions with no tenant are recorded separately. The actor is held as an
  indirect reference to a Person, never as a copied name or email, so that erasing a Person
  pseudonymises the trail without altering it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Across a sweep of every role against every collection of tenant-owned data,
  **zero** attempts to reach another tenant's records succeed, and zero responses reveal whether a
  record exists — measured as **byte-identical** responses for a record in another tenant and for an
  identifier that was never issued, and median response times within **10%** of each other across
  **200** paired samples (FR-003a).
- **SC-002**: **100%** of collections holding tenant-owned data are covered by isolation checks,
  proven by inspecting everything that exists rather than a maintained list, so a newly added
  unprotected collection fails the check on the day it is added.
- **SC-003**: A removed membership, a changed role, a withdrawn assignment and a suspended tenant
  each take effect on the affected person's **next action** — measured as no more than one action
  later, never after a wait for a credential to refresh.
- **SC-004**: A member of a suspended tenant is told the tenant is suspended in **100%** of
  attempts, and reaches business data in **0%**.
- **SC-005**: **Zero** accounts can be created without an invitation, verified by attempting every
  self-service route the product exposes.
- **SC-006**: Every cell of the role-by-area permission matrix behaves as documented — **100%** of
  cells verified, with no cell untested.
- **SC-007**: A Field Supervisor assigned to a region reaches **100%** of the area beneath it and
  **0%** outside it, including when the hierarchy is eight levels deep.
- **SC-008**: A tenant is left with no Owner in **0%** of attempts, including under two
  simultaneous removal requests.
- **SC-009**: **Zero** audit records can be altered or deleted by any role, including the owner of
  the data store.
- **SC-010**: Signing in returns a usable session in **under 1 second** at the median, measured over
  50 attempts on a normal connection. The three-second budget for reaching a tenant's home view
  belongs with the screen that renders it and is carried by spec `003`, which builds that screen;
  this feature ships none, so the whole-journey figure cannot be measured here.
- **SC-011**: Automated security review of the configured environment reports **zero** errors.
- **SC-012**: The full set of isolation, role and scope checks runs from an empty data store to a
  complete one in a single automated pass, so "it works from scratch" cannot quietly stop being
  true.
- **SC-013**: A person refused by rate limiting regains access **within one hour without
  assistance** in 100% of cases, and **zero** rate-limit refusals disclose whether an account
  exists. A single origin attempting more than **20** distinct email addresses within an hour is
  refused in **100%** of cases, while **zero** origins are refused at or below twelve attempts
  across six addresses — the shared-office case.
- **SC-014**: **100%** of the refusals the application decides — not a member, role not permitted,
  out of assigned scope, or an identifier belonging to another tenant — are recorded on the operator
  side, and **0%** appear in the targeted tenant's audit trail. The figure is over refusals the
  product decides, which is the complete set of refusal events that exist to be recorded (FR-046a).
- **SC-015**: A password shorter than the published minimum is refused in **100%** of attempts in
  **every** environment. In the environment that holds real customer data, a password known to
  appear in breach data is refused in **100%** of attempts on all three paths by which a password is
  set — and **no real customer credential or data is accepted there until that refusal is verified**.

## Assumptions

- **FB-001's four-role model is superseded.** The brief lists Owner, Admin, Analyst and Viewer; this
  specification implements the six-role model of ADR 0002 and
  `architecture/roles-and-permissions.md`, which the brief itself records as superseding it.
- **FB-001's "suspended users cannot sign in" is resolved as sign-in succeeding, access being
  refused.** Identity is not tenant-specific, so a person belonging to several tenants must be
  able to sign in and use the others. A person belonging only to a suspended tenant therefore signs
  in and is shown the suspension message rather than an application. This follows
  `architecture/multi-tenancy.md` §2, which is authoritative where it and the brief disagree
  (`phase-0-document-register.md` precedence rules).
- **"Viewers see approved data only" is not yet observable.** The review lifecycle that creates the
  approved/draft distinction is specified in `005` and built in P2. In P0 and P1 the rule has nothing
  to apply to; it is stated in the role matrix and becomes testable in P2.
- **Assignments are meaningful only for Field Supervisors.** The permission matrix marks
  scope-narrowing only in that role's column, so assignments for other roles are refused, and a
  role change away from Field Supervisor withdraws any the person holds (**FR-036a**).
- **Store-level scope is specified now and refused until P2.** The request shape is final from the
  start so that no client changes when the behaviour is enabled; only the outcome changes (D40,
  approved 2026-12-02).
- **Region names are required in both English and Arabic**, because the product is fully bilingual
  and a region name appears in both interfaces.
- **Refusals are recorded here; deciding what to do about them is not.** FR-046 to FR-049 guarantee
  the signal exists. Thresholds, alert routing, who is paged and how long the records are kept are
  deferred to the hardening spec `014`, when there is real traffic to calibrate against.
- **"Every refused attempt" means every refusal the product decides.** The data store refuses by
  returning nothing, which reports no event, so the four decision points in FR-046 are the complete
  set of refusals that can be recorded at all. SC-014's 100% is stated over that set deliberately,
  rather than over a larger one that could never be measured (FR-046a).
- **Erasure is specified here, but the legal basis is not settled.** FR-043 to FR-045 make erasure
  possible without breaking the audit trail. *Whether* and *when* erasure must be offered, and under
  which law, is conflict **C9** and action **A4** — still open, and the gate before any customer
  data is loaded. This specification deliberately makes the capability available early rather than
  discovering after launch that the audit design forecloses it.
- **The platform operator's own screens are out of scope here.** They are specified in `013` and
  built in P3; this specification requires only that the first operator account can be established
  and that operator status exists and is separate from membership.
- **Identifiers are opaque and unguessable**, so that an identifier alone reveals nothing and cannot
  be enumerated.
- **The product never reaches its own data store with a privilege that bypasses isolation** for any
  action taken on a person's behalf.
- **Both a dark and a light theme are supported, dark by default** (D47, confirmed 2026-12-02). Only
  the stored per-person preference belongs to this specification; the themes themselves are `003`.
- **Breached-password checking depends on the hosting plan, and the plan is a release-gate
  dependency.** The platform offers the check only on a paid tier. Development stays on the free
  tier, where the 10-character minimum is the whole of the enforced policy and is what Gate 0
  evidences; whether staging is upgraded is governed by action **A3** and is unchanged by this
  decision. Production must be on the paid tier before the customer pilot or before it stores any
  real customer credential or data, whichever comes first — carried as a Gate 3 / R1 exit criterion
  and as a precondition of the customer pilot, so the pilot cannot begin while production is still
  on the free tier. Building a product-side breach checker was considered and **rejected**: it would
  duplicate a platform control and extend the product's own code into the password-setting path.

