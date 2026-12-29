# Feature Specification: Invitations, Sign-in and Members

**Feature Branch**: `002-invitations-and-members`

**Created**: 2026-12-26

**Status**: Draft

**Input**: User description: "docs/implementation-plan.md: create the specification of the next spec"

**Requirements source**: `implementation-plan.md` §7 (`002`) and P1.1, P1.3, P1.5, P1.6 · FB-001, FB-008 · `traceability.md` rows 1, 2, 4, 25 and 27

**Builds on**: spec `001`, which owns the rules for tenants, roles, regions, assignments and audit. This spec does not change them. It adds the invitation workflow, its emails, and the screens.

## Clarifications

### Session 2026-12-26

- Q: The plan puts sign-in in spec `003`; spec `015` says it comes with `002`. Which account pages belong here? → A: **Sign-in, email link, sign-out, forgotten password, accepting an invitation, and a simple switch between tenants.** Spec `003` keeps the rest of the app shell.
- Q: D15 postponed the ownership transfer screen to R2, and D68 parked the rest of that list. Is it in this spec? → A: **Yes**, as one action for Owners on the members page. This reverses that part of D15 and D68.
- Q: No spec owns the tenant settings page. Does this one? → A: **No.** It is out of scope and still needs an owner.
- Q: Which page does a Field Supervisor see first? → A: **A "My area" page** with their assigned regions. Spec `008` can add visits to it.
- Q: How long does a person stay signed in? → A: **Until 7 days without use, and never longer than 30 days.**
- Q: Where does a new person's name come from? → A: **They enter it when joining.** It is required.
- Q: How many emails does a new person need? → A (29 December 2026): **One.** The invitation page asks for the name, the address and the password. This replaces the separate password email (D80).
- Q: Who gets an email when someone else changes their access? → A: **Only an ownership transfer sends one, to both people.** A new role or a removal sends none.
- Q: How long is the address of someone who never joined kept? → A: **90 days after the invitation ended, then it is erased.** The history entry stays without it.

## Canonical Terms

Spec `001` defines **tenant**, **person**, **membership** and the role names. This spec adds:

| Term | Meaning in this spec |
|---|---|
| **Administrator** | A Company Owner or a Company Admin |
| **Invitation** | An offer of one role in one tenant, sent to one email address |
| **Pending** | An invitation that can still be accepted: not accepted, revoked, replaced or expired |
| **Invitation link** | The secret address in the invitation email |
| **Planned regions** | Regions chosen in an invitation, which become assignments when it is accepted |
| **First page** | Where a person lands after signing in, joining or switching: "My area" for a Field Supervisor, the dashboard for every other role |

## User Scenarios & Testing *(mandatory)*

Stories 1 to 3 together are the MVP: a colleague can be invited, join and work.

### User Story 1 - A person signs in and out (Priority: P1) 🎯 MVP

A person with an account opens the product, signs in with their email address and a password or a one-time email link, and lands in their tenant. They can replace a forgotten password, and sign out.

**Why this priority**: No sign-in page exists, so nobody can use the product outside tests. Every other story needs it.

**Independent Test**: With an existing account, sign in by password and by email link, reset the password, sign in with the new one, and sign out, in English and Arabic. As a Field Supervisor, land on "My area".

**Acceptance Scenarios**:

1. **Given** a member of one active tenant, **When** they sign in with the right password, **Then** they land on their first page in that tenant.
2. **Given** a wrong password for a real account and any password for an unknown address, **When** each is tried, **Then** both show the same message.
3. **Given** a person asks for an email link or a new password, **When** the address has no account, **Then** the page says the same as for an address that has one.
4. **Given** an email link older than one hour or already used, **When** it is opened, **Then** nobody is signed in and the page offers a new link.
5. **Given** too many failed attempts, **When** the person tries again, **Then** they are told when they can retry, and not whether the account exists.
6. **Given** a signed-out person who opened a page inside the product, **When** they sign in, **Then** they reach that page. An address outside the product is never followed.
7. **Given** a signed-in person, **When** they sign out and press Back, **Then** no tenant data is shown.
8. **Given** a person whose only tenant is suspended, **When** they sign in, **Then** they see that the tenant is suspended, and none of its data.
9. **Given** a person with no membership, **When** they sign in, **Then** they see that they belong to no tenant yet and what to do, not an error.
10. **Given** a device that was not used for 7 days, or a sign-in more than 30 days old, **When** the product is opened, **Then** the person has to sign in again.

