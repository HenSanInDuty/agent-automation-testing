# Checklist usability fix: scope decisions

Date: 2026-12-01. Trigger: the owner tried the Checklists feature and said "Khó xài cho user quá. Xem xét lại toàn bộ rồi chỉnh sửa". No more detail was given. Scope was chosen by Claude under the standing "run through without gates" instruction for this plan; nothing here was confirmed by the owner yet.

## What the audit found (2026-12-01, five lenses, 100 findings)

Raw results: scratch only (not kept in the repo). Short version:

- The owner's own checklist (`437f7a10`, 201 rows, target mongchiton.vn) stopped at "Analysed", the one state with no primary button. Claude's plan for it: 14 check, 33 agent, 154 manual rows. The page shows no summary of that split.
- One person can never finish: the uploader is offered an enabled "Approve plan" and is refused after the confirm dialog. There is no hand-over to a second person.
- The plan table does not say what a row checks; the detail is behind one "Open" button per row, in a form with raw field names (role, name, literal id, interval ms).
- Preconditions are refused after the click, and "Open Vision settings" links to `/`, which has no settings (they are on `/agent`).
- No step indicator, no durations, no success feedback; Save is in a header that scrolls away; saving an edit silently cancels matched elements, approval and visible results.
- Words: internal codes shown with underscores removed, four names for one concept, list and page name the same state differently.

## Decisions

| # | Decision | Why |
|---|----------|-----|
| D1 | Guided page: a six-step journey strip (Upload, Plan, Review, Approve, Run, Results) and one "next step" card per state with one primary action. The header keeps title and status only. | Three independent proposals agreed that the missing map is the main cost. |
| D2 | Small additive backend read: `viewer` (`is_author`, `can_edit`, `can_decide`, `can_run`) and `filename` on checklist responses. No migration. The page offers Approve only to someone who may approve; an author gets "Copy link for the reviewer". | The exact author rule lives on the server; guessing it in the browser would drift. |
| D3 | The read-only "find the elements" run starts by itself only when the person ticked a visible box for this request and the open page sees planning finish. Never on page open, never after a save. | The owner's checklists target a production site. No run may start without a per-request, visible choice. |
| D4 | Upload dialog can create and start planning in one click, through an acknowledgement box that is unticked every time. | Removes the "Parsed" stop and keeps fixed decision 2 (explicit per-request acknowledgement). |
| D5 | Plan and Results are two tabs. | The page was 17 screens before results and 38 after. |
| D6 | Plan tab: overview counts that filter, one plain sentence per row, "needs a look" first, search, bulk change. No paging or grouping. | Paging is a declared non-goal of the original plan; the specs count all rows. |
| D7 | Row sheet: what was found first, Previous/Next, Save inside, "Find it by" as one choice, settings shown per check kind in plain words. | The current editor cannot be used by a non-developer, and a missing setting cannot be added. |
| D8 | Sticky unsaved bar with Save and Discard, a warning where saving cancels an approval or hides results, a leave guard, toasts on success. | |
| D9 | Approve dialog: three short lines, unmatched rows decided inside it (`accept_unresolved` in the first request), "Approve and run the checks". | Today that path always costs one refused request. |
| D10 | Planning preconditions read before the click; the settings link goes to `/agent`; each refusal has its own title and next step. | |
| D11 | Results: verdict counted in rows, problems first, counts that filter, retry buttons named for what they do, link back to the plan, larger screenshot on demand. | |
| D12 | List: same status words as the page, "next step / who acts", file name, last project remembered. Overview links to Checklists. | |
| D13 | Upload dialog: needs stated before the file is chosen, project named, page address above the columns with the project's allowed sites, buttons always in view, a way out for a file uploaded before. | |
| D14 | 390 px: plan rows and result rows stack; no sideways page scroll. | |
| D15 | English stays (fixed decision), one glossary, one spelling. | |

## D16 (2026-12-02): one person may approve their own plan

