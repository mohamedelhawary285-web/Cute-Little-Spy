# Design approvals

Each page of this spec is built only after the product owner approves its design here.

| Task | Design | Approved |
|---|---|---|
| T012 | Account pages and "My area": canvas "Account pages and My area design", <https://claude.ai/artifact/UJgoQeeQPcc3e29sGH8dZT>, version `1798355208-83ec` | 27 December 2026, product owner, in the Claude Code session |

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

**What the build has to change**

- `apps/web/design/tokens.json` gets the new font, text sizes and corners first (spec `015` FR-076). The colours stay. Font: the system font on Apple devices, otherwise Inter, and Noto Sans Arabic for Arabic.
- New values must not change the pages already built. Those get this look later, as separate work with its own approval.

**Not tested in the canvas**: the moving eyes and the "Show" button. T014 and T016 test them in the build.
