# UI Contract

Every page: English and Arabic, both themes, tokens from `apps/web/design`, logical CSS, WCAG 2.2 AA. **The product owner approves each story's design before it is built** (D69). Texts live in `apps/web/messages/{en,ar}.json` under `Account`, `Admin` and `MyArea`.

## Account pages (public, phone width up)

| Route | Shows |
|---|---|
| `/[locale]` | Nothing: redirects to `/enter` or `/sign-in` |
| `/[locale]/sign-in` | Password form, "email me a link", "forgot password". Logo per spec `015` FR-075; its eyes look away while the password field has the focus |
| `/[locale]/forgot-password` | One field. Always the same answer |
| `/[locale]/auth/confirm` | One button to use the email link. A used or old link offers a new one |
| `/[locale]/reset-password` | New password, with the rule shown first |
| `/[locale]/invite/accept` | See below |
| `/[locale]/enter` | No page: chooses the tenant and redirects (R12) |
| `/[locale]/choose-tenant`, `/no-tenant`, `/suspended` | Tenant list; what to do without a tenant; the suspended message |

`?next=` is followed only when it is a path inside `/[locale]/app`.

### States of `/invite/accept`

ready (Accept button) · check your email for the password link · sign in first · enter your name · joined (redirects) · cannot be used · signed in with another address (shows that address, "Sign out", and the "cannot be used" text after a try) · too many tries (when to retry) · no JavaScript.

## Pages in the app

| Route | Read | Change |
|---|---|---|
| `/app/admin/members` | Owner, Admin, Analyst | Owner, Admin. Transfer: Owner |
| `/app/admin/invitations` | Owner, Admin | Owner, Admin |
| `/app/admin/regions` | Owner, Admin, Analyst | Owner, Admin |
| `/app/admin/assignments` | Owner, Admin, Analyst | Owner, Admin |
| `/app/admin/audit` | Owner, Admin | none |
| `/app/my-area` | Field Supervisor | none |

- A role that may not read a page gets the app's "not found" page. The server decides, not the menu. Exception, from the approved design (T012): "My area" says that it is only for Field Supervisors and links to the dashboard.
- The navigation shows an **Administration** group with only the pages the role may read. A Field Supervisor sees "My area" and lands on it from `/app`.
- Every page has loading, empty, error and refused states. "My area" without a region says to ask an administrator.
- Confirmations name the person and the effect. Changing a Field Supervisor's role says how many assignments end. Transfer says that only the new Owner can undo it. Removing yourself says that you lose access.
- The tenant's name is always visible. The switch appears only with two or more tenants, and marks suspended ones.