---

### User Story 2 - An administrator invites a colleague (Priority: P1) 🎯 MVP

An administrator enters a colleague's email address, chooses a role and the email's language, and sends the invitation. For a Field Supervisor they can also choose regions. They see each invitation's status, and can send it again or revoke it.

**Why this priority**: An invitation is the only way to get an account (spec `001` FR-014).

**Independent Test**: Invite an address, confirm the email arrives in the chosen language, resend it, confirm that only the newest link works, then revoke it and confirm that no link works.

**Acceptance Scenarios**:

1. **Given** an administrator, **When** they invite an address as Analyst, **Then** the invitation is listed as pending with its role, sender and expiry date, and the email is sent.
2. **Given** a pending invitation or a membership for an address, **When** the same address is invited to that tenant again, **Then** it is refused and the reason is shown.
3. **Given** an expired or revoked invitation, **When** the address is invited again, **Then** it succeeds.
4. **Given** a pending invitation, **When** it is sent again, **Then** a new link works for seven days and the earlier link stops at once.
5. **Given** a pending invitation, **When** it is revoked, **Then** its link stops at once and the list shows it as revoked.
6. **Given** a Company Admin, **When** they try to invite an Owner, **Then** it is refused. An Owner can.
7. **Given** the email could not be sent, **When** the administrator looks at the invitation, **Then** they see that it was not sent and can try again.
8. **Given** an Analyst, Field Supervisor or Viewer, **When** they request the invitations, **Then** they are refused.

---

### User Story 3 - An invited person joins the tenant (Priority: P1) 🎯 MVP

A person opens the link in their email and accepts. Someone new chooses a password and enters their name first. Someone who already has an account signs in. Either way they land in the tenant with the invited role.

**Why this priority**: It completes the only way into the product.

**Independent Test**: Accept one invitation with a new address and one with an address that belongs to another tenant. Confirm each person has exactly one new membership, with the invited role.

**Acceptance Scenarios**:

1. **Given** a person with no account, **When** they open the link, **Then** the same page asks for their name, the invited email address, and a password typed twice. No second email is sent, and until they accept they are not a member and the invitation stays pending.
2. **Given** they have entered a name, the invited address and a password, **When** they accept, **Then** in one step they get an account, become a member with that name and the invited role, are signed in, and land in that tenant. Without a name, or with another address, they cannot accept, and the page never names the invited address.
3. **Given** a person who already has an account, **When** they accept while signed in with the invited address, **Then** they join in one step, are not asked for a name they already have, and keep their other memberships.
4. **Given** a person signed in with a different address, **When** they try to accept, **Then** no membership is created, and they get the message of scenario 5. The page shows which address is signed in and offers to sign out.
5. **Given** a link that is unknown, expired, revoked, replaced, already used or for another address, **When** it is accepted, **Then** the same message is shown each time, with the advice to ask for a new invitation.
6. **Given** planned regions, **When** a Field Supervisor accepts, **Then** those regions are assigned to them in the same step.
7. **Given** the link was only opened, for example by an email scanner, **When** nobody presses Accept, **Then** nothing changes.
8. **Given** two attempts to accept at the same moment, **When** both finish, **Then** exactly one membership exists.

---

### User Story 4 - An administrator manages members (Priority: P2)

An administrator sees who belongs to the tenant, changes a role and removes a member. An Analyst can read the list.

**Why this priority**: Access has to be corrected and ended, but only after people can join.

**Independent Test**: Change a member's role and remove another while both are signed in. Confirm both changes apply on their next action.

**Acceptance Scenarios**:

1. **Given** an administrator, **When** they open the members page, **Then** they see each member's name, email address, role and joining date.
2. **Given** a member being changed or removed, **When** the administrator confirms, **Then** the change applies on that member's next action, without signing out.
3. **Given** a Field Supervisor with assignments, **When** their role is about to change, **Then** the confirmation says how many region assignments will be withdrawn.
4. **Given** the only Owner, **When** someone tries to remove them or change their role, **Then** it is refused and the page explains that a tenant needs an Owner.
5. **Given** a Company Admin, **When** they look at an Owner, **Then** they have no controls to change them, and a direct attempt is refused.
6. **Given** two Owners who remove themselves at the same moment, **When** both finish, **Then** one succeeds and one Owner remains.
7. **Given** a removed member, **When** they are invited again, **Then** they can rejoin with the role in the new invitation, and no earlier assignment returns.