The owner wrote on 2026-12-02, after trying the rebuilt screens: "sửa lại 1 người có thể tự duyệt". This reverses fixed decision 4 of 2026-11-29 (the approver differs from every author) as the default.

How it is built (chosen by Claude; the owner asked only for the outcome):

- The rule becomes a deployment setting, `CHECKLIST_REQUIRE_SECOND_APPROVER`, default `false`. With `false`, anyone whose role may approve can approve, including an author. With `true`, the old rule and its refusal `reviewer_is_author` apply unchanged.
- Why a setting and not a deletion: the old rule has tests, an ADR and screens; keeping it switchable costs one condition in the server and keeps separation of duties available for a deployment that wants it.
- The server tells the screens which mode is on (`viewer.second_person_required` on a checklist, `second_person_required` on the list answer). `viewer.can_decide` keeps its meaning (the role may approve). A server that does not send the field is treated as "second person required", which is what such a server enforces.
- An approval is still an explicit act by a person with the approving role, and still covers one plan hash only. Nothing else in the fixed decisions changes.

## D17 (2026-12-02): the safety rule for AI-agent tasks looks at what the task asks, not at names

The owner asked why 154 of the 201 rows of their checklist are "By hand" and then wrote "sửa lại bộ lọc an toàn". Measured on that checklist: 18 rows were set to By hand by the keyword rule (`MUTATING_KEYWORDS`, a plain "contains"), because the site's main buttons are called "Tải game", "Đăng Ký" and "Nạp Thẻ" and the rule cannot tell a button name from an instruction.

What changes (chosen by Claude; the owner asked only for the fix):

- Rule 2. A task is refused when it asks the agent to do one of the listed things, and accepted when it only looks. Words inside double quotes are names. A task that starts with a looking verb, has no pressing or typing verb and uses no keyword as an action is accepted even when it names such a button. Everything else with a keyword is refused as before. `password=` is refused always. Exact rule and examples (54 at first, 114 after the red team): `packages/contracts/fixtures/checklist-agent-task-rule.json`, read by the server tests and by the dashboard tests.
- The list grows by `send`, `log in`, `sign in`, `sign up`, `check out`, `checkout`, which the old list missed.
- The planning prompt becomes `checklist-analysis-v2`: Claude is told to start an agent task with a looking verb and to write the name of a control in double quotes. It is also told that the agent cannot hover, so a row about hovering becomes a hover check on one element or stays By hand.
- The layers behind the rule are unchanged and remain the real guard on a live site: a person approves the plan, and the agent's executor refuses submit and reset controls, controls with a blocked name, unsafe typed text, downloads and other origins (`domain/vision_agent_safety.py`, ADR-046).
- The agent has no hover action (`AGENT_ACTION_KINDS`), so a hover task is safe but the agent cannot really do it. That is a limit of the agent, not of this rule.

What does not change by itself: a checklist that is already planned keeps its plan, and the task Claude wrote for a demoted row was never stored (the analysis record keeps only counts). The plan screen gets a filter by the reason a row is By hand, and a bulk change to "AI suggestion" writes a task that names the row's item in quotes, so those rows can be moved by hand.

Not verified: prompt v2 was not run against Claude (that needs a real planning run).

## Kept as they are (owner's decisions of 2026-11-29)

Three row classes; analysis through `claude_cli` with consent plus per-request acknowledgement; resolve-and-confirm; xlsx/csv only; at most 2 concurrent runs. "Reviewer differs from every author" was kept until 2026-12-02 and is now a setting that is off by default (D16).

## Not in this fix (needs the owner)

- Rows are imported only when a result cell already has text (`domain/checklist.py` `build_rows`); a blank checklist is refused. Changing it alters acceptance criterion 1 of the original plan.
- Planning again after "Analysed", retrying a failed find-elements run for the same plan, resending agent rows left over by the per-request quota, delete/rename, "send back with a note", a reviewer queue, a picture of the matched element.
- Coverage: on the owner's file 154 of 201 rows are manual. That is an analysis and check-kind question, not a screen question.
