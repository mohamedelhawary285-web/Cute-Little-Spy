# Design approvals

Each page of this spec is built only after the product owner approves its design here.

| Task | Design | Approved |
|---|---|---|
| T012 | Account pages and "My area": canvas "Account pages and My area design", <https://claude.ai/artifact/UJgoQeeQPcc3e29sGH8dZT>, version `1798355208-83ec` | 27 December 2026, product owner, in the Claude Code session |
| T035 | Invitations page, invite dialog and both invitation emails: canvas "Invitations design", <https://claude.ai/artifact/TMwGNDoZ64t9miQodynV6D>, version `1798362755-4e70` | 27 December 2026, product owner, in the Claude Code session |
| T048 | Invitation page: canvas "Invitation page design", <https://claude.ai/artifact/1w1oemh6Fq1J5yxzuNEQcW>, version `1798374738-f049` | 27 December 2026, product owner, in the Claude Code session |
| T067 | Members page and its confirmations (role change, removal): no canvas — extension of the T012/T035 look, specified by the UI/UX design check and approved with decisions C1/C2 below | 28 December 2026, product owner, in this session |
| T073 | Regions and assignments: canvas "Regions and assignments design", <https://claude.ai/artifact/PMpc2HCfNWGHEErNDvpryQ>, version `1798450538-e713` | 28 December 2026, product owner, in the Claude Code session |
| T079 | Tenant name and switch: canvas "Team name and switch design", <https://claude.ai/artifact/3cPiANdKEUi3Miuuk4r68k>, version `1798456138-f8fd` | 28 December 2026, product owner, in the Claude Code session |
| T048, changed | Joining on the invitation page (D80): no canvas, approved from pictures of the built page | 29 December 2026, product owner, in the Claude Code session |
| T084 | Handing over ownership and both emails: page "Ownership handover and dashboard review", <https://claude.ai/artifact/1suuukE1CuPT9ojwKXD9w5>, version `1798614619-9034` | 30 December 2026, product owner, in the Claude Code session |
| T089 | Activity log (the audit page) and its download: page "Activity log design review", <https://claude.ai/artifact/VSa6U5V7E26gP7G9dQ5tY1>, version `1798619492-3810` | 30 December 2026, product owner, in the Claude Code session |

## T012: account pages and "My area"

**Covers**: English and Arabic, dark and light, desktop and phone. Sign in, forgotten password, check your email, email link, new password, several teams, no team, team suspended, 12 messages and special cases, and "My area" with its phone menu and its empty, error, loading and refused states.

**Does not cover**: the invitation page (T048), and the tenant name and switch (T079).

**Decided with it**

- The look is an Apple-style layout in the four LCCS colours. Two versions were rejected first: the look of 24 December carried over, and Apple's own colours.
- Links are underlined. An error is an icon, bold words and, on a wrong field, a thicker border. No colour carries meaning alone.
- The pages say "team" (فريق) for a tenant.
- "My area" groups regions into "You can submit here" and "View only".
- On the sign-in page the eyes follow the mouse and look away while the password field has the focus. Everywhere else they are still. The limits of spec `015` FR-075 still apply.
- In the dark theme the logo sits on a light rounded tile.
- Added on 28 December 2026 at the request of the product owner, who approved it that day in the Claude Code session: on the new password page a small red message says, while the person types, what the password still lacks. A password refused on saving is red there too. This is the one red, `fieldError` in `apps/web/design/tokens.json`, and only this page uses it. The icon and bold words stay.

**What the build has to change**

- `apps/web/design/tokens.json` gets the new font, text sizes and corners first (spec `015` FR-076). The colours stay. Font: the system font on Apple devices, otherwise Inter, and Noto Sans Arabic for Arabic.
- New values must not change the pages already built. Those get this look later, as separate work with its own approval.

**Not tested in the canvas**: the moving eyes and the "Show" button. T014 and T016 test them in the build.

## T035: invitations page, invite dialog and emails

**Covers**: English and Arabic, dark and light, desktop and phone. The list with its five statuses, "email not sent", a skipped region and an erased address; the invite dialog, also with regions for a Field Supervisor; the revoke question; 18 messages and special cases; and the English and Arabic emails.

**Does not cover**: the invitation page a person opens from the email (T048), and the tenant name and switch (T079).

**Decided with it**

- The look is the one approved in T012.
- Each role has a one-line explanation. No role is chosen in advance. An Admin is not offered "Owner".
- Each chosen region is "Can submit" or "View only", starting on "Can submit". Regions can be left for later.
- "Send again" acts at once and says that the earlier link stopped working. "Revoke" asks first.
- The emails also name the sender, when known, and say that the invitation only works for the invited address. They are designed in light colours only.
- The Administration group of the menu shows an entry only once its page is built, and only to roles that may read it.
- Added while building (T047) and approved on 27 December 2026 in both languages: nine messages under `Admin.invitations` in `apps/web/messages/{en,ar}.json`: `faster.revoked`, `faster.superseded`, `faster.expired`, `faster.other`, `problems.unknownRevoke`, `problems.forbidden`, `problems.failed`, `problems.signedOut` and `problems.teamChanged`.