---

### User Story 5 - An administrator sets where a supervisor works (Priority: P2)

An administrator builds the tenant's regions as a tree, with names in English and Arabic. They assign Field Supervisors to regions and withdraw assignments.

**Why this priority**: A Field Supervisor without an assignment reaches no field data. Field work itself arrives with spec `008`.

**Independent Test**: Build a three-level tree, assign a supervisor to the middle level, and confirm their area covers it and everything below. Withdraw it and confirm that the area is empty.

**Acceptance Scenarios**:

1. **Given** an administrator, **When** they add a region with both names under a parent, **Then** it appears in the tree in that place.
2. **Given** a change that would make a region its own ancestor or create a ninth level, **When** it is saved, **Then** it is refused with the reason.
3. **Given** a Field Supervisor, **When** they are assigned to a region, **Then** the page shows that everything below it is included.
4. **Given** an assignment, **When** it is withdrawn, **Then** it stops on the supervisor's next action and stays in the history.
5. **Given** a member with another role, **When** someone tries to assign a region to them, **Then** it is refused with the reason.
6. **Given** a region with regions below it, assignments (current or withdrawn), branches or market records, **When** someone tries to delete it, **Then** it is refused, and the page says that a region in use cannot be deleted.
7. **Given** a request to assign one store, **When** it is sent, **Then** it is refused as "not available yet". The page does not offer it.
8. **Given** an Analyst, **When** they open regions or assignments, **Then** they can read them and have no controls. A Field Supervisor sees only their own assignments, and a Viewer is refused.
9. **Given** a Field Supervisor with assignments, **When** they open "My area", **Then** they see each assigned region, that everything below it is included, and whether they may submit there.
10. **Given** a Field Supervisor without an assignment, **When** they open "My area", **Then** it says that no region is assigned yet and to ask an administrator.

---

### User Story 6 - A person changes between tenants (Priority: P2)

A person who belongs to several tenants sees which one they are in and changes to another.

**Why this priority**: Accepting a second invitation would otherwise leave the person unable to return to the first tenant.

**Independent Test**: With a member of two tenants with different data and roles, switch between them. Confirm that the data and the controls change completely.

**Acceptance Scenarios**:

1. **Given** a member of two tenants, **When** they switch, **Then** they land on the first page of the other tenant, with that tenant's data and their role there.
2. **Given** a member of one tenant, **When** they use the product, **Then** the tenant's name is shown and no switch is offered.
3. **Given** a member of two tenants who signs in, **When** they still belong to the tenant they used last on that device, **Then** they return to it. Otherwise they are asked to choose.
4. **Given** one of their tenants is suspended, **When** they open the switch, **Then** it is marked as suspended and they can still use the other.

---

### User Story 7 - An Owner hands over ownership (Priority: P3)

An Owner chooses another member as the new Owner. The new Owner takes over and the previous one becomes a Company Admin.

**Why this priority**: It is rare, but without it an Owner who leaves needs our support.

**Independent Test**: Transfer ownership and confirm that the tenant had an Owner throughout, and that both people have their new roles on their next action.

**Acceptance Scenarios**:

1. **Given** an Owner, **When** they choose a member and confirm, **Then** that member is an Owner, the previous Owner is a Company Admin, and both changes are in the audit log.
2. **Given** the confirmation, **When** it is shown, **Then** it names the new Owner and says that only the new Owner can reverse it.
3. **Given** anyone who is not an Owner, **When** they look for this action, **Then** it is not offered, and a direct attempt is refused.
4. **Given** a completed transfer, **When** both people check their email, **Then** each has a message in their own language that names the tenant, the new Owner, and when it happened.

---

### User Story 8 - An administrator reads the audit log (Priority: P3)

An administrator reads who changed what and when, filters the list, and downloads it.

**Why this priority**: The entries are already recorded. This makes them readable without our help.

**Independent Test**: Invite, change and remove a member, then find each entry by its filter and in the downloaded file.

