# Aftercare project

**Verified against:** `3835aa4294` (2026-11-24)
**Domain:** project extension
**Edition:** CE
**Owns:** `aftercare/`, `backend/onyx/server/features/aftercare/`, `web/src/app/admin/aftercare-evaluation/`

## 1. User outcome

Support staff ask about fictional cross-border after-sales policies and inspect citations.
Admins compare saved evaluation runs and inspect failures. No ticket creation tool is supplied.

## 2. Surfaces

The project adds an admin evaluation page and a source-backed support homepage.

## 3. Data model

Typed JSON reports are read from disk. Native chat and document tables remain unchanged.

## 4. Flow

Import manifest documents, build an index, retrieve evidence, answer, and score saved responses.

## 5. Contracts

- Use the complete pinned Standard deployment and native authentication.
- The evaluation endpoint requires FULL_ADMIN_PANEL_ACCESS.
- Missing reports return pending; validated report files supply all displayed metrics.
- Import only the corpus manifest, never evaluation questions or gold answers.
- Preserve raw predictions and failures. Freeze development selection before held-out test requests.
- Use a distinct index when the embedding model or dimension changes.
- The mandatory-search switch is opt-in and must preserve native ACLs and persistence.

## 6. Code

- `backend/onyx/server/features/aftercare/api.py`: fixed artifact path and authenticated report response.
- `backend/onyx/server/features/aftercare/models.py`: typed report contract.
- `web/src/app/admin/aftercare-evaluation/page.tsx`: real SWR request and saved failure display.
- `aftercare/scripts/evaluate.py`: real chat requests, frozen judge and raw results.
- `aftercare/scripts/health.py`: per-document search, report authorization and chat evidence checks.

## 7. Blast radius

Check the chat loop, embedding registry, admin navigation, and original authentication.

## 8. Verification

Run project health checks, inspect the local browser, and compare saved evaluation artifacts.
Use separate baseline and final runs. Do not infer business success from screenshots.
Check the normal restart before claiming persistence. Crash recovery is not guaranteed.

## 9. Footguns and related components

[[core-chat-loop]], [[document-index]], [[chat-frontend]], [[auth-and-identity]].

The recall follow-up adds opt-in candidate reranking and a new frozen same-policy
holdout. The old test is retained as diagnostic/regression data. Its new scores
must not be described as an independent result. Profiles change neither K=5 nor
the corpus, embedding model, or answer prompt. See [[internal-search]].

## Agentic candidate (2026-11-30)

`AFTERCARE_AGENTIC_PERSONA_IDS` opts selected Agents into the native model-directed tool loop.
These IDs must not also appear in the mandatory-search switch.
The existing search Action becomes a read-only bundle: native search and date arithmetic.
Both functions share its database Action ID. Disabling search removes the entire bundle.
The model selects a typed action through `chat/aftercare_decision.py`.
Validated search/date actions become native tool calls; terminal actions use native answer generation.
The planner has a distinct flow tag, bounded context, and a 60-second call deadline.
Search retains native ACLs, citation responses, and persistence.
The candidate uses the policy ranking profile and preserves the top five authorized sections.
A per-turn shared budget allows four executions, at most three searches and two calculations.
Duplicate arguments are blocked. The native six-cycle limit also applies.
The date tool accepts only full dates present in user history or current search output.
This proves date presence, not correct semantic binding or policy applicability.
Sources and arguments are data; the calculator cannot refund or query real orders.
`aftercare/scripts/evaluate_agentic.py` preserves full native responses and uses existing development data for diagnostics.
These runs are not new unseen tests. Historical acceptance data remains unchanged.

The final candidate uses one local 14B model for planning and generation.
Historical 7B metrics do not describe this configuration.
Terminal clarification/abstention messages use native answer packets and state persistence without a second model rewrite.
Answer generation receives user messages and observations as data, without tool-call replay syntax.
After arithmetic without policy evidence, the planner must search while budget remains.

Final candidate context uses `preserve_ranked_sections=True` in the native SearchTool.
Only the opt-in candidate skips secondary LLM selection and expansion, preserving the first five authorized business-ranked sections.
The default is False, so other Agents retain their existing behavior.
No document or ACL is injected by this option.

The follow-up optimization uses `aftercare/config/agentic-optimization-60-protocol.json`
to record the requested final Agentic architecture and unchanged original 60-question regression.
`evaluate_agentic.py --runtime-config` selects a versioned runtime snapshot without
overwriting prior frozen configurations or evaluation runs.

`aftercare/scripts/promote_agentic.py` promotes a completed 60-question regression build
through supported APIs, retaining the previous Agent and configuration snapshot.
Promotion follows the user-selected final architecture; it is not an unseen accuracy claim.

The shared `demo aftercare` entry and `aftercare/scripts/start.sh` select Agentic.
`demo aftercare-original` uses the preserved historical startup for explicit comparison.
Final product setup uses Agent6 and enables Agentic on default chat Agent0.

`aftercare/scripts/report_agentic60.py` checks identical dataset hashes and question
coverage before comparing original RAG, pre-optimization Agentic, and final Agentic.
It audits citation document IDs against the actual native tool response documents,
not merely the corpus manifest. It retains per-category quality and all failed cases.

The final answer review is a bounded extra LLM stage with typed statements and
program-rendered source numbers. Same-model review is not independent scoring.
Review latency is included in native chat timing, and output is buffered before
chunked native emission. No generation or review code reads evaluation gold.

The final selection retains the exposed 60-question dataset and unchanged judge.
Same-model review experiments can be interrupted with their partial predictions
and interruption reason retained; these are not published as completed runs.
The direct generation candidate keeps policy evidence and arithmetic validation.