**Not tested in the canvas**: keyboard use of the dialog, and how email apps show the emails. T040 and T039 cover the page and the email texts; real email apps need a check by hand.

## T048: the invitation page

**Covers**: English and Arabic, dark and light, desktop and phone. Opening the link, check your email, name, sign in first, accept while signed in, cannot be used (signed in and signed out), and nine messages and special cases.

**Does not cover**: the page for a new password and the sign-in page, which are in T012. The sign-in page only gets one more line, for a person on the way to an invitation.

**Decided with it**

- The look is the one approved in T012.
- The page never names the team or the role, because nothing is revealed before the invitation is accepted. It points to the email, which names both.
- "Cannot be used" gives the same message for every reason. Signed in, it also shows the address, "Sign out and try again" and "Open LCCS".
- Signing out from this page keeps the invitation in the browser, so that the person can try again without the email.
- After joining, the person goes straight into the team. There is no "joined" page.
- Opened without a link and without a stored invitation, the page asks the person to open the link in the invitation email.

**Not tested in the canvas**: the change from one state to the next, and the return after sign-in or a new password. T051 tests them in the build.

## T067: members page and its confirmations (no canvas)

**Covers**: English and Arabic, dark and light, phone and desktop. The members list (name, email, role, joined date) as a table at `xl` and cards below, reusing the invitations page's shell, notice slot and pagination ("Show more members", oldest first); the role-change dialog (radios with the one-line role explanations, no role pre-selected, the current role not offered, an Admin never offered Owner, sentences for the new role, the assignments that will end, and losing Owner) and the remove dialog (self-removal adds "You will lose access" in the second person). Confirmations name the person and the effect; refusals close the dialog, refresh the list and show the reason as a page notice. A member with no name shows their email instead; a member with no email shows muted "No email address".

**Decided with it**

- The look is the one approved in T012/T035. No new colours, fonts or components; the one new glyph is a people icon for the menu. No red danger button: destructiveness is carried by the words and by focus resting on the safe button.
- **Transfer ownership is not on this page.** It is US7 (T084/T088) with its own approval; T072 renders no transfer control at all.
- Controls are never pre-disabled by counting Owners: the database guard decides, so the last-Owner refusal and the two-Owners race (SC-010) read correctly.
- **C1 (amends T071)**: `Member` also gains `assignment_count` — the member's current (not revoked) assignments, `0` for every non-Field-Supervisor role, always present. The role-change dialog states this number; the server guard still decides on confirm.
- **C2**: removing yourself lands on `/enter`; demoting yourself to Viewer or Field Supervisor lands on the dashboard. Another member's change or removal stays on the page with its notice. A refusal always refreshes the list first, so the notice never describes stale state.
- An Admin sees no controls on an Owner's row (nothing rendered, not disabled); an Analyst sees none anywhere. Only the signed-in person's own row is marked "(you)".

**Message keys** (binding for T072; Arabic checked by the product owner at T098): under `Admin.members` in `apps/web/messages/{en,ar}.json` — `title`, `intro`, `loading`, `broken`, `brokenText`, `loadAgain`, `none`, `noneText`, `goInvitations`, `columns.{person,email,role,joined,actions}`, `you`, `noEmail`, `changeRole`, `remove`, `actionFor`, `more`, `changeTitle`, `changeFor`, `askText`, `toRole`, `assignmentsEnd` (all six Arabic plural categories), `ownerEffect`, `changing`, `changeConfirm`, `cancel`, `close`, `removeTitle`, `removeText`, `removeSelf`, `keep`, `confirmRemove`, `removing`, `done.{changed,removed}`, `problems.{role,forbidden,lastOwner,changed,gone,signedOut,teamChanged,failed,unknown,unknownRemove}`, plus `Shell.admin.members`. Role names (`Account.roles.*`) and one-line explanations (`Admin.invitations.can.*`) are reused, not duplicated. The exact English and Arabic wordings were in the design-check report delivered with this approval; any wording change while building is recorded here as an addition, as at T035.

## T073: regions and assignments

**Covers**: English and Arabic, dark and light, desktop and phone. The regions tree with add, edit, move and delete; assignments by person, by region and withdrawn; assign and withdraw; and the messages and special cases of both pages, with the one about a dropped region after an invitation is sent again.