**Acceptance Scenarios**:

1. **Given** an administrator, **When** they open the audit log, **Then** they see the newest entries first, each with the person, the action in plain words and the time in the tenant's timezone.
2. **Given** a kind of action and a period, **When** they filter, **Then** only matching entries are shown, and the download contains the same entries.
3. **Given** an entry by a person whose details were erased, **When** it is shown, **Then** it says that the person was erased and stays separate from other erased people.
4. **Given** an Analyst, Field Supervisor or Viewer, **When** they request the audit log, **Then** they are refused.

### Edge Cases

- **The inviter leaves or loses their role**: The invitation stays valid. It can be revoked.
- **The tenant is suspended before acceptance**: Acceptance is refused with the same message as an invalid link. After reactivation the link works if it has not expired.
- **A planned region is deleted before acceptance**: The person joins without it, and administrators see that it was not assigned. No wider region replaces it.
- **The wrong role or address was invited**: These cannot be edited. The administrator revokes the invitation and sends a new one.
- **A new person's account is made but joining does not finish**: They sign in with the password they chose and open the same link again until it expires. Signed in without accepting, they see scenario 9 of story 1.
- **The address differs only in capital letters or surrounding spaces**: It is the same address.
- **An invitation expires while the page is open**: Acceptance is refused with the message for an invalid link.
- **A platform operator accepts an invitation**: It is refused, because an operator is never a member of a tenant (spec `001` FR-024).
- **A member who joined before this feature has no name**: Their email address is shown instead.
- **The email about an ownership transfer cannot be sent**: The transfer stands, and the failure is recorded for the operator.
- **An address is invited again after it was erased from the history**: It is treated as a new address.
- **Two administrators change one member at the same moment**: The second sees the current state before trying again.
- **An administrator removes themselves**: The confirmation says that they will lose access. The last-Owner rule still applies.
- **A person switches tenant in one browser tab**: A form still open in another tab MUST NOT be saved into the newly chosen tenant.

## Requirements *(mandatory)*

### Functional Requirements

#### Rules for every story

- **FR-001**: The system MUST apply every rule of spec `001`. If this spec and `001` disagree, `001` wins until it is changed.
- **FR-002**: Every action MUST be refused on the server for roles that may not do it, whether or not a screen offers it.
- **FR-003**: Every screen, message and email of this feature MUST be available in English and Arabic, in the right direction, and every screen in the dark and light themes.
- **FR-004**: The account pages and "My area" MUST work at phone width. The administration pages MUST work on desktop and tablet.
- **FR-005**: Every change to an invitation, membership, region or assignment MUST be in the tenant's audit log, with who did it and when.

#### Sign-in and accounts

- **FR-006**: A person MUST be able to sign in with a password or a one-time email link, sign out, and replace a forgotten password.
- **FR-007**: No page of sign-in or password reset may show whether an email address has an account.
- **FR-008**: The sign-in limits of spec `001` (FR-021 to FR-021d) MUST apply to every sign-in, and a refused person MUST see when to try again.
- **FR-009**: A new password MUST meet spec `001` FR-017. The rule MUST be shown before the person submits, and a refusal MUST say what to change.
- **FR-010**: After sign-in the system MUST only follow addresses inside the product.
- **FR-011**: After sign-out, no page may show tenant data until someone signs in again.
- **FR-012**: The product's start page MUST take a signed-in person to the app and anyone else to sign-in.
- **FR-013**: The sign-in page MUST follow the logo rules of spec `015` FR-075.
- **FR-045**: A person MUST have to sign in again after 7 days without using the product on that device, and at the latest 30 days after signing in there. Either limit may take effect up to one hour late.
- **FR-046**: After signing in, a Field Supervisor MUST land on "My area" and every other role on the dashboard, unless FR-010 leads to another page.

#### Sending invitations

