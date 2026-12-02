# FB-013 — AI Assistant

**Added:** plan v2.2 (2026-12-02) · Release tier: **R1** · ADR 0004

## Specify input

Give users an assistant they can ask questions about their market data in plain language, in
English or Arabic.

A user opens the assistant, asks a question — "how do our prices in Riyadh compare with our two
biggest competitors?", "which competitor opened branches this quarter?" — and gets an answer built
from the tenant's own approved data. Every answer lists the records it used, as links the user can
open to check the number themselves. Where the data does not support an answer, the assistant says
so rather than estimating.

Conversations are saved, listed with their titles, and can be reopened, renamed and deleted. A
conversation can optionally belong to a research project.

The assistant only ever uses data the person asking is already allowed to see. A Field Supervisor
asking about prices gets answers about their assigned stores and nothing else. A Viewer gets
approved data only. Nobody can obtain another tenant's data through a question, however it is
phrased.

Answers are labelled as AI-generated. A tenant administrator can turn external AI processing off
for the whole tenant, in which case the assistant is unavailable with a clear explanation rather
than quietly returning worse answers. A tenant can also see how many tokens it has used and the
monthly cap that applies.

User stories:
- P1: As an Analyst, I ask a comparison question and get an answer citing specific records.
- P1: As a user, my conversations are saved and I can reopen them.
- P1: As a Field Supervisor, the assistant answers only about my assigned stores.
- P1: As a Viewer, the assistant never reveals data awaiting review.
- P2: As a user, I attach a conversation to a research project.
- P2: As a Company Admin, I turn external AI processing off and the assistant is disabled with an
  explanation.
- P3: As a Company Admin, I see this tenant's AI usage against its cap.

Success criteria: no question can surface a record the asker could not open directly, proven by
test for each role; instructions embedded in an uploaded document never change the assistant's
behaviour.

## Plan notes

- Tables `ai_conversations`, `ai_messages` (with a `citations` array of entity references).
- **Retrieval runs as the calling user through RLS**, reading only `v_approved_*`; it never uses
  the service role. This is the security boundary, not a prompt instruction.
- Streaming responses; the assistant has no tools that write data.
- Retrieved content is delimited and declared data; the system prompt states that instructions
  inside retrieved content are not followed.
- Per-tenant monthly token cap; exceeding it disables the feature with a message rather than
  switching to a cheaper model.