**Does not cover**: the planned regions inside the invite dialog (approved in T035), and pages where a Field Supervisor sends in records.

**Decided with it**

- The look is the one approved in T012.
- "By region" lists every supervisor of a region (D77). One region is assigned to one person at a time.
- Moving a region warns that the supervisors who cover it will change.
- "Can submit" is selected at first when assigning.
- There is no switch between "Can submit" and "View only": withdraw the region, then assign it again.
- Every region needs a country. It starts as the country of the region above.
- An Analyst sees both pages without controls.
- Added while building (T076 to T078) and approved on 28 December 2026 by the product owner, in the Claude Code session, in both languages in `apps/web/messages/{en,ar}.json`:
  - `Admin.regions`: `moveGained`, `moveLost`, `noneRead`, `done.added`, `done.movedTop`, `done.saved`, `problems.{parentGone,unknown,unknownDelete,forbidden,failed,signedOut,teamChanged}`.
  - `Admin.assignments`: `includesLater`, `noneAssigned`, `noMatch`, `problems.{regionGone,gone,unknownWithdraw,forbidden,failed,signedOut,teamChanged}`.
  - `Admin.invitations`: `regions.{loading,broken,noMatch}`, and the plural forms of `skipped` and `done.againDropped`.
  - The words on a button while it works ("Adding…", "Saving…", "Deleting…", "Assigning…", "Withdrawing…").

**Not tested in the canvas**: the change from one state to the next. T074 tests it in the build.

## T079: tenant name and switch

**Covers**: English and Arabic, dark and light, desktop and phone. The name with one team and with several, the switch, the first page after switching, another tab that still shows the team before, and seven messages and special cases, with pages that still have the earlier look.

**Does not cover**: a new look for the pages built before T012.

**Decided with it**

- The look is the one approved in T012.
- The name and the role are always visible: under the logo, and on a phone under the bar at the top.
- The switch shows with two or more teams. A suspended team is marked and cannot be pressed.
- After a switch the whole page loads again, so nothing of the team before stays.
- Another open tab says that the team changed. What was typed there stays readable but cannot be saved, and its next page is a whole page of the new team.
- The browser remembers the last team after signing out (US6 scenario 3). Before, signing out forgot it. Only the team's id is kept, and it never grants access.
- Approved with it, not drawn: the message for a team that is suspended while the list is open (`Shell.team.problems.suspended`).
- The texts are under `Shell.team` in `apps/web/messages/{en,ar}.json`.

**Not tested in the canvas**: the switch itself, two tabs and signing in again. T081 tests them in the build.

## T048, changed: joining on the invitation page (no canvas)

**Covers**: the page a new person sees when they open the link. It replaces "check your email" and, for them, the separate page for the name. The pictures showed English in light on desktop and phone, and Arabic in dark on a phone.

**Decided with it**

- One email only (D80). The page asks for the name, email, password and confirm password, in that order.
- The email must be the invited one. The page never names it.
- The password rule is always visible. While typing, a red line says what the password still lacks, or that the two differ.
- The page asks what the visitor needs as soon as the link opens. Somebody with an account sees "Sign in to accept" at once.
- New texts: `Account.confirmPassword`, `Account.problems.{emailOther,mismatch,long}` and `Account.join.notOpened` in `apps/web/messages/{en,ar}.json`.

## T084: handing over ownership

**Covers**: English and Arabic, dark and light, desktop and phone. The action on the Owner's own row of the Members page, the dialog, the message afterwards, and the emails to the new and the previous Owner.

**Decided with it**

- Only an Owner sees the action, and only on their own row.
- Nobody is chosen in advance. The explanation appears once a member is chosen: it names the new Owner and says who can undo it. If the team has another Owner, it says that they can undo it too.
- The emails have no link, so they cannot be mistaken for a request to sign in.
- The texts are under `Admin.members` in `apps/web/messages/{en,ar}.json` and in `apps/api/src/api/mail_texts.py`.

## T089: the activity log

**Covers**: English and Arabic, dark and light, desktop, tablet and phone. The list, the filter, the download, the states (loading, no match, empty, list failed, older entries failed, download failed, dates the wrong way round) and the words for every action in the registry.

**Decided with it**

- The page is called "Activity log" / "سجل النشاط", not "Audit log".
- Entries are grouped by day, newest first, and the page names the tenant's time zone.
- The filter has one choice of what happened and two dates. The "To" day is included. The download holds exactly what the applied filter shows.
- An erased person is "Erased person" with the first 8 characters of their id. The file has the full id.
- A removed member is "Someone who is no longer in the team" with the same short code, because names come only for people who acted in the log.
- An entry without a person reads "LCCS, automatically"; an account made from an invitation reads "The invited person".
- The filter does not offer the five actions that a team's log does not normally hold, but they have words too.