- **FR-014**: An administrator MUST be able to invite one email address with one role. Only an Owner may invite an Owner.
- **FR-015**: An invitation MUST expire seven days after it is sent.
- **FR-016**: A tenant MUST have at most one pending invitation per address, and none for a current member. An expired invitation MUST NOT block a new one.
- **FR-017**: The administrator MUST choose the email's language, English or Arabic, starting from the tenant's default. The email MUST name the tenant, the role and the expiry date.
- **FR-018**: For a Field Supervisor, the administrator MUST be able to choose planned regions. Other roles MUST be refused planned regions. The choice appears on the screen together with story 5, which builds the regions it lists.
- **FR-019**: Sending again MUST create a new link and end the earlier one at once. Revoking MUST end the link at once.
- **FR-020**: Administrators MUST see each invitation's role, status, sender, sending date and expiry, and whether its email was sent. The statuses are pending, accepted, revoked, replaced and expired.
- **FR-021**: If the email cannot be handed over for delivery, the invitation MUST stay pending, be marked as not sent, and offer to send again.
- **FR-022**: A tenant MUST be limited to 50 invitation emails an hour, resends included. The refusal MUST say when sending is possible again.
- **FR-023**: The secret in an invitation link MUST appear only in the email and, after the link is opened, in protected storage of that person's own browser. It MUST NOT appear in any list, message, log or audit entry, and MUST NOT be sent to another website.
- **FR-047**: The address of an invitation that was never accepted MUST be erased 90 days after it expired, was revoked or was replaced. Its history entry stays. Audit entries MUST NOT contain the address at any time (spec `001` FR-043). If the person has an account but never joined a tenant, the address MUST be erased from the account too.

#### Accepting invitations

- **FR-024**: Accepting MUST need a deliberate action. Opening the link alone MUST change nothing.
- **FR-025**: A person without an account MUST choose their own password before they become a member. No one else may see or set it.
- **FR-026**: Only a person signed in with the invited address may accept.
- **FR-027**: The membership, the planned regions, the end of the invitation and the audit entry MUST all happen, or none of them. A region that no longer exists is skipped and reported to administrators.
- **FR-028**: Every link that cannot be used MUST give the same answer, whatever the reason.
- **FR-029**: One invitation MUST create at most one membership, also under simultaneous attempts.
- **FR-030**: Failed acceptance attempts MUST be limited to 20 an hour per internet address.
- **FR-031**: After accepting, the person MUST land in the tenant they joined.
- **FR-048**: A person without a name MUST enter one before accepting. Someone who has a name MUST NOT be asked again.

#### Members and ownership

- **FR-032**: Administrators and Analysts MUST be able to read the member list with name, email address, role and joining date. Other roles MUST be refused.
- **FR-033**: Administrators MUST be able to change a role and remove a member, within spec `001` FR-028 and FR-030. Each MUST need confirmation that names the person and the effect.
- **FR-034**: An Owner MUST be able to transfer ownership to another member. The previous Owner becomes a Company Admin, and the tenant always has an Owner.
- **FR-049**: An ownership transfer MUST send an email to the new and the previous Owner, each in their own language. A role change or a removal MUST NOT send one.

#### Regions and assignments

- **FR-035**: Administrators MUST be able to add, rename, move and delete regions, within the limits of spec `001` FR-031 and FR-032. A region MUST NOT be deleted while other regions, assignments (withdrawn ones included, because they are history), branches or market records refer to it.
- **FR-036**: Administrators MUST be able to assign Field Supervisors to regions, choose whether they may submit there, and withdraw an assignment.
- **FR-037**: The assignments page MUST show current and withdrawn assignments, and which Field Supervisors have none. It MUST also list, for each region, every Field Supervisor assigned to it, because a region may have several (D77).
- **FR-038**: Assignment to a single store MUST stay refused (spec `001` FR-038) and MUST NOT be offered on a screen.
- **FR-050**: A Field Supervisor MUST be able to read their own current assignments on "My area". No other role gets this page.

#### Tenant switch

- **FR-039**: The app MUST show the current tenant's name. A person with several memberships MUST be able to switch between them.
- **FR-040**: The system MUST check membership again after every switch. The remembered tenant is only a convenience and never grants access.
- **FR-041**: After a switch, nothing of the previous tenant may stay on screen, and an open form MUST NOT be saved into another tenant.

#### Navigation and audit log

- **FR-042**: Administrators MUST reach these pages from an Administration group in the app's navigation. Analysts MUST see only the pages they may read, and other roles none of them. A Field Supervisor MUST see "My area" in the navigation.
- **FR-043**: Administrators MUST be able to read the audit log, filter it by kind of action and period, and download what the filter shows. The download MUST open correctly in Excel with Arabic text.
- **FR-044**: The audit log MUST show names from the person's record at reading time, and MUST NOT store them in the entry (spec `001` FR-043).

### Key Entities

- **Invitation**: One offer of a role to an address in a tenant. Has a language, planned regions, a sender, an expiry, a status, and whether its email was sent. A resend replaces it with a new one. The address is erased 90 days after an invitation ends without acceptance.
- **Membership**, **Region**, **Assignment**, **Audit entry**: as defined in spec `001`. This feature adds no new kind of any of them.

### Out of Scope

| Item | Where it belongs |
|---|---|
| Tenant settings page | No spec owns it yet |
| Deleting a tenant's or a competitor's data, storage used (FB-008) | No spec owns it yet |
| Operator screens, creating a tenant, inviting its first Owner from a screen | Spec `013` |
| Assignment to single stores | A later spec, when store scope is enabled |
| Remaining app shell, profile page, theme choice | Spec `003` |
| Self-registration, sign-in with Google or Microsoft, two-step sign-in | Not planned for this release |
| Inviting many people from a file | Not planned for this release |

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An administrator sends an invitation in under **1 minute**.
- **SC-002**: **95%** of invitation emails arrive within **2 minutes** of sending.
- **SC-003**: A new person goes from opening the invitation to their first page in under **3 minutes**, not counting the wait for the email.
- **SC-004**: In a test with at least five people new to the product, at least **4 of 5** join without help.
- **SC-005**: A person reaches their first page in under **3 seconds** after a correct sign-in on a normal connection.
- **SC-006**: Across every unusable link and every simultaneous attempt tested, **zero** wrong or duplicate memberships are created, and **all** refusals are identical.
- **SC-007**: The secret of an invitation link is found **zero** times in responses, logs and audit entries.
- **SC-008**: **100%** of role changes, removals and withdrawals apply on the person's next action.
- **SC-009**: **100%** of the role and page combinations in this spec behave as written, on the screen and when requested directly.
- **SC-010**: The journeys carried over from spec `001` for invitations, supervisor areas and the last Owner (FB-002) pass in English and Arabic, and so does the sign-in and tenant switching journey (FB-003).
- **SC-011**: Every page of this feature meets WCAG 2.2 AA with **zero** serious problems, in both themes and both directions.
- **SC-012**: **Zero** addresses of people who never joined are still stored 91 days after their invitation ended.

## Assumptions

### Decisions made for this draft

The product owner has not decided these.

- **Limits**: 50 invitation emails an hour per tenant, and 20 failed acceptances an hour per internet address. No document gave a number.
- **Expired and resent invitations** stay in the list as history, without the address once FR-047 has erased it.
- **The last sign-in time** that FB-008 asks for in the member list is left out. It is personal data that no story needs.
- **The Analyst's read access** follows the matrix in `roles-and-permissions.md`, not the route list in `frontend.md`, which says Admin for every administration page.

### What already exists

- The rules and services for members, regions, assignments, ownership and the audit log are built and tested. The five invitation services are declared but do nothing yet.
- Accepting an invitation in the database does not yet apply planned regions, and the agreed service format has no place for an invitation's language or whether its email was sent. The plan has to add these without breaking the agreed format.
- The member list does not return email addresses yet.
- No sign-in, account or administration page exists.

### Dependencies

- **Design**: The product owner approves the design of each story's pages before they are built, in the look of D69.
- **Email**: Real invitations need the verified sending domain (A2) and the email service keys (A5). The product owner enters the keys. Tests do not need them.
- **Passwords**: Checking for leaked passwords needs the paid plan in production before any real customer signs in (A23).
- **Signed-in time**: The limits of FR-045 may also need the paid plan. The plan confirms this, and says how they are met where that plan is not used.
- **First Owner**: Until spec `013`, the operator creates a tenant and its first Owner outside the product.

### Records to update

- The reversal of D15 and D68 for ownership transfer needs its own entry in `docs/open-items.md`.
- `implementation-plan.md` assigns the sign-in pages to spec `003`. When `003` is written, it starts from what this spec built.
- `docs/architecture/invitations.md` §2 puts the invited address in the audit entry. FR-047 and spec `001` FR-043 do not allow that, so the document needs a correction.
