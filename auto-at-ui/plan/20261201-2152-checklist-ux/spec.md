# Checklist usability fix: build specification

Date: 2026-12-01 (revised the same day after two independent reviews; the review ids T-01 to T-19 and N-01 to N-32 are not repeated here). Scope is fixed by `decision.md` (D1 to D15) in this folder. This file is the single design; the seven `wp-*.md` files in this folder split it into work packages. Paths are relative to `auto-at-ui/` unless they start with a drive letter.

Nothing in this stage changed source code. Every code fact below was read in the working tree on 2026-12-01 and carries a `file:line`.

Rules that hold for every package:

- Fixed decisions stay: three row classes with agent results advisory and never counted as passed; analysis by `claude_cli` needs tenant consent and a per-request acknowledgement; resolve-and-confirm; the approver differs from every author; xlsx/csv only; at most 2 concurrent runs; plain English.
- Production safety (D3): no analysis, find-the-elements run or checklist run starts without a visible choice made by the person for that request. Nothing starts on page load. Nothing starts after a save.
- Truth about the website: no sentence may promise that nothing touches the website before approval. The find-the-elements run opens the page before approval, by design. The one sentence for this is `findWords.beforeApproval` (3.2 item 10).
- All rules and all user-facing words live in the model package (`apps/dashboard/app/checklist-*.ts`). UI packages render what the model exports and never write a sentence of their own. The only exception is the two Overview entries of 3.1.
- All rows of the shown list stay in the DOM in the plan table and in the result matrix: no paging, no virtualisation, no closed groups. The file preview (3.5) is exempt: nothing is edited there, it shows 10 rows and one button shows all.
- No new npm dependency. `sonner` is mounted in `apps/dashboard/app/layout.tsx:22` at the bottom right, where the unsaved bar and the sheet footer are. Every checklist toast is therefore sent with `toastPlace` (4.4), which puts it at the top centre: `toast.success(text, toastPlace)`.
- Browser storage only through `checklist-storage.ts` (last project, the D3 tick), always inside try/catch.
- Counts: every sentence that holds a count has a singular form for 1 (4.4 "Counts").
- One shared working tree, nothing committed. The checklist sources are untracked (`git status`: `?? apps/dashboard/app/checklists/`, `?? apps/dashboard/app/checklist-*.ts`, `?? apps/control-plane/application/checklist_*.py`, `?? tests/test_checklist_*.py`) and more than 30 tracked files carry uncommitted changes, so separate checkouts or worktrees cannot be used. Therefore: no package runs a git command that changes files (`stash`, `checkout`, `restore`, `reset`, `clean`, `commit`); a package edits only the files it owns; an error that tsc or eslint reports in a file you do not own goes into your report and is never fixed by you. Section 6 says which checks each package needs green.
- Looking at screens while building: only through the harness in `plan/20261201-2152-checklist-ux/harness/` (section 7). Never start `next dev` by hand and never open a checklist page against the local stack: it proxies to the control plane on 127.0.0.1:7000 (`apps/dashboard/next.config.mjs:3-6`), which holds a checklist that targets a production site.
- Existing exported names and existing component props stay valid until `fe-page` has replaced their last use (see 4.9). The Playwright specs are expected to fail between `fe-model` and `qa-specs`.

## 1. Target flow

Today: 9 in-app clicks, the page address typed by hand, 4 waits without a duration, and a refusal that cannot be avoided for a tester working alone (the uploader is offered "Approve plan" and is refused after the dialog, `apps/dashboard/app/checklists/[id]/page.tsx:197`, `apps/control-plane/application/checklist_execution.py:305-306`).

### 1.1 Author (uploads and prepares)

| # | What the person does | Clicks | What the product does |
|---|---|---|---|
| 1 | Checklists, "Upload checklist" | 1 | The last project is preselected. The dialog names the project, states what the file needs (two result columns; only rows that already have something in a result cell are read) and that a second person approves. "Page to check" is already filled when the project allows exactly one website. |
| 2 | Chooses the file | 1 + file picker | The file is read, columns are matched from the headings, the line "We matched your columns from the headings. Please check them." is shown. |
| 3 | Ticks "Send the text of these rows to Claude and start planning now" | 1 | The second box appears. |
| 4 | Ticks "When the plan is ready, also open the page and look for the buttons, links and texts the checks need" (optional, D3) | 1 | Nothing yet. The hint says the page is opened once for each automatic check, that this starts only while the checklist page is open, and that changing rows afterwards means repeating it. |
| 5 | "Create and plan with Claude" | 1 | Checklist created, planning requested, the page opens on step 2 of 6 "Claude is planning the checks" with rows planned, a duration and what happens if they leave. |
| 6 | Waits with the page open | 0 | Planning ends while the page is open: step 3. Only because box 4 was ticked for this request, the read-only search for the elements starts by itself; the card shows its progress. Rows can be looked through meanwhile; Save waits until the search has finished (3.7). |
| 7 | Reviews: "Review the N rows that need a fix", Next, Next; edits collect in the bar; "Save changes (n)" | as needed | After a save the card offers "Find the elements on the page" (1 click, never automatic). |
| 8 | Step 4 "Ask a second person to approve": the card still offers the rows that need a fix or a look, then "Copy link for the second person" | 1 | Link copied, toast. The page watches and updates when the approval arrives. |

Shortest path: 6 clicks, no typing, no refusal. Without boxes 3 and 4 the path is: "Create checklist", "Plan the checks with Claude", "Send and plan the checks", "Find the elements on the page", "Copy link for the second person" (7 clicks).

A person who works alone still stops at step 8. That is fixed decision 4; the card says so and says where people are added (3.4). It is the first question for the owner in section 8.

### 1.2 Second person (approves)

D16 (2026-12-02): this section is the flow when `second_person_required` is on (or unknown). When it is off, the approver may be the author: step 4 is the approve card "Check the plan and approve it" for them too (3.4), with a line saying they prepared the plan themselves.

| # | What the person does | Clicks | What the product does |
|---|---|---|---|
| 1 | Opens the link (deep links survive sign-in, `apps/dashboard/app/components/app-shell-state.ts:36-39`) | 0 | Step 4 "Check the plan and approve it". The card says what to check (the automatic checks and the AI tasks) and offers "Show the N automatic checks". Rows are locked: a person who may edit gets "Edit the plan" with the warning that saving makes them an author; a person whose role cannot edit (role Reviewer, `apps/control-plane/domain/authorization.py:44`) gets one sentence and no button. |
| 2 | "Approve plan" | 1 | Dialog: lines with counts; rows not found on the page are listed, rows whose page could not be read are listed apart with their own sentence, one box "Run these N rows anyway" covers both. |
| 3 | "Approve and run the checks" (or "Approve only") | 1 | One decision request (with `accept_unresolved` when the box is ticked), then the run request. Step 5 with progress, the Results tab opens. |
| 4 | "Download the filled file" | 1 | Step 6, verdict counted in rows, problems first. |

3 clicks. A person whose role can approve but not run (role Reviewer) gets one button "Approve plan"; the author's open page then shows step 5 "Run the checks".

### 1.3 Refusals that can still happen

The plan changed meanwhile, the role table changed, Claude went offline between the check and the click, the server's list of rows not found differs from the browser's. Each keeps an alert under the card with its own title and next step (3.13). The last one is settled inside the approve dialog in at most three requests (3.10 "Fallbacks").

## 2. Glossary

One word per thing. The left column never appears on screen.

### 2.1 Things

| Internal | Shown |
|---|---|
| checklist | checklist |
| target_url | Page to check |
| project policy `allowed_origins` | websites this project may test |
| the target site | the website (never "site" alone) |
| tenant | your organisation |
| roles | the names of the Admin page (`apps/dashboard/app/admin/page.tsx:27-31`): Viewer, Contributor, Reviewer, Project admin, Tenant admin. "An administrator" is used only where either admin role can help |
| column `page` | Page |
| column `area` | Area |
| column `item` | Item |
| column `content` | What to check |
| column `label` | Text on the page |
| column `result_desktop` / `result_mobile` | Desktop result / Mobile result |
| analysis | planning ("Claude plans the checks") |
| plan (of a row) | how the row is checked |
| plan (all rows) | the plan |
| provider `claude_cli` | Claude (an AI model) |
| agent (row class), vision agent session | the AI agent |
| resolve run | finding the elements on the page ("Find the elements on the page", "Looking on the page"). "The elements" is explained where it first appears: the buttons, links, images and texts the rows talk about |
| resolve batch, run batch | part, and only in progress labels ("3 of 10 parts done"). Sentences give minutes and how often the page is opened, never a count of parts |
| viewport desktop / mobile | desktop screen (1280x720) / mobile screen (390x844); short: Desktop / Mobile; in a sentence "on desktop and on mobile" |
| decision / approval | approval |
| author | the person who uploaded, planned or edited the checklist |
| second person required (D16) | the deployment setting `checklist_require_second_approver` (default off). Off: anyone whose role may approve can approve, an author too. On: the approver must differ from every author, and the screens use the words "second person" below. The screens learn it from `viewer.second_person_required` and, on the list, from `second_person_required`; no answer counts as on. Where this glossary says "a second person", that is the on form; the off form is in the same section |
| reviewer, approver | a second person ("Copy link for the second person"; decision D2 wrote "Copy link for the reviewer", the button follows this glossary and does the same). "Reviewer" appears only as the role name |
| plan hash | never shown |
| scoring run | the checks ("Run the checks") |
| result cell | result (a row has two: desktop and mobile) |
| export | the filled file |
| params | settings |
| target (TargetRef) | how to find the element |
| control plane | the server |
| draft (unsaved edit) | unsaved change |
| confidence | how sure Claude was ("{n}% sure") |

### 2.2 States (list and page use the same words)

| State | Badge | Tone | Pulses | Journey step |
|---|---|---|---|---|
| parsed | Not planned yet | neutral | no | 2 Plan |
| analyzing | Claude is planning | warning | yes | 2 Plan |
| analyzed | Plan ready to review | neutral | no | 3 Review |
| analyzed while the search runs | Looking on the page | warning | yes | 3 Review |
| resolved | Waiting for approval | neutral | no | 4 Approve |
| approved | Approved, ready to run | success | no | 5 Run |
| running | Checks running | warning | yes | 5 Run |
| done | Finished | success | no | 6 Results |

Journey steps (title / caption): 1 Upload / Your file; 2 Plan / Claude proposes; 3 Review / You check the plan; 4 Approve / A second person (second person required off: "You or a reviewer"); 5 Run / Automatic; 6 Results / Download the file.

### 2.3 Row classes

| Internal | Shown | One-line meaning |
|---|---|---|
| check | Automatic check | The platform opens the page and checks it on desktop and mobile. The result is Pass or Fail. |
| agent | AI suggestion | The AI agent tries the row on desktop and writes what it saw. Advice only; it never counts as a pass. |
| manual | By hand | Left for a person. The filled file marks the row as "Cần kiểm tay". |

### 2.4 Check kinds

"What it asserts" was read in `apps/control-plane/application/checklist_renderer.py:122-197` and `checklist_checks_dynamic.py:57-181`.

| Kind | Shown name | Sentence (`{el}` = element phrase, 2.5) |
|---|---|---|
| text_present | Shows this text | Checks that {el} is visible and contains "{text}". Without a text: Checks that {el} is visible. |
| viewport_visible | Is visible on the page | Checks that {el} is visible on the page. |
| link_target_blank | Link opens in a new tab | Checks that {el} opens in a new tab. With `href_contains`: add " Its address must contain "{href_contains}"." |
| cursor_on_hover | Mouse pointer changes over it (desktop only) | Checks that the mouse pointer turns into a hand over {el}. Desktop only. With another `cursor`: Checks that the mouse pointer changes to "{cursor}" over {el}. Desktop only. |
| style_on_hover | Look changes under the mouse (desktop only) | Checks that {el} changes its look when the mouse is over it. Desktop only. |
| attribute_literal | Has an exact technical value (for example an id) | Checks that {el} has {attribute} = "{value}". |
| seo_meta | Page title or search description is exactly this | `meta` = title: Checks that the page title is exactly "{value}". Otherwise: Checks that the page's "{meta}" text is exactly "{value}". |
| url_slug | Page address contains this | Checks that the page address contains "{slug}". |
| carousel_autoplay | Slider moves to the next slide by itself | Checks that {el} moves to the next slide by itself (time between slides: {interval_ms / 1000} s). With `pause_on_hover` true: add " It must stop while the mouse is over it." |
| network_state | Shows the right message while loading, when empty or on error | Checks that the page shows "{expect_text}" when its data is still loading. / ... comes back empty. / ... fails to load. |
| no kind chosen | (none) | No check chosen yet. Open the row and choose what must be true. |
| unknown kind | the code with underscores replaced | Automatic check: {code with underscores replaced}. |

A value that is missing in a sentence is written `(not set yet)`. Values from the file or the plan are cut to 60 characters and always rendered as text.

AI suggestion row: `The AI agent tries: "{task, cut to 120}". Advice only.` By-hand row: `By hand: {reason}.`

### 2.5 How to find the element (target)

The server uses exactly one way, in this order, always an exact match (`checklist_renderer.py:93-107`); a role without a name counts as nothing (`packages/contracts/src/auto_at/contracts/checklist_analysis.py:114-117`).

| Internal | "Find it by" option | Field labels | Element phrase |
|---|---|---|---|
| role + name | Its kind and the words on it | Kind of element; Words on it | the {link, button, image, heading, text box, checkbox, tab, menu item} "{name}"; other role: the "{role}" element "{name}" |
| text | The exact text it shows | Text | the text "{text}" |
| alt | The description of an image (alt text) | Image description | the image described as "{alt}" |
| label | The label of a form field | Label of the field | the form field labelled "{label}" |
| literal_id | An id written in this row of your file | Id | the element with id "{id}" |
| nothing usable | (placeholder) Choose how to find it | | an element that is not described yet |

"Kind of element" choices (value / label): link / Link, button / Button, img / Image, heading / Heading, textbox / Text box, checkbox / Checkbox, tab / Tab, menuitem / Menu item, other / Other (free text, at most 40 characters).

### 2.6 Settings (params) per kind

Keys and types mirror `PARAM_RULES` (`checklist_analysis.py:82-97`). "Required" is what the renderer needs to build the check (`checklist_renderer.py:110-114, 173-197`, `checklist_checks_dynamic.py:57-63, 132-143`). The slider interval is accepted up to 60000 by the contract but the renderer refuses anything above 15000 (`checklist_checks_dynamic.py:19, 61`), so the form says 15000.

| Kind | Key | Label | Type | Required | Hint |
|---|---|---|---|---|---|
| text_present | text | Text it must show | text | no | Leave empty to check only that the element is visible. |
| viewport_visible | (none) | | | | This check needs no settings. |
| link_target_blank | href_contains | The link address must contain | text | no | For example /lien-he. Leave empty to check only that it opens in a new tab. |
| cursor_on_hover | cursor | Pointer to expect | text | no | Leave empty for the hand (pointer). |
| style_on_hover | (none shown; a stored `property` is kept but not offered, the check does not read it, `checklist_renderer.py:155-170`) | | | | This check needs no settings. |
| attribute_literal | attribute | Attribute name | text | yes | For example id or href. |
| attribute_literal | value | Value it must have | text | yes | |
| seo_meta | meta | Which text of the page | choice: title / Page title, description / Search description, og:title / Title when the page is shared (og:title), og:description / Description when the page is shared (og:description) | yes | A stored value that is not one of these is shown as one more option with its own text (4.4). |
| seo_meta | value | Exact text to expect | text | yes | |
| url_slug | slug | Part of the address that must be there | text | yes | For example /san-pham. |
| carousel_autoplay | interval_ms | Time between slides, in milliseconds | whole number 100 to 15000 | yes | 1000 is one second, so 3000 means 3 seconds. From 100 to 15000. |
| carousel_autoplay | pause_on_hover | Must it stop while the mouse is over it? | Yes / No | no (absent = No) | |
| network_state | url_pattern | Which data request to delay or block | text, or a pick list when `resolve.desktop.requests` exists | no for saving, needed to run | Pick one of the requests the page made. The list appears after the elements were looked for. |
| network_state | state | Situation to show | choice: loading / Still loading, empty / No data, error / Error | yes | |
| network_state | expect_text | Text the page must show then | text | yes | |

Text settings take at most 200 characters (`checklist_analysis.py:66-67`).

### 2.7 Reasons for "By hand" (manual_reason)

| Code | In a sentence (`By hand: ...`) | Who sets it |
|---|---|---|
| design_comparison | it has to be compared with the design | person or Claude |
| needs_account | it needs signing in | person or Claude |
| not_observable | a script cannot see this on the page | person or Claude |
| other | there is no automatic way to check it | person or Claude |
| analysis_failed | Claude could not plan this row | platform |
| low_confidence | Claude was not sure how to check it | platform |
| agent_task_mutating | its task can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download); the agent may only look and read | platform |

Short form (by-hand note and the "Why by hand" filter): "where the AI task could ask for more than looking".
| literal_id_not_in_source | the id is not written in this row of your file | platform |
| params_not_allowed | Claude proposed a setting this check cannot use | platform |
| target_missing | Claude did not say which element to look at | platform |

The select in the row sheet and the bulk bar offer the first four (`manualReasonOptions`): "It has to be compared with the design", "It needs signing in", "A script cannot see this on the page", "Another reason" (the option for `other`; its sentence stays "By hand: there is no automatic way to check it.").

`agent_task_mutating` is decided by rule 2 (decision D17), which looks at what the task asks, not at names: `agent_task_refusal(task)` in `packages/contracts/src/auto_at/contracts/checklist_analysis.py` returns the word it reports or None, and `plan_problem` answers `agent_task_mutating` exactly when it returns a word. The rule and its 114 examples are in `packages/contracts/fixtures/checklist-agent-task-rule.json`, binding for the server and the screens. In short: `password=` always refuses; text inside double quotes (", the curly pair, the guillemets) is a name and is ignored; a task with none of the listed words (substring: gửi, đăng ký, đăng kí, đăng nhập, nạp, thanh toán, xoá, xóa, đặt hàng, tải, submit, register, login, pay, delete, download, send; whole word: log in, sign in, sign up, check out, checkout) is accepted; a task with one is still accepted when it starts with a looking verb, contains no pressing or typing verb and no keyword stands where an instruction is (start of the task, after . ; , : or after a lead word such as "to", "and", "hãy"). So "Check that the "Tải game" button is shown" and "Check that all download buttons are shown" are accepted, "bấm nút Gửi" and "Check the page and download the file" are refused. The reported word is the first listed keyword found, and is what the screens show (3.6). A person's edit is checked by the same rule (422 `plan_rejected`, reason `agent_task_mutating`); the confidence threshold, the person's approval and the agent's own executor guard are unchanged. Revision after the red team: both sides first fold the text the same way (NFKC, format characters deleted, one whitespace set, lower case, code-point positions); the lead words also hold connectives (also, finally, now, after, before, by, when, if, you, khi, bằng cách ...); the interaction terms also hold words such as with, works, flow, chức năng, với; a quoted span is a name only when it has at most 40 characters and 5 words and does not stand at the start, after . ; or a lead word other than and/or/và, or right after a pressing or typing verb. When rule 2 refuses a task, the plan gap sentence keeps its first sentence and adds advice by cause (hard term: remove it, quotes do not help; task already starts with a looking verb: the word reads as something to do; otherwise start with a looking verb).

### 2.8 What was found on the page (resolve)

| Entry | Tag in the table | Tone | "Needs a look" |
|---|---|---|---|
| count 1 | Found on the page | success | no |
| count 0 | Not found on the page | warning | fix |
| count 2 or more | {n} elements match | warning | fix |
| reason resolve_missing (or a null count with no other reason) | Page could not be read | warning | look (nothing to fix: the check looks again when it runs) |
| reason source_rejected | A setting is missing | warning | fix |
| reason kind_not_supported (legacy data only: the current server has a check for all ten kinds, `checklist_renderer.py:215-224`, `checklist_checks_dynamic.py:184-194`) | No automatic check yet | muted | no |
| reason not_applicable | Not checked on mobile | muted | no |

When only one screen has the problem the tag ends with " (desktop)" or " (mobile)".

"Needs a look" has two levels. Level fix: the row cannot be checked as it is (not complete, not found, several found, a setting missing). Level look: the row can stay as it is, but a person may want to see it (Claude was not sure, Claude left it by hand for a platform reason, the page could not be read). The card and the overview count the two apart, so that 52 optional rows do not read as 52 problems.

"Needs a look" reasons that do not come from the page: `Not complete: {what is missing}` (fix); `Claude was not sure` (look; confidence under 0.6 or reason low_confidence, only when the reason is none or low_confidence: a row Claude failed to plan gets `Claude could not plan this row` alone); `Claude could not plan this row` (look; reason analysis_failed); the by-hand reason with a capital first letter for the other platform reasons (look). One item per cause. A row without a plan needs no look.

### 2.9 Result statuses

| Status | Shown | Hint | Tone |
|---|---|---|---|
| pass | Pass | The check ran and found what the plan says to look for. | success |
| fail | Fail | The check ran and did not find what the plan says to look for. | danger |
| error | Could not check | The check did not finish, so there is no pass or fail. | warning |
| na | Does not apply | This check does not apply to this screen size. | muted |
| manual | By hand | A person has to check this row. | neutral |
| not_run | Not run yet | This result is not there yet. | muted |
| agent_advisory | AI suggestion | What the AI agent saw. Advice only; it is not a pass or a fail. | neutral |

Row outcomes (one per row, worst first): failed, could not be checked, not run yet, passed, AI suggestion, by hand, does not apply.

A pass means the check found what the PLAN describes (Claude's or a person's reading of the row), for example that a look changes under the mouse; it does not prove the whole sentence of the row. That is why a second person approves the plan, and the words above say "what the plan says".

In the filled file the words are fixed Vietnamese text (`apps/control-plane/application/checklist_export.py:39-47`): Đạt, Không có/Sai, Cần kiểm tay (by hand and AI suggestion), Lỗi chạy, Chưa chạy, Không áp dụng.

### 2.10 Result codes (`detail.code`)

| Code | Sentence |
|---|---|
| assertion_failed | The page did not show what this check looks for. |
| target_unresolved | The element was not found on the page, or was found more than once. |
| test_missing | This check did not run. Run it again. |
| test_duplicate | This check ran twice with different answers, so it does not count. Run it again. |
| flaky | The check passed only on a second try, so it does not count as a pass. |
| assertion_not_confirmed, test_unknown | The check ended without a clear answer. Run it again. |
| run_timeout, test_timedOut | The check ran out of time. Run it again. |
| tests_missing | These checks did not run. Run them again. |
| tests_truncated | These checks were cut off. Run them again. |
| no_result | No answer came back. Run it again. |
| run_errored | The test machine stopped before this check finished. Run it again. |
| run_cancelled | The check was cancelled. Run it again. |
| test_failed | The check stopped with an error before it could decide. Run it again. |
| test_skipped | The check was skipped. Run it again. |
| test_interrupted | The check was interrupted. Run it again. |
| hover_on_mobile | Hover needs a mouse, so this is not checked on mobile. |
| manual_row | You check this row by hand. |
| agent_desktop_only | The AI agent works on desktop only. Check mobile by hand. |
| agent_rows_not_enabled | The AI agent is not switched on for this server, so this row was not tried. |
| kind_not_supported (legacy data only) | There is no automatic check for this yet. Check it by hand. |
| source_rejected | This check could not be built. Open the row and complete its settings. |
| rate_limited | Not sent to the AI agent yet: it takes only a few rows per run. Run everything again sends the next ones and also repeats every automatic check. |
| agent_queued | Waiting for the AI agent. |
| vision_policy_disabled | The AI agent is switched off for your organisation, so this row was not tried. |
| bridge_offline | Claude was not connected, so the AI agent did not try this row. |
| session_unavailable | The AI agent could not finish this row. Run it again. |
| session_cancelled | The AI agent was stopped before it finished this row. |
| session_missing | The AI agent's answer for this row was lost. Run it again. |
| vision_policy_changed | The AI settings changed while the agent was starting. Run it again. |
| task_rejected | The AI agent refused this task. Check this row by hand. |
| submit_rejected | The AI agent could not be started for this row. |
| assessment_missing | The AI agent finished without an answer. |
| target_origin_not_allowed | This website is not allowed for this project, so the AI agent did not try this row. |
| agent_task_assessment | (no sentence; the agent's own note follows) |
| any other | Reason code: {code} |

Sources: `checklist_execution.py:158-190, 220-229`, `checklist_agent_rows.py:57-61, 91-123, 186-208, 264`.

AI agent note from `detail.assessment_status` (`checklist_agent_rows.py:112-116`): achieved "The AI agent thinks this works." / not_achieved "The AI agent thinks this does not work." / blocked "The AI agent could not get far enough to tell." / inconclusive "The AI agent could not tell.", then `detail.summary` cut to 200 characters.

### 2.11 Planning failure codes (`failure_reason` after a failed analysis)

| Codes | Sentence |
|---|---|
| bridge_offline, bridge_login_required, bridge_cli_unsupported, bridge_interrupted, bridge_io_error, bridge_disabled, bridge_tenant_mismatch, analysis_unavailable | Claude was not connected. Ask the person who runs this platform to check the Claude connection, then try again. |
| bridge_model_unavailable | The Claude model is not available for the account this platform uses. Ask the person who runs this platform to check the Claude sign-in, then try again. |
| bridge_queue_full, bridge_deadline_exceeded, bridge_provider_unavailable, bridge_cancelled | Claude was busy or took too long. Wait a few minutes, then try again. |
| bridge_malformed_output, bridge_output_limit, analysis_error, analysis_incomplete | Claude gave an answer that could not be used. Try again. If it happens twice, tell an administrator. |
| bridge_policy_revoked, vision_policy_disabled, provider_not_claude_cli, dom_transfer_not_accepted | The permission to send text to Claude was switched off while Claude was working. A Tenant admin has to allow it again in Agent workspace > Vision Agent > Vision settings. |
| any other | Claude could not finish. Try again. If it keeps failing, give this code to an administrator: {code} |

### 2.12 Refusal codes

See 3.13 (checklist page) and 3.3 (upload dialog). Each has its own title.

Server side, `plan_rejected` with reason `agent_task_mutating` (HTTP 422, a person's edit) and the planning-time demotion to By hand use the same rule 2 (2.7); neither depends on the screen.

## 3. Screens

Every string below is exact copy. `[symbol]` after a string names where it lives in the model (section 4). Strings without a symbol are produced by the function named in the heading of their table.

### 3.1 List page `/checklists`

Owner: fe-list-upload. File `apps/dashboard/app/checklists/page.tsx`. Every string is in `listWords` (4.3).

- Header: eyebrow `[listWords.eyebrow]` "Quality checks", h1 `[listWords.title]` "Checklists", description `[listWords.description(secondPerson)]`: "Upload your QA spreadsheet. Claude proposes how each row is checked, a second person approves, the checks run on desktop and on mobile, and you download the file filled in." (second person not required, D16: "... how each row is checked, you review and approve the plan, the checks run ..."). `secondPerson` is `secondPersonNeeded(list answer second_person_required)`; before the list has loaded, or when the answer has no such field, it is true Action: button `[listWords.upload]` "Upload checklist".
- Project select, label `[listWords.projectLabel]` "Project". On load the page selects `readLastProject()` when that id is in the catalogue, otherwise the first project (today always the first, `page.tsx:41`). Every change calls `writeLastProject(id)`. Read storage in an effect after mount, never during render.
- Table (DataTable with `stacked`), caption `[listWords.caption]` "Checklists of the selected project". Columns:

| Header `[listWords.columns]` | Cell |
|---|---|
| Checklist | The link, text = sheet name only (the specs find it by exact name), href `/checklists/{id}`. Under it, when `filename` is present, a muted line with the file name, `data-testid="checklist-filename"`. |
| Status | `StatusBadge` with `stateView(row.state)`: `status={view.live ? "running" : row.state}`, `tone={view.tone}`, `className="normal-case"`, children `view.label`. |
| Next step | `listNextStep(row.state)` |
| Rows | `row_count` |
| Page to check | `target_url`, truncated with the full value in `title`, as today. |
| Created | `toLocaleString()` as today |

`listNextStep(state, secondPerson = true)`: parsed "Plan the checks with Claude" / analyzing "Wait: Claude is planning" / analyzed "Open it to review the plan" / resolved "A second person approves" (not required: "Approve the plan") / approved "Run the checks" / running "Open it to see progress and results" / done "Download the filled file".

Why "Open it": the server moves a checklist from analyzed to resolved, and from running to done, only when somebody reads its page (`application/checklist_resolve.py:339-341`, `application/checklist_execution.py:496-502`). The list cannot know that the work has finished, so it does not say "Wait".

- Empty list: title `[listWords.emptyTitle]` "No checklists yet", text `[listWords.empty(secondPerson)]`: "Upload a spreadsheet of checks to start. Six steps: you upload, Claude plans the checks, you review, a second person approves, the checks run, and you download the file filled in." (not required: "... you review, you approve the plan, the checks run ...") Button `[listWords.firstUpload]` "Upload your first checklist".
- No project: title `[listWords.noProjectTitle]` "No projects yet", text `[listWords.noProject]`: "A checklist is uploaded into a project. Create a project first." Button `[listWords.goToProjects]` "Go to projects".
- Loading: `[listWords.loadingProjects]` "Loading projects", `[listWords.loadingChecklists]` "Loading checklists". Errors: `errorView`.
- The page passes to `UploadDialog`: `secondPerson` (`secondPersonNeeded(list answer second_person_required)`; true before the list has loaded and when the field is absent), `projectName`, `existing` (the loaded list, or `null` while loading or failed), `lastTarget` (the `target_url` of the newest checklist in the list, or `null`).

Overview `apps/dashboard/app/page.tsx` (same owner): add to `quickLinks` `{ href: "/checklists", title: "Checklists", description: "Upload a QA spreadsheet and get it back filled in.", icon: ListChecks }` (after "Projects & Tests") and to `steps` `{ title: "Check a QA spreadsheet", description: "Upload a checklist and let the platform fill in the results.", href: "/checklists" }` (last). These two entries are the only checklist copy outside the model; `page.tsx` is a server component that already holds its copy inline (`apps/dashboard/app/page.tsx:9-21`).

### 3.2 Upload dialog

Owner: fe-list-upload. Files `_components/upload-dialog.tsx`, `_components/map-columns.tsx`. All strings are in `uploadWords`, `columnRoles` or `findWords` (all in `checklist-model.ts`, 4.3).

Order of the form, top to bottom:

1. Title `[uploadWords.title]` "Upload a checklist". Description `[uploadWords.description(secondPerson)]`: "An .xlsx or .csv file, up to 5 MB and 500 rows, with no macros and no password. A second person has to approve the plan before the checks run." (not required, D16: "... no password. The plan has to be approved before the checks run."). `secondPerson` is the prop of the dialog, from the list answer
2. `[uploadWords.project(name)]`: "Project: {name}" (`data-testid="upload-project"`).
3. Field "Page to check" `[uploadWords.targetLabel]` (was "Target URL", `upload-dialog.tsx:137`), type url, placeholder "https://www.example.com/page". Visible before a file is chosen. Hint by case:
   - websites known, not empty, no `*`: "Every row of this sheet is checked on this one page. This project may test: {origins joined with ", "}." `[uploadWords.targetHint(origins)]`
   - `*` present, or the read failed: "Every row of this sheet is checked on this one page."
   - With two or more websites: one small outline button per website under the field, text = the origin, `aria-label` "Use {origin}". A click fills the field with `{origin}/`. (Buttons, not a datalist: the dialog must keep exactly 8 comboboxes.)
   - Prefill: the field takes `suggestedTarget(origins, lastTarget)` when the dialog opens, and again when the policy read answers, as long as the person has not typed in the field or pressed a "Use" button (keep a `touched` flag; reset it in `reset()`).
   - Websites known and empty: a warning Alert above the field, title "This project has no website it may test yet" `[uploadWords.noSiteTitle]`, text "A Project admin has to add one first: Agent workspace > Vision Agent > Project settings > Allowed origins." `[uploadWords.noSiteText]`, link "Open project settings" to `/agent?settings=project`. The file input is disabled in this one case.
   - Errors under the field (from `targetProblemText`), shown after the first submit: missing "Enter the address of the page to check." / not_web "Enter a full web address that starts with http:// or https://." / not_allowed "This project is not allowed to test {origin}. Allowed: {origins}." With a problem, no request is sent.
4. Field `[uploadWords.fileLabel]` "Checklist file", hint `[uploadWords.fileHint]`, shown before a file is chosen: "The sheet needs two result columns, one for desktop and one for mobile. Only rows that already have something in one of those cells are read; if they are still empty, type a dash (-) in each row you want checked." While uploading: `[uploadWords.reading]` "Reading the file...". After: the file name once (kept line with the icon).
5. Field `[uploadWords.sheetLabel]` "Sheet". Options `[uploadWords.sheetOption(name, hidden, rows)]`: "{name} - {n} rows", hidden sheets "{name} (hidden) - {n} rows" (one row: "- 1 row"). Empty sheet alert `[uploadWords.emptySheet]` "This sheet is empty. Choose another sheet."
6. One line above the columns: all required roles matched: "We matched your columns from the headings. Please check them." `[uploadWords.columnsMatched]`; otherwise "We could not find a column for: {labels}. Choose them below." `[uploadWords.columnsMissing(labels)]`.
7. Column grid (`MapColumns`), seven selects. Legend (screen readers) "What each column holds". Labels and hints from `columnRoles`:

| Role | Label | Hint |
|---|---|---|
| page | Page (optional) | Only used to sort and filter rows. Every row is checked on the one page address above. |
| area | Area (optional) | The part of the page, such as Header or Footer. Used to filter rows. |
| item | Item | Short name of what is checked |
| content | What to check | The sentence that says what must be true |
| label | Text on the page (optional) | The exact words on the button, link or heading |
| result_desktop | Desktop result | The desktop result is written into this column |
| result_mobile | Mobile result | The mobile result is written into this column |

   Options: "Choose a column" / "Not used" / "Column {n}: {heading}" / "(empty heading)". Problems `problemText`: "Choose a column." (kept) / "This column is already used for another field."
8. Rule note under the grid `[uploadWords.rowRule]`: "Only rows that already have something in the Desktop result or Mobile result cell are read. If those cells are still empty, type a dash (-) in each row you want checked, save the file and upload it again. In the file you download, what is in these two columns is replaced by the results."
9. Line after a failed submit (kept role=alert): "Some columns are missing or used twice. See the fields marked in red." `[uploadWords.fixColumns]`. When the page address is missing or refused, Create focuses the address field (it scrolls into view) and shows a second role=alert line above the footer: "The page address is missing or not allowed. See the field marked in red at the top." `[uploadWords.fixAddress]`. The form is one column of `minmax(0,1fr)`: a long file name is cut with an ellipsis (`title` holds the whole name) and never widens the dialog.
10. Acknowledgement (D4), a `HintedCheckbox` (`checklists/_components/hinted-checkbox.tsx`, a local twin of `CheckboxField` that adds `aria-describedby` to the hint; the accessible name stays the label text only): "Send the text of these rows to Claude and start planning now" `[uploadWords.planNow]`. Its hint is a sibling `Hint` element with an id, named by the box through `aria-describedby` (`className="pl-[1.625rem] text-xs"`, the pattern of `apps/dashboard/app/generation-dashboard.tsx:159-160`), never a child of it: the label alone is the name, the hint is the description. Hint text `[uploadWords.planNowHint(model, secondPerson)]` with `model = analysisTarget.model`: "Sent to Claude ({model}), an AI model by Anthropic: the Page, Area, Item, What to check and Text on the page columns. Not sent: other columns, the result columns, the file name and the page address. No check runs until a second person approves the plan. Before that, the page is only opened and read, and only when you ask for it." The last two sentences are `findWords.beforeApproval(secondPerson)`; `planNowHint` appends them. Not required (D16) the first of them reads "No check runs until the plan is approved."; the sentence about the page only being opened and read is unchanged. When `analysisReadiness` says not ready the box is disabled and the hint is "Claude is not ready: {blocker text} You can still create the checklist." `[uploadWords.planNowBlocked(text)]`.
11. Only while box 10 is ticked, a second `HintedCheckbox` (D3): `[findWords.box]` "When the plan is ready, also open the page and look for the buttons, links and texts the checks need". Hint (sibling `Hint`, as in item 10) `[findWords.boxHint(target)]`: "We open {target} in a test browser and read it, once for each automatic check, on desktop and on mobile. Nothing on the website is changed. This starts only if the checklist page is still open when planning ends. If you change rows afterwards, this step has to be repeated. Leave this unticked to start that step yourself later." With an empty address field `{target}` is "the page".
12. Footer (`sticky -bottom-6 -mx-6 -mb-6`: the sticky edge is the content box, so the 24 px padding of the dialog is given back and nothing shows below the buttons), sticky at the bottom of the scrolling dialog so both buttons are always in view at 1280x720 and 390x844: "Cancel" `[uploadWords.cancel]` | "Create checklist" `[uploadWords.create]` or, with box 10 ticked, "Create and plan with Claude" `[uploadWords.createAndPlan]`.

Both boxes are unticked every time the dialog opens, after every file change and after every sheet change (another sheet means other rows would be sent).

Behaviour:

- When the dialog opens it reads, in parallel and each failing silently to "unknown": `getPolicy(apiUrl, projectId)` (`generation-api.ts:42-44`), `getVisionPolicy`, `getVisionProviders` (`generation-api.ts:58-59`). All three are GET.
- Submit with box 10 unticked: as today (`POST /checklists`, navigate).
- Submit with box 10 ticked: `POST /checklists`; then `const answer = await requestAnalysis(apiUrl, created.id)`; then, only when that succeeded and box 11 is ticked, `rememberFindAfterPlan(created.id, answer.requested_by)`; then navigate (`onCreated`). The tick is written after the request succeeded and before the navigation, so the page that opens sees it and a refused request leaves nothing behind. If the analysis request is refused or fails: nothing is stored, `toast.warning(uploadWords.planNotStarted, toastLong)` ("The checklist was created, but planning did not start. Press Plan the checks with Claude on the next page to try again.") and navigate anyway. The dialog does not show the reason; the page shows it only when its own readiness read finds one.
- After a successful create, when `created.row_count < sheet.row_count`: `toast.message(uploadWords.skippedRows(read, total), toastLong)`: "Read {read} of {total} rows of the sheet. Rows with both result cells empty, such as headings, were skipped."
- The same file again (409 `duplicate_upload`, `detail.upload_id` from `application/checklist_upload.py:119-121`): `duplicateView(uploadId, existing, statusLabel)` decides.
  - A listed checklist uses that upload: alert title "This file is already in this project" and text "It was uploaded before. To check the same sheet on another page address or with other columns, save a copy of the file with any small change (for example a note in an empty cell) and upload the copy.", then one link per checklist "Open {sheet} ({status label})" to `/checklists/{id}`. (A checklist cannot be deleted or changed yet; the copy is the one way out that works today, because the server compares file contents, `application/checklist_upload.py:118-121`.)
  - `existing` is known and none uses it: same title, text "It was uploaded before, but no checklist was made from it.", button "Use this file again". The button first calls `listChecklists(apiUrl, projectId)` again. Only when that read succeeds and still no checklist uses the upload does it send `DELETE /uploads/{upload_id}` and upload the kept `File` again. If a checklist uses the upload by now, the dialog switches to the first variant and deletes nothing. If the read fails, it deletes nothing and shows `errorView`. Reason: the delete endpoint does not look for checklists (`application/checklist_upload.py:137-149`), and a checklist whose upload is deleted can no longer be exported.
  - `existing` is `null`: same title, text "It was uploaded before. Close this window and look for it in the list."
- Once a file is chosen, a click outside the dialog does not close it (`onInteractOutside` preventDefault). Escape and Cancel close and delete the upload as today.

File and create refusals (`describeError`), title / message:

| Case | Title | Message |
|---|---|---|
| reject_reason of the file reader (all `zip_*`, `xml_*`, `csv_*`, `not_*`, `macro_workbook`, `external_links`, `too_many_rows`, `column_out_of_range`, `sheet_not_found`, unknown) | This file cannot be used | per reason, below |
| no_check_rows | No rows to check were found | A row is read only if its Desktop result or Mobile result cell already has something in it. Check that the two result columns are the right ones. If those cells are still empty, type a dash (-) in each row you want checked, save the file and upload it again. |
| invalid_target_url | This page address cannot be used | Enter a full web address that starts with http:// or https://. |
| target_origin_not_allowed | This page address cannot be used | This project is not allowed to test that website. A Project admin can allow it in Agent workspace > Vision Agent > Project settings > Allowed origins. |
| 413 or too_large | File too large (kept) | The file is larger than 5 MB. Keep only the checklist sheet and try again. |
| 404 | Not available (kept) | You do not have access to this, or it does not exist. (kept) |
| 409 duplicate_upload | This file is already in this project | It was uploaded before. (the dialog shows `duplicateView` instead of this plain message) |
| 409 source_deleted | This cannot be done right now | The uploaded file was deleted. Upload it again. (kept) |
| 409 checklist_running | This cannot be done right now | The checks are still running. Try again when they finish. |
| 409 other | This cannot be done right now | the server's message |
| 5xx | The server is not responding | Wait a moment and try again. Nothing was lost. |
| no connection | Cannot reach the server | Check your internet connection and try again. |
| anything else | That did not work | the server's message |

Per reason: not_zip_or_csv "This is not an .xlsx or .csv file. In Excel use Save As and choose Excel Workbook (.xlsx)." / not_a_workbook "This file is not an Excel workbook. Save it as .xlsx and try again." / macro_workbook "Files with macros are not accepted. Save a copy as .xlsx without macros and upload that." / external_links "This file links to other files, which is not accepted. In Excel use Data > Edit Links > Break Link, save and upload again." / xml_doctype "The file contains something Excel does not normally write, so it was refused for safety. Open it in Excel, save it as a new .xlsx and upload that." / xml_malformed "The file is damaged. Open it in Excel, save it as a new .xlsx and upload that." / csv_malformed "The .csv file could not be read. Save it again as CSV UTF-8 (comma delimited) and try again." / csv_not_utf8 "The .csv file uses a text format that cannot be read. Save it again as CSV UTF-8 (comma delimited) and try again." / zip_bomb_ratio "The file was refused for safety because it unpacks to far more data than its size. Save a clean copy with only the checklist sheet." / zip_corrupt, zip_duplicate_entry "The file is damaged. Save it again from Excel and try again." / zip_encrypted "Password-protected files are not accepted. Remove the password and try again." / zip_too_large_uncompressed "The file holds too much data. Keep only the checklist sheet." / zip_too_many_entries "The file has too many sheets or embedded objects. Keep only the checklist sheet." / too_many_rows "This sheet has more than 500 rows to check. Split it into smaller sheets." / column_out_of_range "One of the chosen columns is not in this sheet. Choose the columns again." / sheet_not_found "That sheet is no longer in the file." (kept) / unknown "The file was refused (code: {reason}). Give this code to an administrator."

### 3.3 Checklist page: frame

Owner: fe-page. File `apps/dashboard/app/checklists/[id]/page.tsx`. Reading order: title, where I am, what happens now and the one button, then the content.

```
PageHeader   eyebrow "Checklist" | h1 = sheet name | description | actions = status badge only
Journey      nav "Checklist steps"            (must NOT be inside a <header> element)
NextStepCard section "Next step"              one primary action at most
Alert        role=alert, refusals (3.13)      only when there is one
parsed, analyzing:   FilePreview  "Rows read from your file"
analyzed .. done:    Tabs  "Plan ({N})" | "Results"
UnsavedBar   sticky at the bottom, only while there are unsaved changes
RowSheet, PlanDialog, ApproveDialog, ConfirmDialog (save warning, discard), toasts
```

- Eyebrow `[pageWords.eyebrow]` "Checklist". Description `[pageWords.description]`: with a file name "{filename} · {N} rows · Page to check: {url}", without "{N} rows · Page to check: {url}".
- Status badge: `stateView(state, looking)`, rendered like the list badge with `className="px-3 py-1 text-sm normal-case"` and `data-testid="checklist-status"`. No button is left in the header (`page.tsx:194-199` are removed).
- Removed: the grey sentence (`page.tsx:203-206`), the three progress Sections (`page.tsx:226-239, 243-246`), the failure Alert (`page.tsx:221-224`), the batch list (`page.tsx:230`).
- Tabs (`components/ui/tabs`, pattern of `apps/dashboard/app/runs/[id]/page.tsx:122-127`), `TabsList aria-label="Checklist views"`. Triggers "Plan ({N})" `[pageWords.planTab(n)]` and "Results" `[pageWords.resultsTab]`. Only the active tab is mounted. Which tab is active:
  - on the first load: Results in running and done, Plan otherwise;
  - when the state turns to running: Results;
  - when the state leaves running or done for any other state (a save, or a change seen by a reload): Plan;
  - otherwise the person's own choice stays.
- Loading: PageHeader title `[pageWords.loadingTitle]` "Checklist", description `[pageWords.loadingDescription]` "Loading the checklist.", LoadingState `[pageWords.loading]` "Loading checklist". Load error: description `[pageWords.unavailableDescription]` "This checklist could not be shown.", link `[pageWords.back]` "Back to checklists", ErrorState title from `reviewErrorView`, or `[pageWords.unavailable]` "Checklist unavailable" with the text `[pageWords.unavailableText]` "Reload the page to try again." (all as today, `page.tsx:131-138`).

### 3.4 Checklist page: journey strip and next-step card per state

Journey: six steps from `journey(state, secondPerson)` (titles and captions in 2.2; `secondPerson = needsSecondPerson(viewer)`, only the caption of step 4 has a second form). Done steps show a check icon, the current one `aria-current="step"`. Below 640 px: one line "Step {n} of 6: {title}" `[pageWords.stepOf(n, title)]` and six thin segments.

Card: eyebrow, h2 title, lines in normal text colour, the progress bar when present, the primary button (default variant, full width below sm), secondary buttons (outline). Everything comes from `guideFor(input)`.

Eyebrow: "Step {n} of 6 · Your turn" / "Step {n} of 6 · Working" / "Step {n} of 6 · Waiting for someone else" / "Step 6 of 6 · Finished".

Symbols: N rows; a, b, c = automatic checks, AI suggestions, by hand (`counts.check`, `counts.agent`, `counts.manual`); x = rows that need a fix (`counts.fix`); y = rows that are worth a look but need no fix (`counts.look`); u = automatic checks whose element was not found or found more than once (`notFound`); m = automatic checks whose page could not be read (`notRead`); L = how often the page is opened (`loads`); {url} = `targetUrl`; {mins} = `aboutMinutes(...)`, for example "about 2 to 6 minutes".

**How `guideFor` chooses (binding order):**

1. Base card: go to the block of the state in the table below and take the FIRST row whose condition holds. The rows of a block are written in order of precedence.
2. Unsaved changes: when `unsaved > 0` and the state is analyzed, resolved, approved or done, keep `step`, `turn`, `eyebrow`, `title` and `progress` of the base card and then: `primary` = null (kept only when its action is `download`), `secondary` = [], `links` = []. `lines` = ["Save or discard your changes first. Both buttons are in the bar at the bottom of the screen."]; in state done the base lines stay and this line is added last; while `looking` the one line is instead "Your changes are kept. You can save them when the page has been read. Both buttons are in the bar at the bottom of the screen." In state analyzed without `looking` the title becomes "Review the plan". In parsed, analyzing and running `unsaved` is ignored (nothing can be edited there).
3. Counts: singular forms as in 4.4 "Counts".
4. Durations: {mins} of the search and of the run comes from `groups`. While `groups` is null (not read yet) the sentence "This takes {mins}." or "The automatic checks take {mins}." is left out; nothing else changes. {mins} of planning comes from `rowCount` and is always known.

| State | Condition (first match) | Step, turn | Title | Lines | Primary | Secondary |
|---|---|---|---|---|---|---|
| parsed | `viewer.canEdit === false` | 2, other | Waiting for the author to plan the checks | "Your role cannot start planning. The person who uploaded this checklist, a Project admin or a Tenant admin can." | none | |
| parsed | `readiness.ready === false` (also after a failed planning) | 2, other | Claude cannot plan the checks yet | the blocker sentence (below) / "Your rows are saved. Come back when this is fixed." | Check again (reads both endpoints again) | for the three settings blockers: link "Open Vision settings" to `/agent?settings=vision` |
| parsed | `failureReason` set | 2, you | Claude could not plan the checks | the sentence of 2.11 / "Nothing was changed. Your rows are still here." | Try again (opens the plan dialog) | |
| parsed | otherwise | 2, you | Let Claude plan how each row is checked | "We read {N} rows from your file. Claude, an AI model, reads the text of each row and proposes how to check it: automatically, by the AI agent (advice only), or by hand." / "Planning takes {mins}. {findWords.beforeApproval(secondPerson)}" (required: "No check runs until a second person approves the plan. Before that, the page is only opened and read, and only when you ask for it."; not required: "No check runs until the plan is approved. Before that, ...") / only when ready is true: "Claude is connected and allowed to receive checklist text." | Plan the checks with Claude (opens the plan dialog) | |
| analyzing | always | 2, working | Claude is planning the checks | progress "{done} of {total} rows planned" (before the first answer "Starting...") / "This takes {mins}. You can leave this page: the work continues, and the page updates by itself while it is open." / only when `findAfterPlan`: "If this page is still open when the plan is ready, we also look on the page for the elements, as you asked. If you leave, press Find the elements on the page when you come back." / only when `stalled`: "Nothing has moved for 5 minutes, which is longer than usual. You can keep waiting or leave. If it stays like this, ask the person who runs this platform to check the Claude connection." | none | |
| analyzed | `looking` (every viewer) | 3, working | Looking on the page for the elements | progress "{done} of {R} parts done" (before the first answer "Starting...") / "This takes {mins}. It only opens and reads {url}; nothing on the website is changed." / "You can look through the rows meanwhile. A change can be saved when this has finished, and the elements must then be found again." / "You can leave this page. Open it again to continue." | none | fix button when x > 0; look button when y > 0 |
| analyzed | `viewer.canEdit === false` | 3, other | The author is still preparing the plan | "Nothing for you to do yet. This page updates by itself while it is open." | none | |
| analyzed | a > 0 | 3, you | Review the plan, then find the elements | plan line / fix line when x > 0 / look line when y > 0 / "The elements are the buttons, links, images and texts your rows talk about. Next we open {url} in a test browser about {L} times (once for each automatic check, on desktop and on mobile) and look for them. This takes {mins}. It only reads the page; nothing on the website is changed." (without a group count leave out "This takes {mins}.") | Find the elements on the page | fix button when x > 0; look button when y > 0 |
| analyzed | a = 0 | 3, you | Review the plan | plan line / fix line when x > 0 / look line when y > 0 / "No row is checked automatically, so there is nothing to find on the page." | Continue to approval (same request; it completes at once, `checklist_resolve.py:339-341`) | fix button when x > 0; look button when y > 0 |
| resolved (a), first match | `mayApproveNow(viewer)`: `canDecide === true` and (`isAuthor === false` or a second person is not needed) | 4, you | Check the plan and approve it | first line: `isAuthor === false`: "Someone else prepared this plan. No check runs until you approve it."; `isAuthor === true` (only when no second person is needed): "You prepared this plan yourself. Read it through once more: no check runs until you approve it."; unknown author: no such line. / what-to-check line / found lines / only when a second person is needed and `viewer.canEdit !== false`: "Do not change rows yourself: whoever saves a change becomes an author and can no longer approve. Ask the author to make the change." | Approve plan | "Show the {a} automatic checks" when a > 0; fix button when x > 0 |
| resolved (b) | not (a), and `viewer.isAuthor === true` while a second person is needed (D16) | 4, other | Ask a second person to approve | "You prepared this plan, so you cannot approve it yourself. Send this page to someone who did not upload, plan or edit this checklist. They need the Reviewer, Project admin or Tenant admin role." / "Check the plan before you send it." / found lines / "No second person yet? A Tenant admin can add people in Admin." / "This page updates by itself when they approve, while it is open." | Copy link for the second person | fix button when x > 0; look button when y > 0 |
| resolved (c) | not (a) or (b), and `viewer.canDecide === false` | 4, other | Waiting for approval | "Your role cannot approve. Someone with the Reviewer, Project admin or Tenant admin role who did not prepare this plan has to approve it." (not required: "Your role cannot approve. Someone with the Reviewer, Project admin or Tenant admin role has to approve it.") | Copy link for the second person (not required: "Copy link for an approver") | |
| resolved (d) | otherwise (the server sent no `viewer`, or the author is unknown) | 4, you | Check the plan and approve it | what-to-check line / found lines / "The person who approves must not be the one who uploaded, planned or edited this checklist." (only when a second person is needed) | Approve plan | "Show the {a} automatic checks" when a > 0; fix button when x > 0 |
| approved | `viewer.canRun === false` | 5, other | Approved. Waiting for someone to start the checks | "Your role cannot start the checks. The person who uploaded this checklist, a Project admin or a Tenant admin can. This page updates by itself while it is open." | Copy link | |
| approved | otherwise | 5, you | Run the checks | a > 0: "The plan is approved. {a} rows are checked on {url}, on a desktop screen (1280x720) and a mobile screen (390x844). The page is opened about {L} times, two at a time. This takes {mins}." (a = 0: "The plan is approved. No row is checked automatically.") / when b > 0: `agentRunLine(b, agent)` (below) | Run on desktop and mobile | |
| running | always | 5, working | The checks are running | progress "{done} of {total} parts done"; when total > 0, done = total and `agentWaiting` > 0 the label is "All automatic checks finished. Waiting for the AI agent ({n} rows)." (one: "(1 row)"); before the first answer "Starting..." / "The automatic checks take {mins}. Results appear in the Results tab as they finish." / when b > 0: "The AI agent then works on its rows; each can take a few minutes." / "You can leave this page. Open it again to see the results." | none | |
| done | always | 6, done | Results are ready | outcome line (below; left out while `outcomes` is null) / "The file is your original with the two result columns filled in. What was in those columns is replaced." | Download the filled file (a link to `checklistExportUrl`) | |

Lines used above:

- Plan line: "Claude planned {N} rows: {a} automatic checks, {b} AI suggestions (advice only), {c} by hand."
- Fix line: "{x} rows need a fix before they can be checked." (one: "1 row needs a fix before it can be checked.")
- Look line: "{y} more rows are worth a look but need no fix: Claude was not sure, or left them for you. You can leave them as they are." (one: "1 more row is worth a look but needs no fix: Claude was not sure, or left it for you. You can leave it as it is.")
- Fix button: "Review the {x} rows that need a fix" (one: "Review the 1 row that needs a fix"), action `review_fix`.
- Look button: "Show the {y} rows worth a look" (one: "Show the 1 row worth a look"), action `review_look`.
- "Show the {a} automatic checks" (one: "Show the 1 automatic check"), action `show_checks`.
- What-to-check line: "What to check: the {a} automatic checks and the {b} AI tasks. Does each sentence say what the row means? The by-hand rows need no decision." With b = 0: "What to check: the {a} automatic checks. Does ..."; with a = 0: "What to check: the {b} AI tasks. Does ..."; with both 0 the line is left out.
- Found lines (`foundLines(a, u, m)`): a = 0: "No row is checked automatically." Otherwise, in this order: when u = 0 and m = 0: "All {a} automatic checks were found on the page." (a = 1: "The 1 automatic check was found on the page."); when u > 0: "For {u} of the {a} automatic checks the element was not found, or was found more than once."; when m > 0: "The page could not be read for {m} of the {a} automatic checks. They are looked for again when the checks run."
- `agentRunLine(b, agent)`: the AI agent takes only `policy.max_requests_per_minute` rows for one run request (`application/checklist_agent_rows.py:189-191`; 5 by default, `config.py:97`), and none when the server flag is off (`checklist_agent_rows.py:233-234`). Both values are in `GET /vision/policy` (`apps/dashboard/app/generation-types.ts:61, 63`).
  - `agent.enabled === false`: "The AI agent is not switched on for this server, so the {b} AI rows will not be tried." (one: "... so the 1 AI row will not be tried.")
  - `agent.perRun` known and b > perRun: "{b} rows are for the AI agent. It takes {perRun} rows per run, so {b - perRun} will stay Not run yet until you run everything again. Its answer is advice only and never counts as a pass."
  - `agent.perRun` known and b <= perRun: "{b} rows are for the AI agent. Its answer is advice only and never counts as a pass." (one: "1 row is for the AI agent. ...")
  - `agent.perRun` unknown: "{b} rows are for the AI agent. It takes only a few rows per run; the rest stay Not run yet until you run everything again. Its answer is advice only and never counts as a pass."
- Outcome line (state done): a > 0: "{p} of the {a} automatic checks passed." (a = 0: "No row was checked automatically.") then, only the parts that are not zero, in this order: "{f} failed. {e} could not be checked. {w} not run yet. {s} with an AI suggestion (advice only). {h} by hand." Here a = `outcomes.checks`, p = `outcomes.passed`.

Blocker sentences (also used for the same codes as refusals, 3.13):

| Code | Sentence | Fix |
|---|---|---|
| vision_policy_disabled | The AI features are switched off for your organisation. A Tenant admin can switch them on in Agent workspace > Vision Agent > Vision settings. | settings |
| provider_not_claude_cli | Your organisation is set to use another AI than Claude. A Tenant admin can choose Claude in Agent workspace > Vision Agent > Vision settings. | settings |
| dom_transfer_not_accepted | Nobody has allowed sending text to Claude for your organisation yet. A Tenant admin can allow it in Agent workspace > Vision Agent > Vision settings. | settings |
| bridge_offline | Claude is not connected right now. Ask the person who runs this platform to start the Claude connection, then press Check again. | platform |
| bridge_disabled (server only) | Claude is not set up on this server. Ask the person who runs this platform. | platform |
| bridge_tenant_mismatch (server only) | Claude is not available for your organisation. Ask the person who runs this platform. | platform |

Progress bars carry `aria-label` "Analysis progress", "Resolve progress", "Run progress" (`guide.progress.name`).

Card actions the page wires (`GuideAction`):

| Action | What the page does |
|---|---|
| `plan` | open the plan dialog |
| `check_again` | read readiness again |
| `find` | request the search (3.9) |
| `review_fix` | `setFilter({ ...noFilter, attention: true })`, Plan tab, open the first row whose `attentionLevel` is "fix" in the row sheet; while the sheet stays open from this action, Previous and Next walk the rows with level "fix" |
| `review_look` | `setFilter({ ...noFilter, attention: true })`, Plan tab; no sheet is opened |
| `show_checks` | `setFilter({ ...noFilter, rowClass: "check" })`, Plan tab; no sheet is opened |
| `copy_link` | copy `window.location.href` |
| `approve` | open the approve dialog |
| `run` | start the run |
| `download` | is a link |

Watching (hand-over): while `guide.turn` is "other" and the tab is visible, the page reads `GET /checklists/{id}` every 15 s (a pure read, `routes/checklists.py:258-268`). When the state changed it calls `refresh()` and shows the toast `[toasts.movedOn(label)]`: "This checklist moved on: {new badge label}." The timer is cleared on leave.

Coming back (stale state): the server moves analyzed to resolved, and running to done, only inside `GET /resolve` and `GET /results` (`checklist_resolve.py:339-343`, `checklist_execution.py:496-502`). So after the page has loaded the checklist and read that endpoint (as it does today, `page.tsx:64-75`), it compares: when the answer's `checklist_state` differs from the loaded state, the page reloads the checklist and reads the endpoint of the new state once more before it shows the card. No POST is involved. A person who left during the search and comes back therefore lands on step 4, not on "Find the elements on the page".

### 3.5 Plan tab

Owner: fe-plan. Component `PlanTab` (4.5). Shown in analyzed, resolved, approved, running, done.

**Overview** (`PlanOverview`, a Section with `aria-label` "What Claude planned"). Title "What Claude planned" `[planWords.overviewTitle]`, description "{N} rows from your file. Press a number to see only those rows." `[planWords.overviewHint(n)]`. Four cards in a grid (`grid grid-cols-2 gap-3 xl:grid-cols-4`, the pattern of `apps/dashboard/app/runs/_components/run-summary.tsx:20-29`); each is a button with `aria-pressed`; pressing it sets the filter, pressing it again clears it. Card = big number, label, caption:

| Label | Number | Caption | Filter it sets | Accessible name `[planWords.cardName(label, n)]` |
|---|---|---|---|---|
| Automatic check | `counts.check` | Checked by the platform on desktop and on mobile. | rowClass check | Automatic check: {n} rows |
| AI suggestion | `counts.agent` | Advice only. Never counts as a pass. | rowClass agent | AI suggestion: {n} rows |
| By hand | `counts.manual` | Left for a person. Written as "Cần kiểm tay" in your file. | rowClass manual | By hand: {n} rows |
| Needs a look | `counts.attention` | `planWords.attentionCaption(fix, look)` (below) | attention | Needs a look: {n} rows |

With n = 1 the accessible name ends in "1 row". `attentionCaption(x, y)`: x > 0 and y > 0: "{x} must be fixed before they can be checked. {y} are optional: Claude was not sure, or left them for you." / only x: "{x} must be fixed before they can be checked." / only y: "Optional: Claude was not sure, or left them for you. You can leave them as they are." / none: "Nothing needs a look."

Counts use the edited plan for the three classes and the saved plan for "Needs a look" (`planCounts`).

Notices under the cards, each a Notice with `role="status"`, in this order, each only when it applies:

1. Rows Claude failed on (`counts.analysisFailed > 0`), warning: "{n} rows could not be planned by Claude and were set to By hand. Open a row to choose yourself how it is checked." `[planWords.unplanned(n)]`
2. Why so many by hand (`counts.manual > 0`), neutral, `data-testid="by-hand-note"`: `[planWords.byHandNote(c, counts.byReason)]`: "{c} rows are left for a person, because a script cannot judge them: {parts}. You do not need to do anything with them here. In the file you download they are marked "Cần kiểm tay", so you know which rows to check yourself. If you think a row can be checked automatically, open it and change how it is checked." The last sentence is left out when the person may not edit now (`mayEdit` false: a role that cannot edit, or an approver whose rows are locked in state resolved); `byHandNote(c, byReason, mayEdit = true)`. `{parts}` = the reasons with a count above zero, largest first, each "{n} {short reason}" joined with ", ". Short reasons `[manualReasonShort]`: design_comparison "to compare with the design" / needs_account "that need signing in" / not_observable "a script cannot see" / other "with no automatic way to check" / analysis_failed "Claude could not plan" / low_confidence "where Claude was not sure" / agent_task_mutating "with a word the AI agent may not act on" / literal_id_not_in_source "with an id that is not in the file" / params_not_allowed "with a setting the check cannot use" / target_missing "with no element named" / any other code: the code with underscores replaced.
3. Several pages in the file (`pageOptions(rows).length > 1`), warning, `data-testid="pages-note"`: `[planWords.pagesNote(pages, url)]`: "Your file names {n} pages ({list}). Automatic checks and AI suggestions all run on {url}. Rows about another page will not be found there: set them By hand, or make one file for each page and upload it with that page's address." With `mayEdit` false (as above) it ends "...: ask the author to set them By hand, or to upload one file for each page with that page's address."; `pagesNote(pages, url, mayEdit = true)`. `{list}` = the page names joined with ", ", at most 6, then "and {k} more".

**Lock notice** (only when `planLock(...)` is not null): a Notice with the text; the button "Edit the plan" `[planWords.unlock]` only when `lock.canUnlock`:

| Case (first match) | Text | Button |
|---|---|---|
| `viewer.canEdit === false`, state analyzed, resolved, approved or done | Your role cannot change rows. Ask the author if something has to change. | none |
| approved | This plan is approved, so the rows are locked. Changing a row cancels the approval. | Edit the plan |
| done | These rows produced the results, so they are locked. Changing a row starts a new review. | Edit the plan |
| resolved, a second person is needed and the viewer may approve now (`needsSecondPerson(viewer) && mayApproveNow(viewer)`, that is `isAuthor === false && canDecide === true`); never when no second person is needed (D16) | The rows are locked for you. If you save a change you become an author and can no longer approve. | Edit the plan |

**Rows section** (Section `aria-label` "Rows", title "Rows"). Description by state `[planWords.rowsHint(state)]`: analyzed "How each row will be checked. Change the way in the list, or open a row to see and change the details. Rows that need a fix come first." / resolved "What was found on the page is shown for each automatic check. Rows that need a fix come first." / approved, done "The approved plan." / running "The plan that is running. Rows cannot be changed now."

Filters (`RowFilters`, `role="group"` `aria-label="Filter rows"`), in this order:

| Control | Label | Options / behaviour |
|---|---|---|
| search input (`type="search"`) | Search rows | placeholder "Row number, item or words"; `matchesSearch` |
| native select | How it is checked | all "Any way", check "Automatic check", agent "AI suggestion", manual "By hand" |
| native select, only when `pageOptions(rows).length > 1` | Page | "" "All pages", then each page |
| native select | Area | "" "All areas", then each area |
| native select, only when at least one row is By hand | Why by hand | "" "Any reason", then one option per reason that occurs among the By-hand rows of the edited plan, most rows first, `byHandReasonOptions`: value = the reason code, label = its short plain form and the row count, e.g. "where the AI task could ask for more than looking (1)"; a row matches when it is By hand with that `manual_reason` (none counts as "other"); a selected reason that no longer occurs stays listed with (0) |
| checkbox | Needs a look | sets `attention` |
| native select | Order | attention "Needs a look first" (rows that need a fix, then rows worth a look, then the rest), file "As in the file" |
| text | | "Showing {x} of {y} rows", in its own element, `data-testid="rows-shown"`, `aria-live="polite"` |
| ghost button, only when a filter or search is set (also the reason) | Clear filters | back to `noFilter` with the current order |

The ticked rows are cleared when the reason changes, like on every other filter.

`noFilter.order` is "attention". The list shown is `visibleRows(rows, drafts, filter)`. The order looks at the SAVED plan only, so a row never moves while it is being edited.

**Bulk bar** (`BulkBar`, between the filters and the table, outside the table, only when rows are editable):

- Checkbox "Select all {n} rows shown" `[planWords.selectAll(n)]` (checked, mixed or empty; mixed draws a dash, through the local `TriCheckbox`, not a tick).
- With nothing selected: hint "Tick rows to change several at once." `[planWords.bulkHint]`
- With a selection: "{n} rows selected" (one: "1 row selected"); native select "Change to" with manual "By hand" and agent "AI suggestion"; for By hand a native select "Reason" with the four reasons of 2.7 (`manualReasonOptions`); button "Apply to {n} rows" (one: "Apply to 1 row"); ghost buttons "Undo changes in these rows" (only when a selected row has an unsaved change) and "Clear selection".
- Under the "Change to" select, a hint: for AI suggestion "The task is filled in from the What to check text of each row. You can change it in the row. Advice only; it never counts as a pass." `[planWords.bulkAgentHint]`; always "To make a row an automatic check, open the row: it needs its own element." `[planWords.bulkCheckHint]`
- Apply only creates unsaved changes (`bulkSetManual`, `bulkSetAgent`); nothing is sent. Toast `toast.message(toasts.bulkApplied(n, label), toastPlace)`: "{n} rows changed to {By hand | AI suggestion}. Not saved yet." Rows skipped by `bulkSetAgent` are listed in a Notice (`role="status"`): "{n} rows were left as they are: rows {list}. Their tasks can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). Keep them By hand, or open a row and reword its task." (one row: "1 row was left as it is: row {n}. Its task can be read as asking the AI agent to do more than look (...). Keep it By hand, or open the row and reword its task.") `[planWords.bulkSkipped(rowNos)]`
- The selection lives in the page (`ChecklistReviewPage`, passed to `PlanTab` as `selected` / `onSelectedChange`), so it survives a visit to the Results tab and back. It is cleared when the filter changes, after a successful save, and after a discard (the Discard button and the leave dialog), and at no other time. In particular, taking back one's own edit (the unsaved count dropping to zero) keeps the ticks.

**Table** (`ReviewTable`, DataTable with `stacked`), caption "Rows of the checklist and how each will be checked" (kept). Columns:

| Header `[planWords.columns]` | Cell |
|---|---|
| (no header text; `header: "Select"`, visually hidden) | only when editable: Checkbox, `aria-label` "Select row {n}" |
| Row | row number |
| Item | item (bold, truncated), under it "page / area" in muted text |
| What to check | the row's content, two-line clamp, full text in `title` |
| How it is checked | editable: the native select (values check / agent / manual, labels of 2.3), `aria-label` "How row {n} is checked", and a tag "Not saved" (`data-testid="row-unsaved-{n}"`, StatusBadge tone warning) when the row has an unsaved change. Not editable: the label as text. Under both: `planSentence(plan)` in muted text, two-line clamp, `data-testid="row-sentence-{n}"`. |
| On the page | `rowResolveTag` as a StatusBadge, then one StatusBadge per `attentionItems` entry whose kind is not a page result (tone warning for level fix, neutral for level look) |
| Details | Button "Open", `aria-label` "Open row {n}" |

Empty result of the filters (kept): "No rows match" / "Change or clear the filters to see rows again."

Below 640 px each row is a block (DataTable `stacked`): every cell on its own line under a small label with the column header; the select is full width; the page never scrolls sideways.

**File preview** (`FilePreview`, states parsed and analyzing, no tabs): Section `aria-label` "Rows read from your file", title "Rows read from your file" `[planWords.previewTitle]`, description parsed "{N} rows. This is the text Claude will read to plan the checks. Nothing is planned yet." / analyzing "{N} rows. Claude is working on them. The plan appears here when it is ready." `[planWords.previewHint(state, n)]`. Plain table (DataTable `stacked`), caption "Rows read from your file", columns Row | Page / Area | Item | What to check | Text on the page. First 10 rows, then a button "Show all {N} rows" / "Show fewer" `[planWords.showAll(n)]`, `[planWords.showFewer]`. No filters, no badges, no Open buttons. This table is exempt from the all-rows rule (nothing is edited here).

### 3.6 Row sheet

Owner: fe-plan. Component `RowSheet` (4.5), a `Sheet` (`w-full sm:max-w-lg`). Opened from the table, from a card action, from the unsaved bar and from "See the plan" in Results (it does not switch tabs: the sheet opens over the Results tab and closing it returns to the same row and filter).

- Title "Row {n}" (kept; the specs find the dialog by it). Description: "{page} / {area} · {i} of {x} in this list" `[sheetWords.position(i, x)]`; without a position only "{page} / {area}".
- Block "From your file" `[sheetWords.fromFile]`: Item, What to check, Text on the page (each "-" when empty), and one line: `plan_source` "human" "Changed by a person" / otherwise, for a row Claude failed to plan (`manual_reason` analysis_failed; the server sends confidence 0), "Claude could not plan this row", otherwise "Proposed by Claude ({pct}% sure)" `[sheetWords.source(row, plan)]`. The raw account id (`row-sheet.tsx:72`) is no longer shown.
- The sentence `planSentence(plan)` in a neutral Notice.
- Block "What we found on the page" `[sheetWords.found]`, only for an automatic check, placed BEFORE the editor:
  - no `row.resolve`: "We have not looked on the page yet." `[sheetWords.notLooked]`
  - else per screen a box `data-testid="matched-desktop"` / `"matched-mobile"`: the tag of 2.8 as a StatusBadge, the sentence `foundSentence(entry, viewport)`, and a `Disclosure` (variant plain) "Technical details" `[sheetWords.technical]` with Tag and HTML (the excerpt as text in a `<code>`, cut to 200 characters with `clip`).
  - when the row has an unsaved change: "This shows what was found before your change. Save, then find the elements again." `[sheetWords.foundStale]`
- Block "How this row is checked" `[sheetWords.how]` (the editor):
  - select "How is this row checked?" with the three class labels.
  - Automatic check:
    - select "What must be true?" first option "Choose...", then the ten kind names of 2.4. Changing it calls `withKind`.
    - for kinds that need an element: fieldset "How do we find it on the page?" with help "Choose one way. The words must match the page exactly, including capital letters and accents." `[sheetWords.findHelp]`; select "Find it by" (2.5; first option "Choose how to find it" only while no way is chosen); only the inputs of the chosen way (`maxLength` 40 for the free kind of element, 200 for the rest; a text setting also takes at most 200 characters); up to two suggestion buttons from the row, `Use "{label cell}"` and `Use "{item cell}"` (each cut to 40 characters, hidden when the cell is empty), which fill the main field; a live line (`aria-live="polite"`) "We will look for: {targetPhrase}" or "We will look for: (nothing described yet)" `[sheetWords.lookFor(phrase)]`; when other ways are also stored: "Other descriptions are also stored ({list}). Only the first one is used." (never lists the way chosen in "Find it by": `unusedWays(target, way)`) with a button "Remove the unused ones" `[sheetWords.unusedWays(list)]`, `[sheetWords.removeUnused]`. Under the free "Other kind" input the hint `[sheetWords.otherKindHint]`: "A technical role name such as combobox or radio. Ask a developer if you are not sure."
    - for page-level kinds (seo_meta, url_slug, network_state), instead of the fieldset: "This check looks at the whole page, so there is no element to find." `[sheetWords.pageLevel]`
    - fieldset "Settings for this check": every field of the chosen kind from `checkKindSpec` (2.6), empty when the plan lacks it; hint under each field. Yes/No and choices are native selects with a first option "Not set". Numbers keep a local text value so the field can be cleared. A choice field whose stored value is not among its choices lists that value as one more option with its own text, so nothing stored is lost. For `network_state.url_pattern` the choices are the addresses in `row.resolve.desktop.requests` when there are any, otherwise the field is a text input. No fields: "This check needs no settings." `[sheetWords.noSettings]`
  - AI suggestion: textarea "What should the AI agent try?" (`maxLength` 500), hint "One or two sentences. Anything that sends a form, signs in, pays, deletes or downloads has to stay By hand. The agent looks and clicks; only on a project marked as a test environment its owner controls may it also fill in and send forms." `[sheetWords.taskHint]` (that project setting is "This is a test environment I own", `apps/dashboard/app/generation-dashboard.tsx:159-160`)
  - By hand: select "Why is this checked by hand?" (the four reasons; a platform reason already stored is listed first).
  - the gap of `planGap(plan, row)` in red (`role="status"`).
  - when not editable, one line from `editOffReason(...)`: running "You cannot change rows while the checks are running." / role "Your role cannot change rows." / locked "The rows are locked. Close this row and press Edit the plan to change it." / no plan "Not planned yet. Let Claude plan the checks first." Nothing is shown while a save is in flight.
  - every control has `aria-label` "{visible label}, row {n}".
- Footer, sticky at the bottom of the sheet: "Previous" (`aria-label` "Previous row") | "Next" (`aria-label` "Next row"), both disabled at the ends and both keeping focus; when the row has an unsaved change "Not saved yet." `[sheetWords.unsaved]`; when anything is unsaved, the button "Save all changes ({n})" `[sheetWords.saveAll(n)]` (the same save as the bar; disabled while `saveBlocked` is set, with that text as its `title` and shown next to it: the first gap while a row is incomplete, or the sentence of 3.7 while the search runs). Previous and Next never save and never discard.

Gap sentences (`planGap`): "Choose what must be true." / "Say how to find the element on the page." / "Choose the kind of element and type the words on it." / "Fill in: {field label}." / "{field label} must be a whole number from {min} to {max}." / "This id is not written in this row of your file, so it would be refused." / "Write what the AI agent should try." / `The task contains "{word}", which can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). The agent may only look and read. Start the task with a looking verb such as Check, and if the word is the name of a button or link, write the name in double quotes, for example: Check that the "Đăng Ký" button is shown. Or keep this row By hand.` ({word} = `mutatingWordIn(task)`, rule 2) / "Choose why this row is checked by hand."

Found sentences (`foundSentence`, prefix "Desktop: " or "Mobile: "):

| Entry | Sentence after the prefix |
|---|---|
| none | not looked for yet. |
| count 1, tag page | read the page "{name}". |
| count 1, tag carousel | found the slider. |
| count 1, tag network | found the data request. |
| count 1, name present | found 1 {link, button, image, heading, text box, drop-down list, element}: "{name, cut to 80}". |
| count 1, no name | found 1 {kind}. |
| count 0, tag network, requests listed | choose which data request to delay or block, under Settings for this check. |
| count 0, tag network, no request | the page made no data request that could be seen. |
| count 0 | nothing on the page matches. Check the words for typing mistakes, capital letters and extra spaces; they must match exactly. |
| count 2 or more | {n} elements match, so the check cannot tell which one you mean. Find it in a more specific way. |
| resolve_missing | the page could not be read this time (it took too long or the browser stopped). You do not need to change this row: the check looks for the element again when it runs. Looking again before approval is only possible after a row of the plan was changed and saved. |
| source_rejected | this check is not complete. Fill in its settings below. |
| kind_not_supported (legacy data only) | there is no automatic check for this yet. The row is marked as to be checked by hand. |
| not_applicable | not checked. Hover needs a mouse. |

Tag words: a link, button button, img image, h1 to h6 heading, input and textarea text box, select drop-down list, anything else element.

### 3.7 Unsaved bar

Owner: fe-page. Component `UnsavedBar` (4.6). Rendered only while `changedRows(rows, drafts)` is not empty, as the last child of the page column with `sticky bottom-4 z-10`; region `aria-label` "Unsaved changes". It is the only place on the page with the words "unsaved change" and the only button named "Save changes (n)". Toasts appear at the top centre (`toastPlace`), so they never cover it.

- Count: "1 unsaved change" / "{n} unsaved changes" `[barWords.count(n)]`.
- Consequence line `saveConsequence(state, looking)`:
  - while the search runs (`looking`): "The page is being read for the plan as it was. You can save when that has finished; the elements must then be found again."
  - analyzed: none
  - resolved: "After saving, the elements must be found on the page again before anyone can approve."
  - approved: "Saving cancels the approval. The elements must be found again and a second person must approve again." (second person not required, D16: "... must be found again and the plan must be approved again."; `saveConsequence(state, looking, secondPerson)`)
  - done: "Saving cancels the approval. The results and the filled file are hidden until the changed plan has been approved and run."
- Only when a second person is needed (D16) and the viewer may approve now (`losesApproval(viewer)`), in any state: "If you save, you become an author of this plan and can no longer approve it." `[barWords.becomesAuthor]`
- For each changed row with a gap: "Row {n}: {gap}" and a link-style button "Fix row {n}" that opens the row sheet.
- Buttons: "Discard changes" (outline) | "Save changes ({n})" (primary). Save is disabled while a gap exists and while the search runs (prop `blocked`). Reason for the second: a save changes the plan, the running search is for the old plan, its queued runs are not cancelled by the server (`application/checklist_analysis.py:283-298` cancels nothing) and a second search would then open the website while the first still does. The drafts are kept; when the search has finished the button is enabled again.
- Discard: `ConfirmDialog` (destructive), title "Discard your changes?", text "{n} rows go back to how they were saved." (one: "1 row goes back to how it was saved."), confirm "Discard changes". Then `setDrafts({})`.
- Save: `saveWarning(state, viewer)`; null saves at once; otherwise a `ConfirmDialog` (tone default) first:

| Case (first match wins) | Title | Text | Confirm |
|---|---|---|---|
| second person needed and the viewer may approve now (`losesApproval(viewer)`: `isAuthor === false && canDecide === true`), any state; never when no second person is needed (D16) | Save and give up approving? | If you save, you become an author of this plan, and an author cannot approve it. Someone else will have to approve. To keep your right to approve, cancel and ask the author to make the change. | Save anyway |
| approved | Save and cancel the approval? | This plan is approved. If you save this change the approval is cancelled: the elements must be found again and a second person must approve again before the checks run. (not required: "... must be found again and the plan must be approved again before the checks run.") | Save and cancel the approval |
| done | Save and start a new review? | The results on this page belong to the approved plan. If you save this change the plan goes back to review: the results and the filled file are hidden until the changed plan has been approved and run. | Save and start a new review |
| otherwise | (no dialog) | | |

- Leaving: a `beforeunload` listener while there are unsaved changes (reload, close, typed address), and a capture-phase click listener on `document` that stops a click on a link of the app that leaves this page (`leavesPage` in `checklist-leave.ts`: same origin, other path, not a new tab, not a download, not `/api/`) and opens a ConfirmDialog: title "Leave without saving?" `[barWords.leaveTitle]`, text "{n} rows go back to how they were saved." (one: "1 row goes back to how it was saved.") `[barWords.leaveText(n)]`, confirm "Leave without saving" `[barWords.leaveConfirm]`, Cancel. Confirm drops the drafts and goes to the link. NOT covered: the browser Back button (open item, see 8.3).

### 3.8 Plan dialog (the per-request acknowledgement, with the D3 box)

Owner: fe-page. Component `PlanDialog` (4.6), built on `components/ui/dialog` with the behaviour of `ConfirmDialog` (Cancel focused first, Escape and outside click ignored while busy, spinner on the pressed button). Opened by the card buttons "Plan the checks with Claude" and "Try again".

- Title: "Send your checklist text to Claude?" `[planDialogWords.title]`
- Text `[planDialogWords.text(n, model, mins, secondPerson)]`: "To plan the checks, the text of {N} rows is sent to Claude ({model}), an AI model by Anthropic. Sent: the Page, Area, Item, What to check and Text on the page columns. Not sent: other columns, the result columns, the file name and the page address. Planning takes {mins}. No check runs until a second person approves the plan. Before that, the page is only opened and read, and only when you ask for it." (the last two sentences are `findWords.beforeApproval(secondPerson)`; not required, D16: "No check runs until the plan is approved. Before that, the page is only opened and read, and only when you ask for it.")
- Only when the prop `becomesAuthor` is true (a second person is needed and the viewer may approve now: `losesApproval(viewer)`), a warning Notice `[planDialogWords.becomesAuthor]`: "If you start planning, you become an author of this plan and can no longer approve it." (Every person who requests planning is an author, `application/checklist_execution.py:684`.)
- D3 box, a `HintedCheckbox` (as in 3.2 item 10), unticked every time the dialog opens: `[findWords.box]` "When the plan is ready, also open the page and look for the buttons, links and texts the checks need". Hint (a sibling `Hint`, as in 3.2 item 10) `[findWords.boxHint(target)]`: the text of 3.2 item 11.
- Buttons: "Cancel" | "Send and plan the checks" `[planDialogWords.confirm]`.

On confirm: `const answer = await requestAnalysis(apiUrl, id)`. On success: when the box is ticked `rememberFindAfterPlan(id, answer.requested_by)`, else `clearFindAfterPlan(id)`; toast "Sent to Claude. Planning has started." `[toasts.planStarted]`. On refusal: `clearFindAfterPlan(id)` and the alert of 3.13. The tick is never written before the request has succeeded.

### 3.9 Finding the elements (D3, exact rule)

The read-only search is `POST /resolve` (`application/checklist_resolve.py:186-218`). It starts in exactly two ways:

1. The person presses "Find the elements on the page" (or "Continue to approval") in the card.
2. By itself, when ALL of these hold:
   - the person ticked the D3 box for THIS planning request (in the plan dialog or in the upload dialog), so that `hasFindAfterPlan(id, requestedBy)` is true, where `requestedBy` is the `requested_by` of the `GET /analysis` answer that reported the end of planning. The stored tick holds the time and the requester; it does not count when it is older than 30 minutes or when planning was requested by someone else (4.2);
   - this page is open and its poll tick sees `GET /analysis` report that the checklist left `analyzing`, and the reloaded checklist is in `analyzed`;
   - there is no unsaved change;
   - `viewer.canEdit` is not false.
   The page then calls `clearFindAfterPlan(id)` and requests the search once, with the toast `toasts.findAuto`.

Never otherwise:

- On the first load of the page in any state other than `analyzing` the page calls `clearFindAfterPlan(id)` and starts nothing.
- On the first load in `analyzing` the tick is kept only when `hasFindAfterPlan(id, analysis.requested_by)` is true for the first `GET /analysis` answer; otherwise the page calls `clearFindAfterPlan(id)`. This covers the tab that was restored later, after planning failed unseen and someone else planned again without the box.
- After a save nothing starts. The card shows the button again.
- When planning ends in `parsed` (it failed) the page calls `clearFindAfterPlan(id)`.
- A 404 on the automatic request (role without the permission) is not shown as "Not available"; nothing is shown and the card keeps its button. Any other refusal goes to the alert.

While the search runs (`looking`): badge "Looking on the page", the card of 3.4, `actionsFor({ looking: true }).resolve` is false. Rows can still be changed in the table and the sheet; the changes stay unsaved changes, and Save is disabled until the search has finished (3.7). Toast when requested by hand: "Looking on the page for the elements." `[toasts.findStarted]`

Coming back: see 3.4 "Coming back (stale state)". A page opened in `analyzed` whose `GET /resolve` answers `checklist_state: "resolved"` reloads and shows step 4; it sends no POST.

Bug fixed here (`page.tsx:158-165, 104-108`): `save()` also sets `resolving` to false, and the poll sets it to false when `GET /resolve` answers `state: "none"`, so a save made from another tab during the search no longer leaves a progress bar that never ends.

Known limit, stated on screen: the search cannot be repeated for the same plan (runs are keyed by the plan, `checklist_resolve.py:196-199, 264-266`). When the page could not be read, the row says so and says that the check looks again when it runs (3.6).

### 3.10 Approve dialog

Owner: fe-page. Component `ApproveDialog` (4.6), built on `components/ui/dialog` with the `ConfirmDialog` behaviour. Cancel is focused with `preventScroll`, so a dialog with listed rows opens at its top (title, question and counts in view). Every dialog and the row sheet of the checklist pages give focus back, when they close, to the element that had it before (`useFocusReturn` in `checklist-focus.ts`), or to the page heading when that element is gone.

- Title "Approve this plan?" (kept). Description `[approveWords.description(url)]`: "After you approve, the checks may run on {url}."
- Lines (`approvalLines(summary, minutes, agent)`), a list with `data-testid="approve-lines"`; a line whose count is 0 is left out, except line 1:
  1. "{a} rows are checked automatically, on desktop and on mobile ({mins})." (one: "1 row is checked automatically, on desktop and on mobile ({mins})."; without a group count leave out the bracket; a = 0: "No row is checked automatically.")
  2. `agentRunLine(b, agent)` (3.4)
  3. "{c} rows stay with a person and are marked as to be checked by hand." (one: "1 row stays with a person and is marked as to be checked by hand.")
  4. only when `summary.byHand > 0` (legacy data; the current server has a check for every kind): "{h} of the automatic rows have no automatic check yet; they are also marked as to be checked by hand."
- When the prop `unmatched` is not empty, a warning Notice (`data-testid="approve-unmatched"`) with up to two groups and one box:
  - Group "not found" (items of kind `not_found`, `data-testid="approve-not-found"`): heading "{u} rows were not found on the page, or were found more than once" (one: "1 row was not found on the page, or was found more than once") `[approveWords.notFoundHeading(u)]`; one line per row "Row {n}: {tag of 2.8}" (`approveWords.unmatchedRow(n, label)`; with an empty label only "Row {n}") with a link-style button "See row {n}" (closes the dialog, opens the row sheet); text `[approveWords.notFoundText(mayEdit, secondPerson)]`: when a second person is needed (D16): "If they run now, these rows will most likely end as Could not check. The author can fix them first." and, only when `mayEdit`, " If you fix them yourself, you can no longer approve."; when a second person is not needed the reader may be the author, so the second sentence is "You can cancel and fix them first." (`mayEdit`) or "Someone who can edit the plan can fix them first."
  - Group "not read" (items of kind `not_read`, `data-testid="approve-not-read"`): heading "The page could not be read for {m} rows" (one: "The page could not be read for 1 row") `[approveWords.notReadHeading(m)]`; one line per row "Row {n}" with "See row {n}"; text `[approveWords.notReadText]`: "These rows were not looked at when we searched. When the checks run they are looked for again and checked normally." (The scoring run counts the element again by itself, `application/checklist_renderer.py:292-295`.)
  - One `CheckboxField` for both groups: "Run these {t} rows anyway" (t = all listed rows; one: "Run this row anyway") `[approveWords.accept(t)]`. The approve buttons are disabled until it is ticked. The box is unticked every time the dialog opens and every time the list of row numbers changes.
- When the prop `listChanged` is true: "The rows changed while this was open. Check the list again." `[approveWords.listChanged]`
- Only when `canRun`: "Approve and run the checks starts them now on {url}." `[approveWords.runNote(url)]`
- Last line, muted: "If anyone edits a row afterwards, this approval is cancelled." `[approveWords.footnote]`
- Buttons: `canRun`: "Cancel" | "Approve only" (outline) | "Approve and run the checks" (primary). Otherwise: "Cancel" | "Approve plan" (primary).

The list: the page keeps `unmatchedNos: number[] | null`. While it is null the dialog shows `unmatchedItems(rows, summary.unmatched)`; otherwise `unmatchedItems(rows, unmatchedNos)`. It is reset to null when the dialog closes.

Requests: the first `POST /decision` carries `accept_unresolved` = every listed row number when the box is ticked (today the first request never does, `page.tsx:172-176`). "Approve and run the checks": after a successful decision, `startChecklistRuns(apiUrl, id, {})`, switch to the Results tab. If the run request is refused the checklist is approved and the card shows step 5 with the alert. Toasts: "Plan approved." `[toasts.approved]` / "Plan approved. The checks are running." `[toasts.approvedAndRunning]`.

Fallbacks (the server checks first for numbers it does not hold, then for held rows that were not accepted, `application/checklist_execution.py:323-330`; both answers carry `row_nos`, `api/v1/routes/checklist_runs.py:106-113`):

- 409 `unresolved_rows`: `detail.row_nos` holds only the rows that were NOT accepted in that request, not the server's whole list. The dialog stays open; the page reloads the rows and sets `unmatchedNos = unionRows(sent, detail.row_nos)` (the numbers just sent plus the ones reported; `sent` is empty when the box was not shown). That union is the server's full list, because the first check passed. `listChanged` becomes true and the box is unticked. The next request carries the whole union and succeeds.
- 422 `accept_unresolved_invalid`: `detail.row_nos` holds numbers the server does not treat as not found. The dialog stays open; `unmatchedNos = withoutRows(current list, detail.row_nos)`; `listChanged` true; box unticked. When that leaves the list empty the Notice and the box disappear and the buttons are enabled.
- Any other refusal closes the dialog and shows the alert of 3.13. The alert button "Approve and keep these rows" (`page.tsx:214`) is removed.

The two fallbacks end after at most three requests: after a 422 every number left is held by the server; after a 409 the list is the server's full list.

Added 2026-12-02: while rows are listed and the box is unticked, the approve buttons are disabled and a line under the box says why `[approveWords.blocked(t)]`: "Tick the box to approve with these rows, or cancel and fix them first." (one row: "Tick the box to approve with this row, or cancel and fix it first."), `role="status"`, `data-testid="approve-blocked"`.


### 3.11 Results tab

Owner: fe-results. Component `ResultsTab` (4.7).

- Whenever the state is not running or done (whatever `results` still holds in memory): only an EmptyState. With `earlierHidden` false: title "No results yet" `[resultWords.emptyTitle]`, text "Results appear here after a second person approves the plan and the checks run." `[resultWords.emptyText(secondPerson)]` (not required, D16: "Results appear here after the plan is approved and the checks run."). With `earlierHidden` true (the page passes `resultsHidden(checklist)`, 4.4): title "Results are hidden" `[resultWords.hiddenTitle]`, text "The earlier results belong to the plan as it was before it changed. New results appear here when the changed plan has been approved and run." `[resultWords.hiddenText]`
- In running or done with `results` still null: nothing but the Section header (the first read is on its way).
- Section `aria-label` "Results", title "Results", description `[resultWords.description]`: "Each row is checked on a desktop screen (1280x720) and a mobile screen (390x844). A row passes only when its check ran and found what the plan describes. Press See the plan in a row to read exactly what was checked."
- When `results.plan_current` is false: Alert, title "These results are for an earlier plan" (kept), text "Rows were edited after these checks ran. Approve and run the changed plan to get new results and a new file." `[resultWords.earlierPlan]`
- Verdict (`verdict(counts)`, `data-testid="results-verdict"`). Headline and tone, first match; a = `counts.checks`:
  - any failed: "{f} of the {a} automatic checks failed." (danger)
  - any could not be checked: "No automatic check failed, but {e} rows could not be checked." (warning; one: "1 row could not be checked")
  - any not run: "No automatic check failed so far. {w} rows have not run yet." (warning; one: "1 row has not run yet")
  - a > 0: "None of the {a} automatic checks failed." (one: "The 1 automatic check did not fail."); tone success when there is no by-hand row and no AI row, otherwise neutral
  - a = 0: "No row was checked automatically." (neutral)
  Second line: every outcome that is not zero, in the order of `rowOutcome`, joined with " · ": "{f} failed", "{e} could not be checked", "{w} not run yet", "{p} passed", "{s} with an AI suggestion (advice only, never a pass)", "{h} by hand", "{n} do not apply". The numbers of this line always add up to the number of rows.
- Small line, `data-testid="passed-count"`: "{pass} of the {total} results of automatic checks passed (each check has two results, desktop and mobile)." (total 1: "1 result") `[resultWords.cellLine(counts.automaticPass, counts.automatic)]`. `automatic` counts only the results of rows of class check whose status is pass, fail, error or not run; by-hand, AI suggestion and does-not-apply results are not in it.
- Notice when cells carry code `rate_limited`: "{n} rows were not sent to the AI agent yet, because it takes only a few rows per run. Run everything again sends the next ones; that also repeats every automatic check on {url}." `[resultWords.agentWaiting(n, url)]`
- Count buttons: a list with `aria-label` "Result counts"; first "Failed or could not check: {rows}" (sets the filter `problems`), then one button per status with a count above zero, text "{label}: {count}" (results per screen). Each has `aria-pressed`; pressing the active one goes back to All rows. Line above: "Results by screen. Press one to show only those rows." `[resultWords.countsHint]`
- Filter select "Show" (kept label): all "All rows", problems "Failed or could not check", then the seven status labels. The tab sets the filter to `defaultResultFilter(rows)` (problems when any row failed or could not be checked, otherwise all) at two moments: when results first arrive, and when the state goes from running to done. It does so only while the person has not chosen a filter by hand (a `touched` flag, set by the select and the count buttons, cleared when `results.approval_id` changes). It never changes the filter on an ordinary poll.
- Actions, only in state done with `plan_current` and `canRun`, from `retryPlan(results)` (4.4):
  - `retryable > 0`: button "Retry the checks that did not finish" `[resultWords.retry]`; sends `{ only_failed_batches: true }`. Under it, `data-testid="retry-line"`, `[resultWords.retryLine(plan, url)]`: when `repeated > retryable`: "This repeats {repeated} results on {url}: the {retryable} that did not finish and the ones that ran together with them. All of them are replaced by the new results."; otherwise "This repeats the {retryable} results that did not finish, on {url}." (one: "This repeats the 1 result that did not finish, on {url}.")
  - `notFound > 0`, added: "{n} of them did not finish because the element was not found. Running again will most likely end the same way; fix the row instead." `[resultWords.retryNotFound(n)]`
  - `cannotRetry > 0`: "{n} results need a setting and cannot be retried. Open the row and complete it." `[resultWords.cannotRetry(n)]`
  - `retryable = 0` and `cannotRetry = 0`: "Every check finished, so there is nothing to retry. A failed check is a real result: fix the page, then run everything again." `[resultWords.nothingToRetry]`
  - "Run everything again", behind a `ConfirmDialog` (tone default): title "Run all checks again?", text `[resultWords.runAgainText(url, loads, minutes)]`: "The current results are replaced by new ones for the same approved plan. Every automatic check is repeated on {url}: the page is opened about {L} times ({mins}). The AI agent gets the rows it has not tried yet." (without minutes leave out the bracket), confirm "Run everything again". Sends `{}` (accepted from done, `checklist_execution.py:401-404`).
- Matrix (DataTable with `stacked`), caption "Result of every row on desktop and mobile" (kept). Columns Row | Item | Desktop (1280x720) | Mobile (390x844).
  - Item cell: item (bold), content (two-line clamp), "Checked: {planSentence}" `[resultWords.checked(sentence)]` only while `plan_current`, and a link-style button "See the plan" with `aria-label` "See the plan of row {n}".
  - Result cell (`data-status` kept): StatusBadge with the label; for an AI suggestion the line "Advice only. Not counted as a pass." `[resultWords.advisory]` and the agent note; the sentence of 2.10; the run's own message prefixed "What the check reported: " `[resultWords.reported]`; the screenshot; links "Run details" (`aria-label` "Run details of row {n} on {viewport}") and "What the AI agent did" (`aria-label` "What the AI agent did for row {n}").
  - Screenshot: the thumbnail keeps its `alt` "Screenshot of row {n} on {viewport}" and becomes a button, `aria-label` "Enlarge screenshot of row {n} on {viewport}", that opens a Dialog (`sm:max-w-4xl`): title "Row {n} on desktop (1280x720): {status label}" or "Row {n} on mobile (390x844): {status label}", the image (`alt` "Large screenshot of row {n} on {viewport}", `max-h-[75svh] w-auto max-w-full`, shown whole, never larger than its real size, no scrolling box; the header has `pr-8` so the title never reaches the close button), the cell's sentence, a link "Open in a new tab". If the image fails the plain link "Download screenshot" stays.
  - A `Disclosure` (variant plain) under the count buttons, "What do these words mean?" `[resultWords.legendTitle]`, lists each status label with its hint (2.9). Hover-only hints are no longer the only place.
  - Empty filter (kept): "No rows to show" / "No result matches this filter."
- While running the progress is in the card (3.4); the tab shows what has arrived and no action button.

### 3.12 Toasts

All through `toast` from `sonner`, always with the second argument `toastPlace` (`{ position: "top-center" }`; `toastLong` adds `duration: 10000`), so that no toast covers the unsaved bar or a sheet footer. Texts in `toasts` unless another table is named:

| When | Text |
|---|---|
| planning requested | Sent to Claude. Planning has started. |
| search requested by hand | Looking on the page for the elements. |
| search started by the D3 tick | The plan is ready. Looking on the page for the elements, as you asked. |
| saved | Saved {n} rows. (one: Saved 1 row.) In a state other than analyzed before the save, add: " The elements must be found on the page again." |
| approved | Plan approved. |
| approved and run | Plan approved. The checks are running. |
| run started | The checks have started. |
| retry started | Retrying the checks that did not finish. |
| link copied | `linkCopied(needSecond, state)`: in state approved "Link copied. Send it to someone who may start the checks."; otherwise "Link copied. Send it to the second person." (not required: "Link copied. Send it to someone who may approve.") |
| copy failed (`toast.error`) | Copy failed. Copy the address from the browser bar instead. |
| watched checklist changed | This checklist moved on: {badge label}. |
| bulk applied | {n} rows changed to {label}. Not saved yet. (one: 1 row changed to {label}. Not saved yet.) n is the number of rows whose draft really changed (`bulkChangedCount`); with 0 there is no toast. |
| approved (Approve and run) | "Plan approved." comes right after the decision succeeds (toast id `checklist-approved`); when the run then starts it is replaced by "Plan approved. The checks are running."; when the run is refused the alert and an error toast follow and "Plan approved." stays. |
| rows skipped at upload (`uploadWords.skippedRows`, `toastLong`) | Read {read} of {total} rows of the sheet. Rows with both result cells empty, such as headings, were skipped. |
| planning not started after create (`uploadWords.planNotStarted`, `toastLong`) | The checklist was created, but planning did not start. Press Plan the checks with Claude on the next page to try again. |

### 3.13 Refusals on the checklist page

One Alert (`variant="destructive"`, `role="alert"`, `data-testid="checklist-notice"`) under the card, from `reviewErrorView(error, { action })`. Because the alert sits at the top and the person may be far below, a refusal of something they pressed (`action` true, including the approve refusals that close the dialog) is also shown as `toast.error(title, { ...toastPlace, description: message })`, with a toast button "Fix row {n}" when the refusal names a row. Read failures (`action` false) make no toast. `AlertTitle` gets `className="line-clamp-none"` (`components/ui/alert.tsx` cuts titles to one line).

| Refusal | Title | Message | Button |
|---|---|---|---|
| 409 reviewer_is_author | You cannot approve your own checklist | A second person has to approve it: someone who did not upload, plan or edit this checklist. Send them this page. | none in the alert. The page remembers the refusal for this visit (`viewerOf(checklist, true)`), so the card switches to "Ask a second person to approve" with "Copy link for the second person". The refusal also proves the server requires a second person, so `viewerOf(checklist, true)` sets `secondPersonRequired: true` even if the page was loaded in the default mode. |
| 409 plan_changed | The plan changed while you were looking | Someone edited a row after this page was loaded. Reload to see the current plan, then decide again. | Reload |
| 409 resolve_stale | The elements must be found again | The plan changed after the page was read. Reload, then press Find the elements on the page. | Reload |
| 409 checklist_running | The checks are still running | Wait until they finish, then try again. | |
| 409 no_results | No results yet | There are no results for this plan yet. Approve the plan and run the checks first. | |
| 409 source_deleted | The original file is gone | The uploaded file was deleted or changed, so it cannot be filled in. Upload it again as a new checklist. | |
| 409 not_analyzed | Not planned yet | Let Claude plan the checks first. | |
| 409 invalid_transition | This step is not possible right now | The checklist moved on while this page was open. Reload to see where it is. | Reload |
| 409 no_failed_batches | Nothing to retry | Every check finished, or the ones that did not need a setting first. There is nothing to run again. | |
| 409 source_rejected | A check could not be built | One of the automatic checks could not be built from its settings. Open the rows marked A setting is missing, complete them and save. | |
| 409 target_origin_not_allowed | This website is no longer allowed | This project is not allowed to test this website any more. A Project admin can allow it again in Agent workspace > Vision Agent > Project settings > Allowed origins. | link Open project settings (`/agent?settings=project`) |
| 409 unresolved_rows (outside the dialog; inside it 3.10 "Fallbacks" applies) | Some rows were not found on the page | For these rows the element was not found, was found more than once, or the page could not be read. Open the approval again and choose whether to run them anyway. | |
| 409 the six Claude codes | Claude cannot plan the checks yet | the blocker sentence of 3.4 | for the three settings codes: link Open Vision settings (`/agent?settings=vision`) |
| 422 transfer_not_acknowledged | Please confirm first | Confirm that the checklist text may be sent to Claude. | |
| 422 plan_rejected | Row {n} could not be saved (no row number: A row could not be saved) | the reason sentence (below) + " Nothing was saved. Fix this row and save again." | Fix row {n} (`barWords.fix(n)`; opens the row sheet) |
| 422 accept_unresolved_invalid (outside the dialog; inside it 3.10 "Fallbacks" applies) | The plan changed | Some of those rows were changed in the meantime. Reload and look again. | Reload |
| 422 with a validation list (no code, no reject_reason) | A value is not allowed | One of the values is too long or not allowed. Check what you typed in the row and save again. | |
| 404 on a write (`action: true`) | Your role does not allow this | You can open this checklist, but your account cannot do this step. Ask an administrator to check your role. | |
| 404 on load | Not available (kept) | You do not have access to this, or it does not exist. (kept) | |
| 409 unknown code | This cannot be done right now | the server's message | |
| 5xx | The server is not responding | Wait a moment and try again. Nothing was lost. | |
| no connection | Cannot reach the server | Check your internet connection and try again. | |
| anything else | That did not work | the server's message | |

`plan_rejected` reasons: target_missing "Say how to find the element on the page." / params_not_allowed "This check has a setting it cannot use, or a value that is not allowed. Open the row and check its settings." / literal_id_not_in_source "The id must be written in that row of your file." / agent_task_mutating "The task can be read as asking the AI agent to do more than look (send, sign in, sign up, register, pay, delete or download). The agent may only look and read. Start the task with a looking verb such as Check, and if the word is the name of a button or link, write the name in double quotes, for example: Check that the "Đăng Ký" button is shown. Or keep this row By hand." / duplicate_row, row_no_mismatch, unknown_row "This row no longer matches the checklist. Reload the page and try again." / any other "The row is not valid (code: {reason})."

### 3.14 Settings link target

Owner: fe-page. File `apps/dashboard/app/vision-dashboard.tsx`. `/agent` opens on the Vision tab when there is no `?draft` (`apps/dashboard/app/components/agent-workspace-model.ts:1-3`). Add one effect: when `searchParams.get("settings")` (already read through `useSearchParams`, `vision-dashboard.tsx:51`) is `vision`, open and scroll to the "Vision settings" Disclosure (the same two calls as the in-page button, `vision-dashboard.tsx:279`); when it is `project`, do the same for the "Project settings" Disclosure (`vision-dashboard.tsx:282`, add a ref). Nothing else in that file changes.

### 3.15 Narrow screens (390 px)

- List table, plan table, file preview and result matrix use DataTable `stacked`: below 640 px the heading row is visually hidden, each row is a block, each cell a labelled line. In the result matrix the Desktop and Mobile results stack under the item.
- Journey: one line plus segments. Card: primary button full width. Unsaved bar: wraps, buttons full width. Overview: two cards per row. Dialogs: footers stack.
- `document.documentElement.scrollWidth <= window.innerWidth` at 1280x720 and 390x844 in every state (the specs assert it). That rule alone passes over content that overflows inside a box, so the specs also assert, at both sizes: every `[data-slot=table-container]` and the upload `[data-slot=dialog-content]` have `scrollWidth <= clientWidth + 1`; the button "Open row {first}" is inside the viewport at 1280 without scrolling sideways; in the upload dialog the last hint is not under the footer (`elementFromPoint` at its bottom-left is the hint). Use a fixture with one long file name, one long platform reason and one incomplete row (the harness scenes `upload-real` and `analyzed-real`).
- The plan table is `table-fixed` from 640 px up (`select` w-10, row w-14, item 18%, content the rest, how w-52, on the page w-40, details w-20 and sticky right); the tags of "On the page" wrap (`h-auto whitespace-normal`), the plan sentence is clamped at four lines from 640 px up (with a `title` that holds it whole) and not clamped below.

## 4. Interface contract

Packages are built by people who do not talk to each other. Everything one package needs from another is in this section. A name that is not listed here must not be imported across packages.

### 4.1 Backend JSON (be-viewer)

Additive, read-only, no migration.

`GET /api/v1/checklists/{id}` and `POST /api/v1/checklists` (both answer `ChecklistResponse`, `apps/control-plane/api/v1/routes/checklists.py:74-80`) gain two fields:

```json
{
  "filename": "checklist.xlsx",
  "viewer": { "is_author": true, "can_edit": true, "can_decide": false, "can_run": true, "second_person_required": false }
}
```

`GET /api/v1/checklists?project_id=` items (`ChecklistSummaryResponse`, `routes/checklists.py:63-71`) gain `filename` only. D16 (2026-12-02, owner): the list answer also gains a top-level boolean `second_person_required` next to `items` and `total`, and the viewer block gains `viewer.second_person_required`; both carry `Settings.checklist_require_second_approver` (env `CHECKLIST_REQUIRE_SECOND_APPROVER`, default false), the value `decide()` enforces. A screen that gets no such field behaves as if it is true. "May approve now" = `can_decide` AND (`is_author` is false OR `second_person_required` is false).

| Field | Type | Meaning |
|---|---|---|
| filename | string or null | The stored file name of the upload (`ChecklistUploadModel.filename`, already cleaned by `clean_filename`, `application/checklist_upload.py:76-79`). Null only when the upload row cannot be read. |
| viewer.is_author | bool | The caller's subject is in the author set: `checklist.created_by`, `upload.created_by`, the `created_by` of every analysis, every non-empty `row.edited_by`. It is the same set, from the same function, that `decide()` uses to raise `reviewer_is_author` (`application/checklist_execution.py:305-306, 677-686`). |
| viewer.can_edit | bool | The caller's roles for this project allow `SUBMIT_GENERATION` (what `PUT /rows`, `POST /analysis` and `POST /resolve` require: `application/checklist_analysis.py:313`, `application/checklist_resolve.py:367`). |
| viewer.can_decide | bool | The roles allow `DECIDE_PROPOSAL` and the caller is not a service (`domain/authorization.py:107-115`). It does NOT take `is_author` into account. |
| viewer.second_person_required | bool | D16. false (default): an author may approve; true: `decide()` refuses an author with 409 `reviewer_is_author`. Same setting as the list answer's top-level field. |
| viewer.can_run | bool | The roles allow `CREATE_RUN`, and, when the checklist has at least one row of class agent, also `SUBMIT_GENERATION` (`application/checklist_execution.py:387, 393-394`). |

The dashboard treats a missing or null `viewer` as "unknown" and then behaves as before this change (every button offered, the server decides).

### 4.2 Types, storage, DataTable (fe-model)

`apps/dashboard/app/checklist-types.ts`, additive:

```ts
export type ChecklistViewer = { is_author: boolean; can_edit: boolean; can_decide: boolean; can_run: boolean; second_person_required?: boolean };   // D16: optional because an older server does not send it; absent = required
// ChecklistList gains:     second_person_required?: boolean   (same meaning, same default)
// ChecklistSummary gains:  filename?: string | null
// Checklist gains:         viewer?: ChecklistViewer | null
// ResolveEntry gains:      requests?: string[]      (sent for network_state, application/checklist_resolve.py:109-113)
```

`apps/dashboard/app/checklist-api.ts`: no change is required; every request the design needs exists (`listChecklists`, `requestAnalysis`, `requestResolve`, `decideChecklist`, `startChecklistRuns`, `deleteChecklistUpload`, `checklistExportUrl`). `requestAnalysis` and `getAnalysis` answer `AnalysisStatus`, whose `requested_by` (`checklist-types.ts:28`) is the account that asked for the latest planning (`application/checklist_analysis.py:341-344`). The upload dialog and the page read `getPolicy`, `getVisionPolicy`, `getVisionProviders` from `apps/dashboard/app/generation-api.ts:42-44, 58-59`.

New `apps/dashboard/app/checklist-storage.ts` (the only place that touches browser storage; every function catches every error and then behaves as "nothing stored"):

```ts
type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;
export const lastProjectKey = "auto-at.checklists.project";
export const findAfterPlanKey = (checklistId: string) => `auto-at.checklists.find-after-plan.${checklistId}`;
export const findAfterPlanMaxAgeMs = 30 * 60 * 1000;
export function readLastProject(store?: Store | null): string | null;                 // default: window.localStorage
export function writeLastProject(projectId: string, store?: Store | null): void;
// The D3 tick. Default store: window.sessionStorage. Stored value: JSON.stringify({ at: now, by: requestedBy }).
export function rememberFindAfterPlan(checklistId: string, requestedBy: string | null, store?: Store | null, now?: number): void;   // now defaults to Date.now()
export function hasFindAfterPlan(checklistId: string, requestedBy?: string | null, store?: Store | null, now?: number): boolean;
export function clearFindAfterPlan(checklistId: string, store?: Store | null): void;
```

`hasFindAfterPlan` is false when: nothing is stored; the value is not that JSON shape (also the old value "1"); `now - at` is negative or more than `findAfterPlanMaxAgeMs`; or `requestedBy` is a string, the stored `by` is a string, and the two differ. A `requestedBy` of `null` or `undefined`, or a stored `by` of `null`, skips the last test. A passed store of `null` means "no storage".

Examples (s = an in-memory store, t = 1000000):

- With a store whose `getItem` throws, `readLastProject(store)` is `null` and `hasFindAfterPlan("x", null, store)` is `false`.
- After `rememberFindAfterPlan("c1", "ann", s, t)`: `hasFindAfterPlan("c1", "ann", s, t + 60000)` is `true`; `hasFindAfterPlan("c1", undefined, s, t + 60000)` is `true`; `hasFindAfterPlan("c2", "ann", s, t)` is `false`.
- Same store: `hasFindAfterPlan("c1", "bob", s, t + 60000)` is `false` (planning was requested by someone else); `hasFindAfterPlan("c1", "ann", s, t + 31 * 60000)` is `false` (too old).

`apps/dashboard/app/components/data-table.tsx` (imported only by the three checklist tables), additive:

```ts
export type DataColumn<T> = { key: string; header: string; render: (row: T) => ReactNode; className?: string; hideHeader?: boolean };
// DataTable gains the optional prop:  stacked?: boolean   (default false = today's rendering, unchanged)
```

- Always: `<tr>` of the body gets `data-row-id={row.id}`; `<td>` gets `data-label={column.header}`. `hideHeader` renders the heading text as `sr-only`.
- With `stacked`, below 640 px (Tailwind `max-sm:`): the heading row is `sr-only`; each body `<tr>` is a block with its own padding and a bottom border; each `<td>` is a block, full width, `whitespace-normal`, with the column header above the value in small muted text (`before:content-[attr(data-label)]`); a column with `hideHeader` shows no label. From 640 px up nothing changes.
- With `stacked`, the elements carry explicit `role` attributes (`table`, `rowgroup`, `row`, `columnheader`, `cell`) so that `display: block` does not remove table semantics; `caption` stays.
- Added 2026-12-02 after the final check (the "editing a class answers within 200 ms" test failed on a cold dev server, 357 to 404 ms): optional prop `rowDeps?: (row: T) => readonly unknown[]`. With it, a body row is drawn again only when the row object, the layout, the column set or one of its deps changed; the `render` closures are not compared. A caller that passes `rowDeps` must list everything its `render` closures read and must not let a handler inside a row depend on values captured at render. Only `ReviewTable` passes it (deps: the row's unsaved plan, `editable`, `selectable`, whether the row is selected) and reads its handlers through a ref that is refreshed after every render. Without the prop nothing changes. The comparator `sameRow` and its prop type live in the pure file `apps/dashboard/app/components/data-table-rows.ts` (re-exported by `data-table.tsx`) and are unit tested in `data-table.test.ts`.

### 4.3 Upload model `apps/dashboard/app/checklist-model.ts` (fe-model)

Kept as they are: `emptyDraft`, `suggestColumns`, `columnProblems`, `toColumnMap`, `uploadForm`, `checklistUploadMaxBytes`, `isTooLarge`, `isErrorLike`, `errorView`, `ColumnDraft`, `ColumnProblem`, `ErrorView`.

Changed copy: `columnRoles` labels and hints (3.2 item 7; the `label` holds no "(optional)", the component adds it), `problemText` (3.2 item 7), `tooLargeView` and `describeError` and `unreachable` (table in 3.2).

New:

```ts
export function originOf(url: string): string | null;
// originOf("https://shop.test/a?b") -> "https://shop.test";  originOf("shop") -> null;  originOf("ftp://x") -> null
export type TargetProblem = "missing" | "not_web" | "not_allowed";
export function targetProblem(url: string, origins: readonly string[] | null): TargetProblem | null;
// origins null = unknown = never "not_allowed"; "*" allows every website; only the origin is compared
// targetProblem("", ["https://a.test"]) -> "missing";  targetProblem("https://b.test/x", ["https://a.test"]) -> "not_allowed"
// targetProblem("https://a.test/any/path", ["https://a.test"]) -> null;  targetProblem("a.test", null) -> "not_web"
export function targetProblemText(problem: TargetProblem, url: string, origins: readonly string[] | null): string;   // 3.2 item 3
export function suggestedTarget(origins: readonly string[] | null, lastTarget: string | null): string;
// lastTarget when its origin is allowed (or origins is null and lastTarget is set); else the single origin + "/" when there is exactly one and it is not "*"; else ""
// suggestedTarget(["https://a.test"], null) -> "https://a.test/";  suggestedTarget(["https://a.test","https://b.test"], "https://b.test/p") -> "https://b.test/p";  suggestedTarget(["*"], null) -> ""
export type DuplicateView = { title: string; message: string; links: { href: string; label: string }[]; canReuse: boolean };
export function duplicateView(uploadId: string | null, existing: readonly ChecklistSummary[] | null, statusLabel: (state: ChecklistState) => string): DuplicateView;
// title is always uploadWords.duplicateTitle
// a listed checklist uses the upload -> message duplicateUsed, one link per checklist (label uploadWords.openChecklist(sheet_name, statusLabel(state))), canReuse false
// existing known and none uses it -> message duplicateUnused, no link, canReuse true;  existing null or uploadId null -> message duplicateUnknown, no link, canReuse false
// The dialog calls it a second time with a freshly read list right before it deletes anything (3.2).
export const duplicateUploadId = (error: unknown): string | null;   // error.detail.upload_id of a 409 duplicate_upload, else null
export const uploadWords: { ... };   // keys below
```

`uploadWords` keys (copy in 3.2 unless written here): `title` "Upload a checklist", `description`, `project(name)`, `targetLabel` "Page to check", `targetPlaceholder` "https://www.example.com/page", `targetHint(origins: readonly string[] | null)`, `useSite(origin)` "Use {origin}", `noSiteTitle`, `noSiteText`, `noSiteLink` "Open project settings", `noSiteHref` "/agent?settings=project", `fileLabel` "Checklist file", `fileHint`, `reading` "Reading the file...", `sheetLabel` "Sheet", `sheetOption(name: string, hidden: boolean, rows: number)`, `emptySheet` "This sheet is empty. Choose another sheet.", `optional` " (optional)", `columnsMatched`, `columnsMissing(labels: string[])`, `legend` "What each column holds", `chooseColumn` "Choose a column", `notUsed` "Not used", `columnOption(n, heading)` "Column {n}: {heading}", `emptyHeading` "(empty heading)", `rowRule`, `fixColumns`, `planNow`, `planNowHint(model)` (ends with `findWords.beforeApproval`), `planNowBlocked(text)`, `cancel` "Cancel", `create` "Create checklist", `createAndPlan` "Create and plan with Claude", `planNotStarted`, `skippedRows(read, total)`, `duplicateTitle` "This file is already in this project", `duplicateUsed` (the text of the first variant in 3.2), `duplicateUnused` "It was uploaded before, but no checklist was made from it.", `duplicateUnknown` "It was uploaded before. Close this window and look for it in the list.", `openChecklist(sheet, statusLabel)` "Open {sheet} ({statusLabel})", `useAgain` "Use this file again".

Examples: `uploadWords.sheetOption("Home", false, 196)` -> "Home - 196 rows"; `uploadWords.sheetOption("Archive", true, 1)` -> "Archive (hidden) - 1 row".

`listWords` (same file; copy in 3.1): `eyebrow` "Quality checks", `title` "Checklists", `description`, `upload` "Upload checklist", `projectLabel` "Project", `caption` "Checklists of the selected project", `columns: { checklist, status, next, rows, target, created }` = "Checklist", "Status", "Next step", "Rows", "Page to check", "Created", `loadingProjects` "Loading projects", `loadingChecklists` "Loading checklists", `emptyTitle` "No checklists yet", `empty`, `firstUpload` "Upload your first checklist", `noProjectTitle` "No projects yet", `noProject`, `goToProjects` "Go to projects".

Defined in `checklist-model.ts` and re-exported from `checklist-review-model.ts` (the review model imports the upload model, `checklist-review-model.ts:1`, never the other way round), so every screen can take them from the file it already imports:

```ts
export const findWords: { beforeApproval: string; box: string; boxHint: (target: string) => string };
// findWords.beforeApproval(secondPerson: boolean): string
//   true:  "No check runs until a second person approves the plan. Before that, the page is only opened and read, and only when you ask for it."
//   false: "No check runs until the plan is approved. Before that, the page is only opened and read, and only when you ask for it."
// secondPersonNeeded(required: boolean | null | undefined): boolean   // D16: true unless the server said false
// box, boxHint: 3.2 item 11.  boxHint("") uses "the page" in place of the address.
export const toastPlace: { readonly position: "top-center" };
export const toastLong: { readonly position: "top-center"; readonly duration: 10000 };
```

### 4.4 Review model `apps/dashboard/app/checklist-review-model.ts` (fe-model)

Everything below is importable from `checklist-review-model` (the implementation may be split over files named `apps/dashboard/app/checklist-*.ts`, re-exported from this one). All functions are pure.

Kept with the same signature and behaviour: `viewports`, `rowClasses`, `lowConfidence`, `analysisTarget`, `maxShownText`, `clip`, `Drafts`, `planOf`, `relevant`, `samePlan`, `setDraft`, `changedRows`, `withoutSaved`, `withClass`, `withField`, `withTarget`, `withParam`, `checkKinds`, `targetKeys`, `manualReasons`, `humanize`, `areaOptions`, `Tone`, `shouldPollChecklist`, `canEditRows`, `resultStatuses`, `summarizeResults`, `ResultCounts`, `filterResults`, `ResultFilter`, `errorCellCount`, `runHref`, `agentHref`, `hasScreenshot`.

Kept as deprecated wrappers until fe-page lands (4.9): `stateLabels` (= the badge labels of 2.2), `nextStep` (= `listNextStep` per state), `approvalText(summary, hash)` (= `approvalLines(summary, null, unknownAgentLimit).join(" ")`; the hash is ignored).

#### Counts

Every function and word-table entry that takes a count returns a singular form for 1. The pattern is "1 row" / "{n} rows" and the verb follows ("1 row needs" / "{n} rows need"). Entries with a count: `planWords.cardName`, `planWords.overviewHint`, `planWords.unplanned`, `planWords.byHandNote`, `planWords.selectAll`, `planWords.selected`, `planWords.apply`, `planWords.bulkSkipped`, `planWords.showAll`, `planWords.previewHint`, `barWords.count`, `barWords.discardText`, `sheetWords.saveAll` (the number only), `approveWords.notFoundHeading`, `approveWords.notReadHeading`, `approveWords.accept`, `resultWords.cellLine`, `resultWords.agentWaiting`, `resultWords.retryLine`, `resultWords.retryNotFound`, `resultWords.cannotRetry`, `toasts.saved`, `toasts.bulkApplied`, `uploadWords.sheetOption`, `uploadWords.skippedRows`, `agentRunLine`, `foundLines`, `approvalLines`, `verdict`, and every line and button of `guideFor`. Examples: `planWords.cardName("Automatic check", 1)` -> "Automatic check: 1 row"; the fix button with x = 1 -> "Review the 1 row that needs a fix"; `foundLines(1, 0, 0)` -> ["The 1 automatic check was found on the page."]. One unit test calls each of them with 1 and asserts that the result contains neither "1 rows" nor "1 checks" nor "1 results". The one exception is `planWords.shown` (see its note below).

#### Words and tables

```ts
export const rowClassLabels: Record<RowClass, string>;   // { check: "Automatic check", agent: "AI suggestion", manual: "By hand" }
export const rowClassHelp: Record<RowClass, string>;     // the meanings of 2.3
export type CheckKind = (typeof checkKinds)[number];
export type KindField = { key: string; label: string; hint?: string; type: "text" | "number" | "yesno" | "choice"; required: boolean; choices?: readonly { value: string; label: string }[]; min?: number; max?: number };
export type KindSpec = { label: string; needsElement: boolean; desktopOnly: boolean; fields: readonly KindField[] };
export const checkKindSpec: Record<CheckKind, KindSpec>;  // 2.4 names, 2.6 fields. needsElement false for seo_meta, url_slug, network_state. desktopOnly true for cursor_on_hover, style_on_hover.
export const kindLabel: (kind: string | null | undefined) => string;   // kindLabel("url_slug") -> "Page address contains this"; kindLabel("brand_new") -> "brand new"; kindLabel(null) -> ""
export const manualReasonLabels: Record<string, string>;  // the ten sentences of 2.7
export const manualReasonText: (code: string | null | undefined) => string;   // label, or humanize(code), or ""
export const manualReasonShort: Record<string, string>;   // the short reasons of 3.5 (by-hand note)
export const manualReasonOptions: readonly { value: string; label: string }[];   // the four choices a person has, 2.7: "It has to be compared with the design", "It needs signing in", "A script cannot see this on the page", "Another reason"
export const sentenceCase: (text: string) => string;      // "it needs signing in" -> "It needs signing in"
export const targetWays: readonly ["role_name", "text", "alt", "label", "literal_id"];
export type TargetWay = (typeof targetWays)[number];
export const targetWayLabels: Record<TargetWay, string>;  // the options of 2.5
export const targetFieldLabels: Record<keyof TargetRef, string>;   // role "Kind of element", name "Words on it", text "Text", alt "Image description", label "Label of the field", literal_id "Id"
export const targetFieldHints: Partial<Record<keyof TargetRef, string>>;   // name "Exactly as shown on the page." / text "The whole text of the element, exactly as shown." / label "The words next to the box, for example Email." / literal_id "Only an id that is written in this row of your spreadsheet can be used."
export const roleChoices: readonly { value: string; label: string }[];   // 2.5, "other" last
export const mutatingWords: readonly string[];            // hard terms, substring keywords, whole-word keywords, in the fixture's order
export const mutatingHardTerms, mutatingSubstringWords, mutatingWholeWords, interactionTerms, observationStarters, leadWords: readonly string[];   // equal to the lists of packages/contracts/fixtures/checklist-agent-task-rule.json (a unit test reads the file)
export const mutatingFixExample: string;   // 'Check that the "Đăng Ký" button is shown.'
export function mutatingWordIn(task: string | null | undefined): string | null;   // rule 2 (D17): exactly the fixture's "refused" value for the task: the word reported, or null; every one of the 114 vectors is a unit test, else null
// mutatingWordIn("Bấm nút Đăng nhập") -> "đăng nhập";  mutatingWordIn("Open the menu") -> null;  mutatingWordIn("Check the download link") -> null;  mutatingWordIn("Download the report") -> "download"
export { findWords, toastPlace, toastLong } from "./checklist-model.ts";   // 4.3
```

Word tables (functions take what the braces in the copy name; copy is in the section given, or written here):

- `pageWords`: `eyebrow` "Checklist", `description(filename: string | null | undefined, rows: number, url: string)` (3.3), `planTab(n)`, `resultsTab` "Results", `tabsLabel` "Checklist views", `journeyLabel` "Checklist steps", `cardLabel` "Next step", `stepOf(n, title)`, `reload` "Reload", `openVisionSettings` "Open Vision settings", `visionSettingsHref` "/agent?settings=vision", `openProjectSettings` "Open project settings", `projectSettingsHref` "/agent?settings=project", `loadingTitle` "Checklist", `loadingDescription` "Loading the checklist.", `loading` "Loading checklist", `unavailableDescription` "This checklist could not be shown.", `back` "Back to checklists", `unavailable` "Checklist unavailable", `unavailableText` "Reload the page to try again.".
- `planWords` (3.5): `overviewTitle`, `overviewLabel` "What Claude planned", `overviewHint(n)`, `cards: Record<"check" | "agent" | "manual" | "attention", { label: string; caption: string }>` (the caption of `attention` is not used; the card shows `attentionCaption`), `attentionCaption(fix: number, look: number)`, `cardName(label, n)`, `unplanned(n)`, `byHandNote(manual: number, byReason: Record<string, number>)`, `pagesNote(pages: string[], url: string)`, `unlock` "Edit the plan", `rowsTitle` "Rows", `rowsHint(state)`, `filterGroup` "Filter rows", `search` "Search rows", `searchPlaceholder` "Row number, item or words", `how` "How it is checked", `anyWay` "Any way", `page` "Page", `allPages` "All pages", `area` "Area", `allAreas` "All areas", `attention` "Needs a look", `order` "Order", `orderAttention` "Needs a look first", `orderFile` "As in the file", `clear` "Clear filters", `shown(x, y)` "Showing {x} of {y} rows", `selectAll(n)`, `bulkHint`, `selected(n)`, `changeTo` "Change to", `reason` "Reason", `apply(n)`, `undo` "Undo changes in these rows", `clearSelection` "Clear selection", `bulkAgentHint`, `bulkCheckHint`, `bulkSkipped(rowNos: number[])`, `caption` "Rows of the checklist and how each will be checked", `columns: { select: "Select", row: "Row", item: "Item", content: "What to check", how: "How it is checked", onPage: "On the page", details: "Details" }`, `selectRow(n)` "Select row {n}", `howRow(n)` "How row {n} is checked", `open` "Open", `openRow(n)` "Open row {n}", `notSaved` "Not saved", `notPlanned` "Not planned yet", `noItem` "(no item)", `emptyTitle` "No rows match", `emptyText` "Change or clear the filters to see rows again.", `previewTitle`, `previewLabel` "Rows read from your file", `previewHint(state, n)`, `previewColumns: { row: "Row", place: "Page / Area", item: "Item", content: "What to check", label: "Text on the page" }`, `showAll(n)`, `showFewer`.
  - `planWords.shown(196, 196)` stays "Showing 196 of 196 rows" and `planWords.shown(1, 1)` is "Showing 1 of 1 rows" on purpose: the specs match /^Showing \d+ of \d+ rows$/. This is the one count string without a singular form.
- `sheetWords` (3.6): `title(n)` "Row {n}", `position(i, x)`, `fromFile` "From your file", `item` "Item", `content` "What to check", `label` "Text on the page", `source(row: ChecklistRow, plan: RowPlan | null)`, `found` "What we found on the page", `notLooked`, `technical` "Technical details", `tag` "Tag", `html` "HTML", `foundStale`, `how` "How this row is checked", `classLabel` "How is this row checked?", `kindLabel` "What must be true?", `kindPlaceholder` "Choose...", `findLegend` "How do we find it on the page?", `findHelp`, `findBy` "Find it by", `findByPlaceholder` "Choose how to find it", `otherKind` "Other kind", `otherKindHint` "A technical role name such as combobox or radio. Ask a developer if you are not sure.", `use(text)` `Use "{text}"`, `lookFor(phrase: string | null)`, `unusedWays(labels: string[])`, `removeUnused` "Remove the unused ones", `pageLevel`, `settingsLegend` "Settings for this check", `notSet` "Not set", `yes` "Yes", `no` "No", `noSettings`, `taskLabel` "What should the AI agent try?", `taskHint`, `reasonLabel` "Why is this checked by hand?", `unsaved` "Not saved yet.", `saveAll(n)` "Save all changes ({n})", `prev` "Previous", `next` "Next", `prevName` "Previous row", `nextName` "Next row", `control(label, n)` "{label}, row {n}", `desktop` "Desktop", `mobile` "Mobile".
- `barWords` (3.7): `region` "Unsaved changes", `count(n)`, `becomesAuthor`, `gap(n, text)` "Row {n}: {text}", `fix(n)` "Fix row {n}", `discard` "Discard changes", `save(n)` "Save changes ({n})", `discardTitle` "Discard your changes?", `discardText(n)`, `discardConfirm` "Discard changes".
- `planDialogWords` (3.8): `title`, `text(rows, model, minutes: string, secondPerson: boolean)`, `becomesAuthor`, `confirm` "Send and plan the checks", `cancel` "Cancel".
- `approveWords` (3.10): `title` "Approve this plan?", `description(url)`, `notFoundHeading(u)`, `notFoundText(mayEdit: boolean, secondPerson: boolean)`, `notReadHeading(m)`, `notReadText`, `unmatchedRow(n, tagLabel)` "Row {n}: {tagLabel}" (empty label: "Row {n}"), `seeRow(n)` "See row {n}", `accept(t)`, `listChanged`, `runNote(url)`, `footnote`, `cancel` "Cancel", `approveOnly` "Approve only", `approveAndRun` "Approve and run the checks", `approve` "Approve plan".
- `resultWords` (3.11): `emptyTitle`, `emptyText`, `hiddenTitle` "Results are hidden", `hiddenText`, `title` "Results", `description`, `earlierTitle` "These results are for an earlier plan", `earlierPlan`, `cellLine(pass, total)`, `agentWaiting(n, url)`, `countsHint`, `countsLabel` "Result counts", `problems` "Failed or could not check", `count(label, n)` "{label}: {n}", `show` "Show", `allRows` "All rows", `retry` "Retry the checks that did not finish", `retryLine(plan: RetryPlan, url: string)`, `retryNotFound(n)`, `cannotRetry(n)`, `nothingToRetry`, `runAgain` "Run everything again", `runAgainTitle` "Run all checks again?", `runAgainText(url: string, loads: number, minutes: string | null)`, `caption` "Result of every row on desktop and mobile", `columns: { row: "Row", item: "Item", desktop: "Desktop (1280x720)", mobile: "Mobile (390x844)" }`, `checked(sentence)` "Checked: {sentence}", `seePlan` "See the plan", `seePlanName(n)` "See the plan of row {n}", `advisory`, `reported` "What the check reported: ", `runDetails` "Run details", `runDetailsName(n, viewport)`, `agentLink` "What the AI agent did", `agentLinkName(n)`, `screenshotAlt(n, viewport)`, `enlarge(n, viewport)`, `largeAlt(n, viewport)`, `shotTitle(n, viewport, statusLabel)`, `openNewTab` "Open in a new tab", `downloadShot` "Download screenshot", `legendTitle` "What do these words mean?", `noRowsTitle` "No rows to show", `noRowsText` "No result matches this filter.", `noItem` "(no item)".
- `toasts` (3.12): `planStarted`, `findStarted`, `findAuto`, `saved(n: number, mustFindAgain: boolean)`, `approved`, `approvedAndRunning`, `runStarted`, `retryStarted`, `linkCopied(needSecond, state)`, `copyFailed`, `movedOn(label)`, `bulkApplied(n, label)`.

Glossary guard (one unit test): read the source text of every non-test `apps/dashboard/app/checklist-*.ts` file, take the contents of its string and template literals, and assert that none contains (case-insensitive, whole words): "Nothing runs", "Need a look" (without the s), "phone screen", "for the reviewer", "could not run", "Check by hand", "tenant administrator", "project administrator", "this workspace", "Plan id", "group" or "groups", "exactly once", "would change data", "site" or "sites" (the word alone; "website" is right), "control plane", "Analyse", "Analysed", "matched elements", "Agent rows", "Check rows", "verdict", "viewport", "batch", "read-only runs", "cells passed". Object keys, type names and identifiers are not string literals and are not scanned; codes joined with underscores (such as `no_failed_batches`) do not match a whole-word test.

#### State, journey, viewer, readiness, estimates

```ts
export type StateView = { label: string; tone: Tone; live: boolean; step: number };
export function stateView(state: ChecklistState, looking?: boolean): StateView;
// stateView("analyzed") -> { label: "Plan ready to review", tone: "neutral", live: false, step: 3 }
// stateView("analyzed", true) -> { label: "Looking on the page", tone: "warning", live: true, step: 3 };  `looking` is ignored in every other state
export type JourneyStep = { no: number; key: "upload" | "plan" | "review" | "approve" | "run" | "results"; title: string; caption: string; status: "done" | "current" | "todo" };
export function journey(state: ChecklistState, secondPerson?: boolean): JourneyStep[];   // secondPerson (default true) only changes the caption of step 4 (D16)
// journey("resolved").map((s) => s.status) -> ["done", "done", "done", "current", "todo", "todo"];  journey("done")[5].status -> "current"
export function listNextStep(state: ChecklistState, secondPerson?: boolean): string;   // secondPerson defaults to true   // 3.1

export type Viewer = { isAuthor: boolean | null; canEdit: boolean | null; canDecide: boolean | null; canRun: boolean | null; secondPersonRequired: boolean | null };   // D16: null = the server did not say = required
export const unknownViewer: Viewer;   // all null
export const needsSecondPerson: (viewer: Viewer) => boolean;   // secondPersonNeeded(viewer.secondPersonRequired): true unless the server said false
export const mayApproveNow: (viewer: Viewer) => boolean;   // canDecide === true && (isAuthor === false || !needsSecondPerson(viewer))
export const losesApproval: (viewer: Viewer) => boolean;   // needsSecondPerson(viewer) && mayApproveNow(viewer): an edit costs the right to approve
export function viewerOf(checklist: { viewer?: ChecklistViewer | null }, refusedAsAuthor?: boolean): Viewer;
// viewerOf({ viewer: { is_author: false, can_edit: true, can_decide: true, can_run: false } }) -> { isAuthor: false, canEdit: true, canDecide: true, canRun: false, secondPersonRequired: null }
// viewerOf({ viewer: { ..., second_person_required: false } }).secondPersonRequired -> false   (a non-boolean or absent field -> null)
// viewerOf({}) -> unknownViewer;  viewerOf({}, true).isAuthor -> true   (the page passes true after a 409 reviewer_is_author in this session)

export type ReadinessCode = "vision_policy_disabled" | "provider_not_claude_cli" | "dom_transfer_not_accepted" | "bridge_offline";
export type Readiness = { ready: true } | { ready: null } | { ready: false; code: ReadinessCode; text: string; fix: "settings" | "platform" };
export function analysisReadiness(policy: VisionPolicy | null, providers: readonly VisionProvider[] | null): Readiness;
export const blockers: Record<string, { text: string; fix: "settings" | "platform" }>;   // the six codes of 3.4

export type AgentLimit = { perRun: number | null; enabled: boolean | null };
export const unknownAgentLimit: AgentLimit;   // { perRun: null, enabled: null }
export function agentLimitOf(policy: Pick<VisionPolicy, "max_requests_per_minute" | "agent_loop_enabled"> | null): AgentLimit;
// agentLimitOf(null) -> unknownAgentLimit;  agentLimitOf({ max_requests_per_minute: 5, agent_loop_enabled: true }) -> { perRun: 5, enabled: true }
// agentLimitOf({ max_requests_per_minute: 5 }) -> { perRun: 5, enabled: null }   (the flag is optional in the response)
export function agentRunLine(agentRows: number, limit: AgentLimit): string | null;   // 3.4; null when agentRows is 0
// agentRunLine(33, { perRun: 5, enabled: true }) -> "33 rows are for the AI agent. It takes 5 rows per run, so 28 will stay Not run yet until you run everything again. Its answer is advice only and never counts as a pass."
// agentRunLine(33, { perRun: 5, enabled: false }) -> "The AI agent is not switched on for this server, so the 33 AI rows will not be tried."
export function pageLoads(rows: readonly ChecklistRow[], drafts: Drafts): number;
// one for every screen an automatic check runs on: rows of class check (edited plan) whose kind is in checkKinds count 2, or 1 when the kind is desktopOnly
// (every test opens the page itself, application/checklist_renderer.py:274; hover kinds have no mobile test, :357)
// 14 check rows, 2 of them cursor_on_hover -> 26
export const stalledAfterMs = 300_000;
```

`analysisReadiness` mirrors the order of `consent_failure` (`apps/control-plane/application/checklist_analysis.py:105-128`): either argument null gives `{ ready: null }`; `policy.enabled` false gives vision_policy_disabled; `policy.provider !== "claude_cli"` gives provider_not_claude_cli; not (`policy.codex?.dom_transfer_accepted` and `policy.codex.dom_transfer_provider === "claude_cli"`) gives dom_transfer_not_accepted; the provider with id `claude_cli` missing, or its `bridge_readiness` not (`configured && online && authenticated && capabilities_qualified && failure_code === null && model_access !== "unavailable"`) gives bridge_offline; else `{ ready: true }`. Types `VisionPolicy`, `VisionProvider` are type-only imports from `./generation-types.ts` (`apps/dashboard/app/generation-types.ts:40-64`).

`agent_loop_enabled` in the policy answer is one of two server flags (`api/v1/routes/vision.py:315`; the checklist also needs `vision_trace_v4_enabled`, `checklist_agent_rows.py:233`). `enabled: false` is therefore certain; `enabled: true` is "probably". When the second flag is off the result cells say so with the sentence of code `agent_rows_not_enabled` (2.10).

`stalledAfterMs`: the page shows the "nothing has moved" line when the number of planned rows has not changed for this long. One part of planning may take 120 s (`packages/contracts/src/auto_at/contracts/checklist_analysis.py:51`) and is tried twice (`apps/control-plane/agents/checklist/analyzer.py:103`), and the count moves once per part, so 240 s without movement is normal. 300 s is above that.

```ts
export function minutesForPlanning(rows: number): number;          // max(1, ceil(ceil(rows / 35) * 20 / 60));  196 -> 2;  35 -> 1;  500 -> 5
export function minutesForGroups(groups: number): [number, number]; // [max(1, ceil(groups * 10 / 2 / 60)), max(1, ceil(groups * 45 / 2 / 60))];  4 -> [1, 2];  14 -> [2, 6];  20 -> [2, 8];  200 -> [17, 75]
export function aboutMinutes(value: number | [number, number]): string;   // 1 -> "about 1 minute";  2 -> "about 2 minutes";  [2, 6] -> "about 2 to 6 minutes";  [1, 1] -> "about 1 minute"
```

35 is `checklist_analysis_batch_rows` (`apps/control-plane/config.py:157`); 20 s per part rounds up the 16.5 s measured in phase 3 (201 rows took 1.7 minutes). 10 to 45 s per part is the renderer's own note (`checklist_renderer.py:36-43`), two at a time. Two measured points are unit-test examples so that a later change of the formula is checked against them: 20 parts (the 22-row QA run: search about 98 s, checks about 137 s) -> [2, 8]; 200 parts (the 196-row run: about 16 minutes) -> [17, 75]. Both measurements are at or just under the low end, so the sentences keep the word "about". "Group" in these two function names is the internal word; on screen the unit is never named except as "parts" in progress labels.

#### The guide (next-step card)

```ts
export type GuideAction = "plan" | "check_again" | "find" | "review_fix" | "review_look" | "show_checks" | "copy_link" | "approve" | "run" | "download";
export type GuideButton = { action: GuideAction; label: string; href?: string };   // href only for "download"
export type Guide = {
  step: number;                                   // 1..6
  turn: "you" | "working" | "other" | "done";
  eyebrow: string;
  title: string;
  lines: string[];
  progress: { name: string; label: string; percent: number } | null;
  primary: GuideButton | null;
  secondary: GuideButton[];
  links: { label: string; href: string }[];       // "Open Vision settings"
};
export type GuideInput = {
  state: ChecklistState;
  looking: boolean;                                // the search is running (state analyzed)
  unsaved: number;                                 // changedRows(...).length
  viewer: Viewer;
  readiness: Readiness;                            // used in state parsed only
  rowCount: number;
  counts: PlanCounts | null;                       // null before a plan exists
  notFound: number;                                // approvalSummary(...).unmatched.length - approvalSummary(...).notRead.length; state resolved only, else 0
  notRead: number;                                 // approvalSummary(...).notRead.length; state resolved only, else 0
  groups: number | null;                           // resolve.batches_total, or results.runs_total in running; null when not read yet
  loads: number | null;                            // pageLoads(rows, drafts); null before a plan exists
  targetUrl: string;
  analysis: { done: number; total: number } | null;
  stalled: boolean;                                // analyzing and rows planned unchanged for stalledAfterMs
  findAfterPlan: boolean;                          // the D3 tick is stored and valid for this planning request
  search: { done: number; total: number } | null;
  run: { done: number; total: number } | null;
  agentWaiting: number;                            // agentQueued(results.rows) in running, else 0
  agent: AgentLimit;                               // agentLimitOf(policy); unknownAgentLimit when the policy was not read
  failureReason: string | null;                    // state parsed: analysis.failure_reason ?? checklist.failure_reason
  outcomes: RowOutcomeCounts | null;               // state done; null until results are loaded
  exportUrl: string;
};
export function guideFor(input: GuideInput): Guide;   // 3.4: the binding order, then the table
export function foundLines(checks: number, notFound: number, notRead: number): string[];   // 3.4
```

Invariants (unit-tested over every state x looking x unsaved 0/1 x the six viewer variants: author, approver who may edit, approver who may not edit (role Reviewer), role that cannot approve, role that cannot edit or run, unknown):

- at most one primary;
- `primary` is null whenever `turn` is "working";
- `primary` is null when `unsaved > 0` and the state is analyzed, resolved, approved or done, unless its action is `download`;
- no string returned by `guideFor` contains "unsaved change" or "Nothing runs";
- the label "Approve plan" is returned only when `mayApproveNow(viewer)` or the viewer is unknown (`isAuthor === null`), and never to an author while a second person is needed;
- the line "Do not change rows yourself..." is never returned when `viewer.canEdit === false`;
- in state resolved with `unsaved === 0`: when `counts.fix > 0` a button with action `review_fix` is offered, for every viewer except the one whose role cannot approve.

One assertion per overlap of the binding order: parsed, role cannot edit, with `failureReason` set and with `readiness.ready === false` -> title "Waiting for the author to plan the checks" and no primary; parsed, may edit, `failureReason` set and `readiness.ready === false` -> title "Claude cannot plan the checks yet"; analyzed, `looking`, `unsaved` 1 -> title "Looking on the page for the elements", progress kept, one line starting "Your changes are kept.", no secondary; approved, `canRun === false`, `unsaved` 1 -> title "Approved. Waiting for someone to start the checks", no primary.

Example: `guideFor({ state: "resolved", unsaved: 0, viewer: { isAuthor: true, canEdit: true, canDecide: true, canRun: true }, notFound: 2, notRead: 1, counts: { check: 14, fix: 2, look: 3, ... }, ... })` has `turn: "other"`, `title: "Ask a second person to approve"`, `primary: { action: "copy_link", label: "Copy link for the second person" }`, `secondary: [{ action: "review_fix", label: "Review the 2 rows that need a fix" }, { action: "review_look", label: "Show the 3 rows worth a look" }]` and the lines "For 2 of the 14 automatic checks the element was not found, or was found more than once." and "The page could not be read for 1 of the 14 automatic checks. They are looked for again when the checks run."

#### Rows of the plan

```ts
export type PlanCounts = { total: number; check: number; agent: number; manual: number; unplanned: number; attention: number; fix: number; look: number; analysisFailed: number; byReason: Record<string, number> };
export function planCounts(rows: readonly ChecklistRow[], drafts: Drafts): PlanCounts;
// check / agent / manual and byReason from the edited plan (planOf); byReason counts the by-hand rows per manual_reason (a missing reason counts as "other")
// unplanned = rows without a plan; fix / look = rows whose attentionLevel is "fix" / "look" (saved plan); attention = fix + look; analysisFailed = saved manual_reason "analysis_failed"
export const pageOptions: (rows: readonly ChecklistRow[]) => string[];   // the distinct non-empty `page` values, sorted like areaOptions

export type AttentionKind = "not_complete" | "not_found" | "several_found" | "not_read" | "missing_setting" | "unsure" | "not_planned" | "left_for_you";
export type AttentionItem = { kind: AttentionKind; level: "fix" | "look"; text: string };
export function attentionItems(row: ChecklistRow, plan?: RowPlan | null): AttentionItem[];   // plan defaults to row.plan; rules in 2.8
export function attentionReasons(row: ChecklistRow, plan?: RowPlan | null): string[];        // attentionItems(...).map((item) => item.text)
export function attentionLevel(row: ChecklistRow): "fix" | "look" | null;                    // from attentionItems(row, row.plan): "fix" when any item has level fix, else "look" when there is an item, else null
export function needsLook(row: ChecklistRow, drafts: Drafts): boolean;
```

`attentionItems` rules: no plan gives `[]`. Level fix: `planGap(plan, row)` not null gives one `not_complete` item with text "Not complete: {gap}" (and then no `missing_setting` item); for an automatic check, per page result of 2.8 one item for the worst screen: `not_found`, `several_found` and `missing_setting` have level fix, `not_read` has level look (there is nothing to fix; the check looks again when it runs); the text is the tag label with its screen suffix. Level look, only when `row.plan_source !== "human"` and `samePlan(plan, row.plan)`: confidence under `lowConfidence` or `manual_reason === "low_confidence"` gives ONE `unsure` item "Claude was not sure"; `manual_reason === "analysis_failed"` gives `not_planned` "Claude could not plan this row"; the other platform reasons give `left_for_you` with `sentenceCase(manualReasonLabels[reason])`.

`needsLook(row, drafts)` = `attentionLevel(row) !== null`, or the row has a draft whose `planGap` is not null. The draft part only decides whether the row belongs to the "Needs a look" filter (so an edit that breaks a row shows up there); it never changes the order.

```ts
export type RowFilter = { rowClass: RowClass | "all"; page: string; area: string; reason: string; attention: boolean; search: string; order: "attention" | "file" };
export const noFilter: RowFilter;   // { rowClass: "all", page: "", area: "", reason: "", attention: false, search: "", order: "attention" }
export function matchesSearch(row: ChecklistRow, plan: RowPlan | null, query: string): boolean;
// case- and accent-insensitive (NFD, marks removed, đ -> d) over row number, page, area, item, content, label and planSentence(plan); "" matches everything; a query of digits only matches the row number exactly or as text elsewhere
// matchesSearch(row 12 "Nút Đăng ký", plan, "dang ky") -> true;  matchesSearch(row 12, plan, "12") -> true
export function filterRows(rows: readonly ChecklistRow[], drafts: Drafts, filter: RowFilter): ChecklistRow[];   // file order; class on the edited plan; page and area exact; reason = By hand on the edited plan with that manual_reason ("" = any); attention = needsLook; plus search
export function byHandReasonOptions(rows: readonly ChecklistRow[], drafts: Drafts): { value: string; label: string; count: number }[];   // reasons of the edited plan, most rows first; label = `${manualReasonShort[code]} (${count})`
export function visibleRows(rows: readonly ChecklistRow[], drafts: Drafts, filter: RowFilter): ChecklistRow[];
// filterRows, then for order "attention": rows whose attentionLevel is "fix" first, then "look", then the rest; row number inside each group. Order "file": row number.
// The order reads the SAVED plan only (attentionLevel takes no drafts). Unit test: a draft that empties the task of an AI row changes neither the order nor the position of that row.

export function targetPhrase(target: TargetRef | null | undefined): string | null;   // 2.5; the way the server would use; null when nothing usable
// targetPhrase({ role: "link", name: "Xem thêm", text: "x" }) -> 'the link "Xem thêm"';  targetPhrase({ role: "link" }) -> null;  targetPhrase({ alt: "Logo" }) -> 'the image described as "Logo"'
export function planSentence(plan: RowPlan | null): string;   // 2.4; "" for null
// planSentence({ row_class: "check", check_kind: "link_target_blank", target: { role: "link", name: "Xem thêm" }, params: {} }) -> 'Checks that the link "Xem thêm" opens in a new tab.'
// planSentence({ row_class: "manual", manual_reason: "needs_account" }) -> "By hand: it needs signing in."

export type ResolveKind = "found" | "not_found" | "several_found" | "not_read" | "missing_setting" | "by_hand" | "not_applicable";
export type ResolveTag = { kind: ResolveKind; label: string; tone: Tone };
export function resolveTag(entry: ResolveEntry | undefined): ResolveTag | null;   // 2.8
// resolveTag({ count: 2 }) -> { kind: "several_found", label: "2 elements match", tone: "warning" };  resolveTag({ count: null, reason: "resolve_missing" }).label -> "Page could not be read"
export function rowResolveTag(row: ChecklistRow, plan?: RowPlan | null): ResolveTag | null;
// only for class check with row.resolve; by_hand wins, then the first warning (label + " (desktop)" or " (mobile)" when only that screen has it), then found
export function tagWord(tag: string | null | undefined): string;   // 3.6
export function foundSentence(entry: ResolveEntry | undefined, viewport: Viewport): string;   // 3.6, with the "Desktop: " / "Mobile: " prefix
```

#### Editing a row

```ts
export function withKind(plan: RowPlan, kind: string | null): RowPlan;
// sets check_kind and keeps only the params whose key the new kind allows (checkKindSpec fields; for style_on_hover also "property"); the same kind returns an equal plan
// withKind({ ...p, check_kind: "text_present", params: { text: "a" } }, "carousel_autoplay").params -> {}
export function setParam(plan: RowPlan, key: string, raw: string): RowPlan;
// typed by checkKindSpec[plan.check_kind]: number -> an integer, or the same plan when raw does not parse; yesno -> "true" / "false"; "" removes the key for every type
// setParam(p, "interval_ms", "4500").params.interval_ms === 4500;  "interval_ms" in setParam(p, "interval_ms", "").params === false;  setParam(p, "interval_ms", "abc") === p
export function targetWay(target: TargetRef | null | undefined): TargetWay | null;
// role and name -> "role_name"; else text, alt, label, literal_id in that order; a role without a name, a name without a role, or nothing -> null
export function unusedWays(target: TargetRef | null | undefined, chosen?: TargetWay | null): TargetWay[];   // ways that hold a value but are not the one in force; `chosen` (the way picked in "Find it by") is left out
export function withTargetWay(plan: RowPlan, way: TargetWay): RowPlan;
// the target keeps only the keys of `way`; its main field takes its own stored value, or, when empty, the words of the way in force (name, text, alt and label share words; an id is never carried over)
// withTargetWay({ ...p, target: { role: "link", name: "Item 7", text: "Seven" } }, "text").target -> { text: "Seven" }
// withTargetWay({ ...p, target: { role: "link", name: "Item 7" } }, "text").target -> { text: "Item 7" }
// withTargetWay({ ...p, target: { text: "Logo" } }, "role_name").target -> { name: "Logo" }
export function planGap(plan: RowPlan, row?: ChecklistRow): string | null;   // sentences of 3.6, first match
export function bulkSetManual(rows: readonly ChecklistRow[], drafts: Drafts, rowNos: readonly number[], reason: string): Drafts;
export function bulkAgentTask(row: ChecklistRow): string;   // `Check on the page, at "{item or area, " -> '}": {content or item}`; no name: `Check on the page: {content or item}`; cut to 500
export function bulkSetAgent(rows: readonly ChecklistRow[], drafts: Drafts, rowNos: readonly number[]): { drafts: Drafts; skipped: number[] };
export function discardDrafts(drafts: Drafts, rowNos: readonly number[]): Drafts;
export function sheetNeighbours(order: readonly number[], rowNo: number): { index: number; total: number; prev: number | null; next: number | null } | null;
// sheetNeighbours([3, 9, 12], 9) -> { index: 2, total: 3, prev: 3, next: 12 };  sheetNeighbours([3, 9], 5) -> null
```

`planGap` order: class check without a kind; a kind that needs an element and `targetWay(target)` is null (a role or a name alone gives the "kind of element and words" sentence, nothing gives "Say how to find"); `literal_id` in force and `row` given and the id (NFC) is in none of the row's page, area, item, content, label (NFC); a required field of the kind missing or empty; a number field not an integer inside min..max; class agent with an empty task; class agent whose task holds a word of `mutatingWords` (`mutatingWordIn(task)` is not null; the sentence names that word); class manual without a reason. `url_pattern` of network_state is not a gap (it is picked after the first look).

`bulkSetManual`: for each row number with a plan, `setDraft(drafts, row, { ...withClass(plan, "manual"), manual_reason: reason })`; a row already by hand with that reason gets no draft. `bulkSetAgent`: the task is the plan's own task when it has one, else `bulkAgentTask(row)` (Check on the page, at "{name}": {content}; name = item, or area when the item is empty, a double quote inside it turned into an apostrophe; with no name: Check on the page: {content}; content empty: the item; cut to 500); a row for which `mutatingWordIn(task)` is not null is left as it is and returned in `skipped`.

A choice field (`KindField.type === "choice"`) whose stored value is not among its `choices` shows that value as one more option with its own text, so opening a row never loses or changes a stored setting.

#### Saving, locking

```ts
export function saveConsequence(state: ChecklistState, looking?: boolean, secondPerson?: boolean): string | null;   // secondPerson defaults to true; only the approved sentence differs   // 3.7; with looking true (state analyzed) the "being read" sentence
export function saveWarning(state: ChecklistState, viewer: Viewer): { title: string; text: string; confirm: string } | null;   // 3.7
export type PlanLock = { text: string; canUnlock: boolean };
export function planLock(state: ChecklistState, viewer: Viewer, unlocked: boolean): PlanLock | null;   // 3.5, first match of its table
export function canEditNow(state: ChecklistState, viewer: Viewer, unlocked: boolean): boolean;   // canEditRows(state) && viewer.canEdit !== false && planLock(state, viewer, unlocked) === null
export function editOffReason(input: { state: ChecklistState; viewer: Viewer; unlocked: boolean; hasPlan: boolean }): string | null;   // 3.6; null when canEditNow and hasPlan
```

`planLock` rules, first match: state parsed, analyzing or running -> null; `viewer.canEdit === false` -> `{ text: "Your role cannot change rows. Ask the author if something has to change.", canUnlock: false }` (whatever `unlocked` says); `unlocked` -> null; approved -> the approved text, `canUnlock: true`; done -> the done text, `canUnlock: true`; resolved with `losesApproval(viewer)` (a second person is needed and the viewer may approve now) -> the "locked for you" text, `canUnlock: true`; otherwise null (analyzed; resolved for an author or an unknown viewer; resolved for anyone when no second person is needed).

Examples: `planLock("approved", unknownViewer, false)` -> `{ text: "This plan is approved, so the rows are locked. Changing a row cancels the approval.", canUnlock: true }`; `planLock("approved", unknownViewer, true)` -> null; `planLock("resolved", { isAuthor: false, canEdit: false, canDecide: true, canRun: false }, true)` -> `{ text: "Your role cannot change rows. Ask the author if something has to change.", canUnlock: false }`; `canEditNow("resolved", thatViewer, true)` -> false.

`editOffReason` order: state running -> "You cannot change rows while the checks are running."; `viewer.canEdit === false` -> "Your role cannot change rows."; `planLock(...)` not null -> "The rows are locked. Close this row and press Edit the plan to change it."; no plan -> "Not planned yet. Let Claude plan the checks first."; else null.

`actionsFor` gains an optional input `looking?: boolean` (default false): `resolve` and `save` are false while it is true. Everything else is unchanged.

#### Approval

```ts
// ApprovalSummary keeps today's fields (check, agent, manual, unmatched, byHand, runs) and gains notRead.
export type ApprovalSummary = { check: number; agent: number; manual: number; unmatched: number[]; notRead: number[]; byHand: number; runs: number | null };
export function approvalSummary(rows: readonly ChecklistRow[], resolve: Pick<ResolveStatus, "batches_total"> | null): ApprovalSummary;
export function approvalLines(summary: ApprovalSummary, minutes: [number, number] | null, agent: AgentLimit): string[];   // 3.10, lines 1 to 4
export type UnmatchedItem = { rowNo: number; label: string; kind: "not_found" | "not_read" };
export function unmatchedItems(rows: readonly ChecklistRow[], rowNos: readonly number[]): UnmatchedItem[];
export function unionRows(a: readonly number[], b: readonly number[]): number[];        // sorted, no repeats.  unionRows([3, 9], [12, 3]) -> [3, 9, 12]
export function withoutRows(list: readonly number[], removed: readonly number[]): number[];   // withoutRows([3, 9, 12], [9]) -> [3, 12]
```

`unmatched` follows the server's `unresolved_rows` (`apps/control-plane/application/checklist_execution.py:242-263`): a row counts when its class is check, its kind is one of `checkKinds` and not attribute_literal, no screen has reason kind_not_supported (those rows count in `byHand`; legacy data only), and on a screen that runs (mobile is skipped for a `desktopOnly` kind) the entry is missing or its count is not 1. Use `unmatched` only in state resolved; before that no row has an entry.

`notRead` is the part of `unmatched` where the page was never read: on every screen that runs and whose count is not 1, the entry is missing or `resolveTag(entry).kind` is "not_read". A row with a count of 0 or of 2 or more on any screen, or with a missing setting, is not in `notRead`. So `unmatched.length - notRead.length` is the number of rows with something to fix.

`unmatchedItems(rows, rowNos)`: one item per number, in the given order. `label` = `rowResolveTag(row)?.label ?? ""`; `kind` = "not_read" when the number is in `approvalSummary(rows, null).notRead`, else "not_found"; a number with no row gives `{ rowNo, label: "", kind: "not_found" }`.

Example: rows 3 (desktop count 2), 9 (mobile count 0), 11 (both screens `{ count: null, reason: "resolve_missing" }`) -> `unmatched: [3, 9, 11]`, `notRead: [11]`; `unmatchedItems(rows, [3, 11])` -> `[{ rowNo: 3, label: "2 elements match (desktop)", kind: "not_found" }, { rowNo: 11, label: "Page could not be read", kind: "not_read" }]`.

#### Results

```ts
export const resultLabels: Record<ResultStatus, { label: string; hint: string; tone: Tone }>;   // 2.9
export function codeSentence(code: string): string;   // 2.10; unknown -> "Reason code: {code}"; "agent_task_assessment" -> ""
export function cellNote(cell: ResultCell): string | null;   // codeSentence, then resultWords.reported + clip(detail.message); null when neither
export function agentNote(cell: ResultCell): string | null;  // 2.10 last paragraph; null unless status is agent_advisory
export type RowOutcome = "failed" | "error" | "waiting" | "passed" | "agent" | "by_hand" | "na";
export function rowOutcome(row: ChecklistResultRow): RowOutcome;
// any cell fail -> failed; else any error -> error; else any not_run -> waiting; else any pass -> passed; else any agent_advisory -> agent; else any manual -> by_hand; else na
// rowOutcome({ cells: { desktop: agent_advisory, mobile: manual } }) -> "agent"   (never "passed")
export type RowOutcomeCounts = Record<RowOutcome, number> & { total: number; checks: number };   // checks = rows whose row_class is "check"
export function summarizeRows(rows: readonly ChecklistResultRow[]): RowOutcomeCounts;
export function verdict(counts: RowOutcomeCounts): { tone: Tone; headline: string; detail: string };   // 3.11; the numbers named in `detail` add up to counts.total
export function defaultResultFilter(rows: readonly ChecklistResultRow[]): ResultFilter;   // "problems" when any row is failed or error, else "all"
export function waitingForAgent(rows: readonly ChecklistResultRow[]): number;   // rows with a cell whose detail.code is "rate_limited"
export function agentQueued(rows: readonly ChecklistResultRow[]): number;       // rows with a cell whose status is "not_run" and whose detail.code is "agent_queued"
export type RetryPlan = { retryable: number; repeated: number; notFound: number; cannotRetry: number };   // all four count results (a row has two), not rows
export function retryPlan(results: ChecklistResults | null): RetryPlan;
export function resultsHidden(checklist: Pick<Checklist, "state" | "status_counts">): boolean;
export type MatrixRow = ChecklistResultRow & { id: string; item: string; content: string; page: string; area: string; sentence: string };
export function joinResults(results: ChecklistResults, rows: readonly ChecklistRow[]): MatrixRow[];   // sentence = planSentence(row.plan)
```

`retryPlan` mirrors what `POST /runs { only_failed_batches: true }` does (`apps/control-plane/application/checklist_execution.py:422-456`): the server runs again every part that holds a result with status error and a test name, and sends again the AI rows whose session failed; a result that ended as error without a test name (code `source_rejected`, `checklist_execution.py:609-614`) is not retried, and with only such results the request is refused with `no_failed_batches`.

- `retryable` = results with status "error" that have a `test_name`, or whose row has `row_class` "agent".
- `repeated` = results that have a `test_name` and share their `run_id` with a retryable result (results of one part share one `run_id`), plus the retryable results of AI rows. Always at least `retryable`.
- `notFound` = retryable results whose `detail.code` is "target_unresolved".
- `cannotRetry` = results with status "error", no `test_name`, and a row that is not of class agent.
- `null` results give four zeros.

Example: run A holds r2@desktop (pass), r4@desktop (error, `target_unresolved`), r4@mobile (pass); run B holds r6@desktop (error, `run_timeout`); row 20 has two results with status error, no test name, code `source_rejected` -> `{ retryable: 2, repeated: 4, notFound: 1, cannotRetry: 2 }`.

`resultsHidden(checklist)`: true when `checklist.state` is not running and not done and the values of `checklist.status_counts` add up to more than 0. `status_counts` holds the results of the latest approval (`apps/control-plane/infrastructure/persistence/checklist_repository.py:221-240`), so after an edit of a finished checklist it is not empty and the Results tab can say that results exist but are hidden, also on a cold load and without calling `GET /results`.

`errorCellCount` stays exported (4.9) but no screen uses it any more.

#### Refusals

```ts
export type ReviewErrorView = ErrorView & { code?: string; rowNos?: number[]; settingsLink?: "vision" | "project"; reload?: boolean; openRow?: number };
export function reviewErrorView(error: unknown, options?: { action?: boolean }): ReviewErrorView;   // the table of 3.13
export function analysisFailureText(code: string): string;   // 2.11
```

`settingsLink` is "vision" for vision_policy_disabled, provider_not_claude_cli, dom_transfer_not_accepted; "project" for target_origin_not_allowed; absent for bridge codes. `reload` is true for plan_changed, resolve_stale, invalid_transition, accept_unresolved_invalid. `openRow` is the row number of a plan_rejected. `rowNos` as today.

In 4.5 to 4.8 the file, the export name and the props are binding. Return types are left out on purpose: with the installed React 19 types there is no global `JSX` namespace (`@types/react` 19.2.17), so write no return type, as the existing components do.

### 4.5 Plan components (fe-plan)

All under `apps/dashboard/app/checklists/_components/`.

```ts
// plan-tab.tsx (new): overview, notices, lock notice, Rows section with filters, bulk bar and table. Owns no state; the selection is the page's (3.5).
export function PlanTab(props: {
  idPrefix: string;
  state: ChecklistState;
  rows: ChecklistRow[];
  drafts: Drafts;
  targetUrl: string;                    // for the several-pages notice
  filter: RowFilter;
  onFilterChange: (next: RowFilter) => void;
  editable: boolean;                    // the page passes canEditNow(...) && not busy
  lock: PlanLock | null;                // planLock(...); the button "Edit the plan" only when lock.canUnlock
  onUnlock: () => void;
  onDraftsChange: (next: Drafts) => void;
  onOpenRow: (rowNo: number) => void;
  selected: ReadonlySet<number>;        // ticked row numbers; the page clears them on a filter change, a save and a discard
  onSelectedChange: (next: ReadonlySet<number>) => void;
});

// file-preview.tsx (new)
export function FilePreview(props: { state: "parsed" | "analyzing"; rows: ChecklistRow[] });

// plan-overview.tsx (new), bulk-bar.tsx (new): used by PlanTab only; their props are private to this package.

// review-table.tsx: existing exports keep every existing prop; additions are optional.
export function RowFilters(props: { idPrefix: string; filter: RowFilter; areas: string[]; shown: number; total: number; onChange: (next: RowFilter) => void; pages?: string[]; reasons?: { value: string; label: string }[] });   // the Page select is rendered only when pages has more than one entry; the "Why by hand" select only when reasons is not empty (plan-tab passes `byHandReasonOptions` when `counts.manual > 0`)
export function ReviewTable(props: { rows: ChecklistRow[]; drafts: Drafts; editable: boolean; onClassChange: (row: ChecklistRow, rowClass: RowClass) => void; onOpen: (row: ChecklistRow) => void; selected?: ReadonlySet<number>; onSelectedChange?: (next: Set<number>) => void });

// row-sheet.tsx: existing props stay; additions are optional and default to "feature absent".
export function RowSheet(props: {
  row: ChecklistRow | null;
  plan: RowPlan | null;
  edited: boolean;
  editable: boolean;
  onChange: (row: ChecklistRow, plan: RowPlan) => void;
  onOpenChange: (open: boolean) => void;
  offReason?: string | null;            // editOffReason(...); shown when not editable
  position?: { index: number; total: number; prev: number | null; next: number | null } | null;   // sheetNeighbours(...)
  onGo?: (rowNo: number) => void;       // Previous / Next
  unsaved?: number;                     // changedRows(...).length; 0 hides the Save button
  saveBlocked?: string | null;          // why Save is disabled: the first gap as barWords.gap(n, text), or saveConsequence(state, true) while the search runs; null = enabled
  saving?: boolean;
  onSave?: () => void;
});
```

`PlanTab` computes its list with `visibleRows(rows, drafts, filter)`; the page computes the same list with the same function for `sheetNeighbours`.

### 4.6 Page components (fe-page)

All under `apps/dashboard/app/checklists/_components/`; all new.

```ts
// journey.tsx
export function Journey(props: { steps: JourneyStep[] });
// next-step-card.tsx
export function NextStepCard(props: { guide: Guide; busy: boolean; onAction: (action: GuideAction) => void });   // `aria-live="polite"` is on the inner block with eyebrow, title, lines and progress only, never on the buttons (a modal dialog keeps live regions visible to a screen reader). Specs: find dialog buttons through `page.getByRole("dialog").getByRole("button", { name })`.
// Card counts in state resolved: `cardFoundCounts(rows, summary)` = { notFound, notRead }; notFound is the rows of `summary.unmatched` (without not read) plus the rows the table shows as Not found / Found more than once (so an attribute_literal row that is not found is a fix on the card too, though the approve dialog list follows the server rule and leaves it out).
// unsaved-bar.tsx
export function UnsavedBar(props: {
  count: number;
  consequence: string | null;           // saveConsequence(state, looking)
  becomesAuthor: boolean;               // losesApproval(viewer): a second person is needed and the viewer may approve now
  secondPerson: boolean;                // needsSecondPerson(viewer): picks the form of the before-approval sentence
  gaps: { rowNo: number; text: string }[];
  blocked: boolean;                     // the search is running: Save is disabled, the consequence line is the reason
  saving: boolean;
  onSave: () => void;
  onDiscard: () => void;
  onOpenRow: (rowNo: number) => void;
});
// plan-dialog.tsx
export function PlanDialog(props: { open: boolean; rowCount: number; model: string; targetUrl: string; becomesAuthor: boolean; secondPerson: boolean; busy: boolean; onCancel: () => void; onConfirm: (findAfterPlan: boolean) => void });
// approve-dialog.tsx
export function ApproveDialog(props: {
  open: boolean;
  targetUrl: string;
  lines: string[];                      // approvalLines(summary, minutes, agent)
  unmatched: UnmatchedItem[];           // unmatchedItems(rows, unmatchedNos ?? summary.unmatched)
  listChanged: boolean;
  canRun: boolean;                      // viewer.canRun !== false
  mayEdit: boolean;                     // viewer.canEdit !== false
  secondPerson: boolean;                // needsSecondPerson(viewer): the "you can no longer approve" sentence only when true
  busy: boolean;
  onCancel: () => void;
  onOpenRow: (rowNo: number) => void;
  onApprove: (acceptUnresolved: number[], thenRun: boolean) => void;   // acceptUnresolved = every listed row number when the box is ticked, [] when no row is listed
});
```

### 4.7 Results components (fe-results)

```ts
// results-tab.tsx (new): owns the result filter and the run-again confirmation.
export function ResultsTab(props: {
  apiUrl: string;
  idPrefix: string;
  state: ChecklistState;
  results: ChecklistResults | null;
  rows: ChecklistRow[];
  targetUrl: string;                    // named in the retry line, the run-again text and the AI notice
  earlierHidden: boolean;               // resultsHidden(checklist): which empty state to show outside running and done
  canRun: boolean;                      // viewer.canRun !== false
  secondPerson: boolean;                // needsSecondPerson(viewer): picks the empty text
  busy: boolean;
  groups: number | null;                // results.runs_total
  onRetry: () => void;                  // POST /runs { only_failed_batches: true }
  onRunAgain: () => void;               // POST /runs {}
  onOpenRow: (rowNo: number) => void;   // "See the plan": opens the sheet over this tab, no tab switch
});

// result-matrix.tsx: existing exports keep every existing prop; additions are optional.
export function ResultMatrix(props: { apiUrl: string; rows: MatrixRow[]; planCurrent?: boolean; onOpenRow?: (rowNo: number) => void });
export function ResultSummary(props: { counts: ResultCounts; problemRows?: number; filter?: ResultFilter; onFilterChange?: (next: ResultFilter) => void });
// screenshot-dialog.tsx (new): private to this package.
```

### 4.8 List and upload components (fe-list-upload)

```ts
// upload-dialog.tsx
export function UploadDialog(props: { apiUrl: string; projectId: string; projectName: string; existing: ChecklistSummary[] | null; lastTarget: string | null; secondPerson: boolean; open: boolean; onOpenChange: (open: boolean) => void; onCreated: (checklistId: string) => void });
// map-columns.tsx: props unchanged.
```

Both are used only inside this package.

### 4.9 Compatibility while packages land

- fe-model keeps every name that is exported today, with a compatible type, so that the untouched `[id]/page.tsx`, `review-table.tsx`, `row-sheet.tsx`, `result-matrix.tsx`, `page.tsx`, `upload-dialog.tsx` and `map-columns.tsx` still compile. Words change immediately (the old screens simply show the new words). Compatible means: `RowFilter` gains fields and `noFilter` carries them; `ApprovalSummary` gains `notRead`; `resolveTag` gains `kind`; `ReviewErrorView.settingsLink` becomes `"vision" | "project"` (truthy where it was `true`); `planGap`, `saveConsequence` and `actionsFor` gain optional arguments only; `errorCellCount`, `stateLabels`, `nextStep`, `approvalText`, `humanize` stay exported.
- fe-plan and fe-results keep every existing prop of `RowFilters`, `ReviewTable`, `RowSheet`, `ResultMatrix`, `ResultSummary`; new props are optional.
- fe-page replaces the last uses and then nothing calls `stateLabels`, `nextStep`, `approvalText`, `humanize`, `errorCellCount` from a screen.

## 5. Selector contract

UI packages implement these; qa-specs relies on them and on nothing else. "name" is the accessible name. Exact texts are in section 3.

| Where | Element | Selector |
|---|---|---|
| List | page title | `heading` level 1 "Checklists" |
| List | upload button | `button` name "Upload checklist" (exact) |
| List | project | `combobox` label "Project" |
| List | table | the only `table` on the page, caption "Checklists of the selected project" |
| List | checklist link | `link` name = sheet name (exact), href `/checklists/{id}` |
| List | file name | `data-testid="checklist-filename"` |
| List | status, next step | text of 2.2 and 3.1 inside the row |
| List | empty | `region` "Empty state" containing "No checklists yet" |
| Upload | dialog | `dialog` name "Upload a checklist" |
| Upload | project line | `data-testid="upload-project"` |
| Upload | address | `textbox` label "Page to check"; website buttons `button` name "Use {origin}" |
| Upload | no website | `alert` containing "This project has no website it may test yet"; `link` "Open project settings" (href `/agent?settings=project`) |
| Upload | file | label "Checklist file" |
| Upload | sheet and columns | labels (all exact) "Sheet", "Page (optional)", "Area (optional)", "Item", "What to check", "Text on the page (optional)", "Desktop result", "Mobile result"; exactly 8 `combobox` in the dialog. Do not match the Page column with /^Page/: the field "Page to check" starts with the same word |
| Upload | boxes | `checkbox` name (exact) "Send the text of these rows to Claude and start planning now"; `checkbox` name (exact) "When the plan is ready, also open the page and look for the buttons, links and texts the checks need". The hints are not part of these names |
| Upload | buttons | `button` "Cancel"; `button` "Create checklist" or "Create and plan with Claude" |
| Upload | refusal | `alert` containing the title; duplicate: `link` name "Open {sheet} ({status})", `button` "Use this file again" |
| Page | title | `heading` level 1 = sheet name (exact) |
| Page | status badge | `data-testid="checklist-status"`; it is inside a `header` element and its exact text occurs once in all `header` elements |
| Page | journey | `navigation` name "Checklist steps"; steps `data-testid="journey-step-{key}"` with `data-status` = "done", "current" or "todo"; the current one has `aria-current="step"` |
| Page | card | `region` name "Next step"; title = `heading` level 2; eyebrow `data-testid="next-step-eyebrow"`; lines `data-testid="next-step-lines"` (one element that holds all lines); primary `data-testid="next-step-primary"` (a `button`, or a `link` in state done); secondary buttons by name: /^Review the \d+ rows? that needs? a fix$/, /^Show the \d+ rows? worth a look$/, /^Show the \d+ automatic checks?$/, "Check again", "Copy link"; progress `progressbar` name "Analysis progress" / "Resolve progress" / "Run progress"; progress text `data-testid="next-step-progress"` |
| Page | refusal | `alert` with `data-testid="checklist-notice"`; buttons "Reload", "Fix row {n}"; links "Open Vision settings", "Open project settings" |
| Page | tabs | `tablist` name "Checklist views"; `tab` name "Plan ({N})"; `tab` name "Results"; the active one has `aria-selected="true"` |
| Page | file preview | `region` name "Rows read from your file"; `button` "Show all {N} rows" |
| Plan | overview | `region` name "What Claude planned"; `button` names "Automatic check: {n} rows", "AI suggestion: {n} rows", "By hand: {n} rows", "Needs a look: {n} rows" (with 1: "... 1 row"), each with `aria-pressed` |
| Plan | notices | `data-testid="by-hand-note"`; `data-testid="pages-note"` |
| Plan | lock | `data-testid="plan-lock"` holding the text; inside it `button` "Edit the plan" only when the rows can be unlocked |
| Plan | filters | `group` "Filter rows"; `searchbox` "Search rows"; `combobox` "How it is checked" (exact; values all, check, agent, manual); `combobox` "Page" (exact; only when the rows name more than one page; values "" and the page names); `combobox` "Area" (exact); `combobox` "Why by hand" (exact; only when at least one row is By hand; values "" and the reason codes, e.g. agent_task_mutating); `checkbox` "Needs a look"; `combobox` "Order" (values attention, file); count `data-testid="rows-shown"` with text /^Showing \d+ of \d+ rows$/; `button` "Clear filters" |
| Plan | bulk | `checkbox` "Select all {n} rows shown"; `combobox` "Change to" (values manual, agent); `combobox` "Reason"; `button` "Apply to {n} rows" (one: "Apply to 1 row") |
| Plan | table | `table` caption "Rows of the checklist and how each will be checked"; rows `tr[data-row-id]` in the order shown; per row a native `select` with `aria-label` "How row {n} is checked" (values check, agent, manual), `checkbox` "Select row {n}", `button` "Open row {n}" (exact), `data-testid="row-sentence-{n}"`, `data-testid="row-unsaved-{n}"`; every `select`, `input` and `button` inside a `table` has an `aria-label` matching /row \d+/i |
| Bar | region | `region` name "Unsaved changes"; the text "{n} unsaved change(s)" occurs in exactly one element of the page and nowhere when nothing is unsaved; `button` "Save changes ({n})" (the only button whose name starts with "Save changes"; disabled while a row has a gap and while the search runs); `button` "Discard changes"; `button` "Fix row {n}" |
| Sheet | dialog | `dialog` name "Row {n}" |
| Sheet | found | `data-testid="matched-desktop"`, `"matched-mobile"`; inside: the tag text, the sentence, a `summary` "Technical details", one `code` element of at most 200 characters |
| Sheet | controls | by `aria-label` "{label}, row {n}": "How is this row checked?", "What must be true?" (values = kind codes), "Find it by" (values = way codes), "Kind of element", "Other kind", "Words on it", "Text", "Image description", "Label of the field", "Id", each setting label of 2.6 (the network request field is a `select` whose option values are the request addresses when the row has any), "What should the AI agent try?", "Why is this checked by hand?" |
| Sheet | footer | `button` "Previous row", `button` "Next row", `button` "Save all changes ({n})", text "Not saved yet." |
| Plan dialog | | `dialog` name "Send your checklist text to Claude?"; `checkbox` (exact) "When the plan is ready, also open the page and look for the buttons, links and texts the checks need"; `button` "Cancel"; `button` "Send and plan the checks" |
| Approve dialog | | `dialog` name "Approve this plan?"; `data-testid="approve-lines"`; `data-testid="approve-blocked"` (the line that says why the approve buttons are off, present only while rows are listed and the box is unticked); `data-testid="approve-unmatched"` containing `data-testid="approve-not-found"` and/or `data-testid="approve-not-read"`; `button` "See row {n}"; `checkbox` "Run these {t} rows anyway" (one: "Run this row anyway"); `button` "Cancel", "Approve only", "Approve and run the checks", or "Approve plan" |
| Confirm dialogs | | `dialog` named by the title: "Discard your changes?", "Save and give up approving?", "Save and cancel the approval?", "Save and start a new review?", "Run all checks again?" |
| Results | section | `region` name "Results"; `data-testid="results-verdict"`; `data-testid="passed-count"`; outside running and done: `region` "Empty state" containing "No results yet" or "Results are hidden" |
| Results | counts | `list` name "Result counts" with `button` names "Failed or could not check: {n}" and "{status label}: {n}" |
| Results | filter | `combobox` "Show" (exact; values all, problems, and the seven statuses) |
| Results | actions | `button` "Retry the checks that did not finish"; `data-testid="retry-line"`; `button` "Run everything again" |
| Results | matrix | `table` caption "Result of every row on desktop and mobile"; cells `[data-status]`; `img` alt "Screenshot of row {n} on {viewport}"; `button` "Enlarge screenshot of row {n} on {viewport}"; `link` "Run details of row {n} on {viewport}" (href `/runs/{id}`); `link` "What the AI agent did for row {n}" (href `/agent?vision={id}`); `button` "See the plan of row {n}" |
| Results | screenshot | `dialog` name "Row {n} on desktop (1280x720): {label}" or "Row {n} on mobile (390x844): {label}"; `img` alt "Large screenshot of row {n} on {viewport}" |
| Download | | `link` name "Download the filled file" inside region "Next step", href ending `/api/v1/checklists/{id}/export.xlsx` |
| States | | `region` "Loading state" containing "Loading checklist" / "Loading checklists"; `alert` "Error state"; `link` "Back to checklists" |
| Toasts | | the text of 3.12 inside `[data-sonner-toast]`; they sit at the top centre and never over the region "Unsaved changes" |
| Agent page | | `/agent?settings=vision` opens the `details` whose summary is "Vision settings"; `/agent?settings=project` opens "Project settings" |

Kept on purpose: the h1 = sheet name, native selects for the class, option values check / agent / manual, "Showing {x} of {y} rows", the table captions, `data-status`, `passed-count`, `matched-{viewport}`, "Result counts", "Show", the screenshot `alt`, "Approve plan" (card), "Run on desktop and mobile", "Approve this plan?", "Upload a checklist", "Checklist file", "Sheet", "Item", "Desktop result", "Mobile result", "Create checklist", "Choose a column.", "File too large", "Not available".

## 6. Work packages

| Package | Agent | Owned files (exclusive) | Depends on |
|---|---|---|---|
| be-viewer | be-developer | `apps/control-plane/api/v1/routes/checklists.py`, `apps/control-plane/application/checklist_upload.py`, `apps/control-plane/application/checklist_execution.py` (the author rule only), `apps/control-plane/infrastructure/persistence/checklist_repository.py` (one added read method), `tests/test_checklist_routes.py`, `tests/test_checklist_runs_routes.py`, `tests/test_checklist_upload.py` | none |
| fe-model | fe-developer | every `apps/dashboard/app/checklist-*.ts` (today: `checklist-types.ts`, `checklist-api.ts`, `checklist-model.ts`, `checklist-model.test.ts`, `checklist-review-model.ts`, `checklist-review-model.test.ts`; new: `checklist-storage.ts`, `checklist-storage.test.ts`, optional split files), `apps/dashboard/app/components/data-table.tsx` | none |
| fe-list-upload | fe-developer | `apps/dashboard/app/checklists/page.tsx`, `apps/dashboard/app/checklists/_components/upload-dialog.tsx`, `apps/dashboard/app/checklists/_components/map-columns.tsx`, `apps/dashboard/app/page.tsx` | fe-model |
| fe-plan | fe-developer | `apps/dashboard/app/checklists/_components/review-table.tsx`, `row-sheet.tsx`, new `plan-tab.tsx`, `plan-overview.tsx`, `bulk-bar.tsx`, `file-preview.tsx` (same folder) | fe-model |
| fe-results | fe-developer | `apps/dashboard/app/checklists/_components/result-matrix.tsx`, new `results-tab.tsx`, `screenshot-dialog.tsx` (same folder) | fe-model |
| fe-page | fe-developer | `apps/dashboard/app/checklists/[id]/page.tsx`, new `apps/dashboard/app/checklists/_components/journey.tsx`, `next-step-card.tsx`, `unsaved-bar.tsx`, `plan-dialog.tsx`, `approve-dialog.tsx`, and `apps/dashboard/app/vision-dashboard.tsx` (the settings deep link only) | fe-model, fe-plan, fe-results (be-viewer for the live stack only) |
| qa-specs | qa | `workers/playwright/src/fixtures/checklist-api-mock.ts`, `workers/playwright/src/checklist-dashboard.spec.ts`, `workers/playwright/src/checklist-upload.spec.ts`, `workers/playwright/src/checklist-upload-qa.spec.ts`, `docs/graphs/checklist-dashboard.md` and whatever else `hgraph sync` rewrites under `docs/graphs/`, `plan/20261201-2152-checklist-ux/harness/` (written in the plan stage; read-only for every other package), `plan/20261201-2152-checklist-ux/qa/` except `qa/dev-screens/` | all others |

Every UI package writes its harness pictures under `plan/20261201-2152-checklist-ux/qa/dev-screens/` with `HARNESS_TAG` set to its own package name. The tag is part of each file name, so a file there belongs to the package named in it and no two packages write the same file. They are throw-away.

Order: be-viewer and fe-model in parallel. Then fe-list-upload, fe-plan, fe-results in parallel. Then fe-page. Then qa-specs.

How the order works in ONE shared working tree (nothing is committed, see the rules at the top):

- Gate 1, before any of the three parallel packages starts: with fe-model done, the three dashboard commands of section 7 exit 0.
- The three parallel packages touch disjoint files and none imports from another. While they run, `tsc --noEmit` and `eslint .` cover the whole dashboard and may show an error in a file another package is still writing. A parallel package is done when: the unit tests pass; `eslint` on its own files exits 0; `tsc --noEmit` reports no error in a file it owns. Errors elsewhere are copied into the report with the file path, not fixed.
- Gate 2, before fe-page starts: fe-page runs the three commands first. All three must exit 0. If not, it stops and reports which file is red; it does not repair another package's file.
- Gate 3, before qa-specs starts: the same three commands exit 0.
- If the tool that schedules the packages cannot tell "error in my file" from "error in another file", it runs the three parallel packages one after another (fe-plan, fe-results, fe-list-upload); nothing else in this plan changes.
- fe-model and qa-specs are the two large packages and both are on the critical path. They are not split (the package list is fixed), but each has an internal order in its own file so that a partial result is usable.

Shared components that are NOT changed by anyone: `confirm-dialog.tsx`, `status-badge.tsx`, `states.tsx`, `section.tsx`, `page-header.tsx`, `agent-ui.tsx`, `apps/dashboard/app/layout.tsx`, everything under `apps/dashboard/components/ui/`.

## 7. Verification

pnpm is not on PATH on this machine; run the tools through node.

Dashboard, from `apps/dashboard/` (every frontend package, after its change):

```bash
node --experimental-strip-types --test
node node_modules/typescript/bin/tsc --noEmit --incremental false
node ../../node_modules/eslint/bin/eslint.js .
```

Before this work: 112 unit tests pass, tsc and eslint exit 0. A parallel package may run eslint on its own files only: `node ../../node_modules/eslint/bin/eslint.js <its files>`.

Backend, from `auto-at-ui/` (be-viewer):

```bash
uv run ruff check .
CODEX_BRIDGE_ENABLED=false uv run pytest tests/test_checklist_routes.py tests/test_checklist_runs_routes.py tests/test_checklist_upload.py tests/test_checklist_execution.py --basetemp=.pytest-artifacts/tmp-checklist-ux -p no:cacheprovider
```

These tests need the disposable PostgreSQL fixture and SKIP silently without it. Start it first (`docker run --rm -d --name agent-task-fixture-postgres -e POSTGRES_PASSWORD=vision-fixture-only -p 127.0.0.1:55437:5432 postgres:17-alpine`) and report the number of skipped tests; a run with skips proves nothing. On this machine host port 55437 has been unreachable before; if so, run pytest in a container that shares the database container's network.

### 7.1 Looking at a screen: the harness (every UI package)

`next dev` proxies `/api/*` to `CONTROL_PLANE_INTERNAL_URL`, by default the local control plane on 127.0.0.1:7000 (`apps/dashboard/next.config.mjs:3-6`). That stack is running and holds the owner's checklist, which targets a production site. Opening a real checklist page calls `GET /resolve` or `GET /results` (both write) and puts a run one click away. Therefore:

- Nobody starts `next dev` by hand, and nobody opens `localhost:3000` (the running container) to look at a checklist.
- The only way to look at a screen is the harness in `plan/20261201-2152-checklist-ux/harness/` (`pw-harness.config.cjs`, `screens.spec.ts`, `package.json`). It starts its own dev server on port 3108 with `CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9` and `NEXT_PUBLIC_CONTROL_PLANE_URL=` (empty), so a request the mock did not answer is refused by the operating system and can never reach the local stack. It never reuses a running server (`reuseExistingServer: false`), because only a server it started is known to carry that setting. In the browser every `/api/v1/*` request is answered by `workers/playwright/src/fixtures/checklist-api-mock.ts`, and every request to another origin is aborted and written to the log.
- It opens a named scene at 1280x720 and 390x844, fails when opening the scene sends anything but GET requests, runs optional steps, and writes a full-page picture and the request log.

From `workers/playwright/` (bash; in PowerShell set each variable with `$env:NAME = "value"` first):

```bash
HARNESS_SCENE=resolved-author HARNESS_TAG=fe-page node node_modules/@playwright/test/cli.js test --config ../../plan/20261201-2152-checklist-ux/harness/pw-harness.config.cjs
HARNESS_SCENE=analyzed HARNESS_TAG=fe-plan HARNESS_DO="click:button:Open row 3;;shot:sheet;;click:button:Next row" node node_modules/@playwright/test/cli.js test --config ../../plan/20261201-2152-checklist-ux/harness/pw-harness.config.cjs
```

Scenes: `list`, `list-empty`, `upload`, `upload-two-sites`, `parsed`, `parsed-ready`, `parsed-blocked`, `parsed-failed`, `parsed-viewer`, `analyzing`, `analyzed`, `analyzed-looking`, `resolved`, `resolved-author`, `resolved-approver`, `resolved-approver-problems`, `resolved-reviewer`, `resolved-viewer`, `approved`, `approved-cannot-run`, `running`, `done`; `all` runs every one. Steps (`HARNESS_DO`, separated by `;;`): `click:<role>:<name>`, `check:<checkbox name>`, `fill:<label>=<text>`, `select:<label>=<option value>`, `file:<label>`, `wait:<ms>`, `shot:<suffix>`. Pictures and logs go to `plan/20261201-2152-checklist-ux/qa/dev-screens/` (`<scene>-<tag>-<width>.png`, `.requests.txt`); look at two pictures per tool call at most.

Rules: port 3108 is shared. If the run fails because the port is in use, another package is using the harness: wait a minute and run again; never change the port and never reuse a server. The harness answers the viewer block, Claude readiness and the project policy itself, so it works before qa-specs extends the mock. It was written in the plan stage and loaded with `--list` (22 scenes at two sizes); it was NOT run against a browser. The first UI package runs `HARNESS_SCENE=list,parsed` on the unchanged page before it edits anything; if the harness itself is broken, copy the folder outside the repo, fix the copy, use the copy, and report the fix (the folder belongs to qa-specs).

### 7.2 Playwright specs (qa-specs)

The way phases 8 and 11 ran it: there is no Playwright config in the repo and the running container on :3000 is a production build that is stale after any edit. Write this config OUTSIDE the repo (any temp folder) as `pw-checklist.config.cjs`:

```js
const root = "D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui";
module.exports = {
  testDir: `${root}/workers/playwright/src`,
  testMatch: process.env.SPEC_MATCH || "checklist-{dashboard,upload,upload-qa}.spec.ts",
  timeout: 90000,
  workers: 2,
  reporter: "line",
  outputDir: `${__dirname}/pw-results`,
  webServer: { command: "node node_modules/next/dist/bin/next dev -p 3108", cwd: `${root}/apps/dashboard`, url: "http://127.0.0.1:3108/checklists", reuseExistingServer: false, timeout: 240000, env: { NEXT_TELEMETRY_DISABLED: "1", CONTROL_PLANE_INTERNAL_URL: "http://127.0.0.1:9", NEXT_PUBLIC_CONTROL_PLANE_URL: "" } },
};
```

`CONTROL_PLANE_INTERNAL_URL` and `reuseExistingServer: false` are not optional: they are what keeps an unmocked request away from the local stack.

Then from `workers/playwright/`:

```bash
node node_modules/typescript/bin/tsc --noEmit
node ../../node_modules/eslint/bin/eslint.js src/checklist-dashboard.spec.ts src/checklist-upload.spec.ts src/checklist-upload-qa.spec.ts src/fixtures/checklist-api-mock.ts
VISION_DASHBOARD_URL=http://127.0.0.1:3108 node node_modules/@playwright/test/cli.js test --config <absolute path>/pw-checklist.config.cjs
VISION_DASHBOARD_URL=http://127.0.0.1:3108 SPEC_MATCH="vision-dashboard.spec.ts" node node_modules/@playwright/test/cli.js test --config <absolute path>/pw-checklist.config.cjs
```

The specs replace every `/api/v1/*` request in the browser with `fixtures/checklist-api-mock.ts`; the control plane is never called and no site is opened. Before this work: 81 tests, 0 skipped. The fourth command is needed because `vision-dashboard.tsx` changes.

Graph, from `auto-at-ui/` (new files were added under `app/checklists` and `app/checklist-*.ts`):

```bash
hgraph sync checklist-dashboard --apply
hgraph check
```

Screenshots (qa-specs), mocked control plane, each at 1280x720 (prefix `d-`) and 390x844 (prefix `m-`), saved under `plan/20261201-2152-checklist-ux/qa/screens/`: 01 list with items, 02 list empty, 03 upload before a file, 04 upload mapped with both boxes ticked, 05 upload same file again, 06 parsed ready, 07 parsed blocked (Claude not ready), 08 plan dialog, 09 analyzing, 10 analyzed plan tab, 11 analyzed while looking, 12 row sheet of an automatic check, 13 row sheet of a row not found, 14 unsaved bar with one incomplete row and a toast showing, 15 bulk bar with a selection right after Apply (toast showing), 16 resolved as author, 17 resolved as approver (locked rows), 18 approve dialog with rows not found and a row whose page could not be read, 19 approved, 20 running, 21 done results tab, 22 enlarged screenshot, 23 a refusal alert, 24 resolved as a person whose role cannot edit (role Reviewer), 25 results hidden after an edit.

Never in any verification: open or request mongchiton.vn or another production site; touch `http://localhost:1000`; start an analysis, a find-the-elements run, a checklist run or an approval on the local stack; start `next dev` without `CONTROL_PLANE_INTERNAL_URL=http://127.0.0.1:9`.

## 8. Dropped, open questions, debts

### 8.1 Questions for the owner (in this order)

1. ANSWERED by D16 (2026-12-02): one person may approve their own plan. "A second person must approve" is the deployment setting `checklist_require_second_approver`, off by default; the screens read it from `viewer.second_person_required` and the list answer's `second_person_required` (no field = required). Both forms of every sentence are in 3.1 to 3.11.
2. Rows are read only when a result cell already has text (`apps/control-plane/domain/checklist.py:83-90`); a fresh checklist with empty result columns is refused. Changing it alters acceptance criterion 1 of the original plan. This fix only says it earlier (before the file is chosen, 3.2 item 4) and explains the way out (type a dash).
3. "Approve and run the checks" is the primary button of the approve dialog (decision D9), so the second person, who may not own the website, starts the run with the default button. The dialog names the website next to the buttons. Should "Approve only" be the default?
4. The AI agent takes 5 rows per run on this stack (33 AI rows in the owner's file need seven runs, and each "Run everything again" repeats every automatic check on the website). The screens now say this before the click; sending only the remaining AI rows needs backend work.

### 8.2 Dropped, and why

| What | Findings | Why |
|---|---|---|
| Changing which rows are read (rows with two empty result cells are skipped, a blank checklist is refused) | J09, BE-02 (the rule itself) | Question 2 above. The dialog states the rule before the file is chosen, the refusal has its own title and advice, and skipped rows are reported. |
| One person approving their own plan, also in a demo; "Sign out and switch account" | J01 (demo part) | Question 1 above. The author gets a hand-over step instead. |
| Planning again after "Plan ready to review", or only the rows Claude failed on | J11 (part), BE-16 | Needs a new state-machine edge (`domain/checklist.py:134-142`). Failures are now worded with who fixes them, and rows Claude failed on are counted and named. |
| Repeating a failed find-the-elements run for the same plan; trying one description alone | J12, BE-12, F10 (backend parts) | Runs are keyed by plan hash (`application/checklist_resolve.py:196-199, 264-281`); needs backend work. The screens now tell the truth about it: the row says the page could not be read, that nothing has to be changed and that the check looks again when it runs; the approve dialog lists such rows apart with that sentence. |
| Sending the AI-agent rows left over by the per-run limit without repeating every check | J15, BE-10 (backend part) | Question 4 above. The card, the approve dialog and the results notice state the limit and what "Run everything again" repeats. |
| Showing earlier results after an edit | F05, J04, BE-13 (that suggestion) | D8 chose a warning before the save instead. `GET /results` is not a pure read. The Results tab now says "Results are hidden" instead of "No results yet" (from `status_counts`, a pure read). |
| Delete, rename, change the page address of a checklist; a second sheet of the same file | J07, F16, BE-09 (parts), BE-19 | No endpoint; rename and archive need a migration. Stopgap until delete exists: the dialog links to the existing checklist and says how to upload a changed copy; a file that no checklist uses can be used again. |
| A reviewer queue, a checklist section on Reviews, assigning or notifying a reviewer, author names | J02, BE-05 (parts), F22, J19 | No tenant-wide list endpoint, no storage for assignment, id-to-email is tenant-admin only. Given instead: "Copy link for the second person", the list's status and next step, the file name, the remembered project. |
| "Send back with a note" | F21 | The API stores a rejection reason but no read returns it. |
| A picture of the matched element | V-10 (part) | Resolve runs keep no artifacts. The sheet shows what was found first, in sentences. |
| Sample data rows in the upload preview; choosing another heading row; remembering the column choice | V-16 (part), BE-15, J18 | Backend work, or out of the bounded dialog change. |
| A single result column | BE-20 | Contract and export change. The dialog states that two are needed. |
| Paging, grouping or virtualising the rows | V-05 (part) | Declared non-goal; the specs count all rows. The page is shortened by tabs, the overview filters, "needs a look first", search and the worklist in the row sheet. |
| Download through fetch with the export warnings | J16, BE-14 | Minor; independent of the guided flow. The link stays a plain link. |
| The viewer block on list items ("Needs your approval" in the list) | part of V-15 | Would need the author set for every listed checklist. The list shows who acts in general words; the page is exact. |
| Rewording "control plane" in the shared loading sentence and other areas | F24 | `components/states.tsx` is shared with every area. Checklist-owned messages no longer use the word. |
| Automatic start of the search after a save, or on page open | J13 (that suggestion) | D3 and production safety. |
| A warning in the approve dialog when the project lets the AI agent send forms ("This is a test environment I own") | critic N-31 | The checklist answer carries no project id, so the page cannot read the project policy. The task hint in the row sheet states the condition instead (3.6). |
| Showing the slider time in seconds; elapsed time next to the planning estimate | critic N-30, N-22 (parts) | A unit conversion inside `setParam` risks wrong stored values; the planning answer carries no start time. The field label and hint say milliseconds with an example. |
| Splitting fe-model and qa-specs into more packages | critic T-19 | The package list is fixed for this plan. Both files give an internal order instead. |

### 8.3 Backend debts found while writing this plan (not built here)

- A save during a running search leaves its queued runs alive (`application/checklist_analysis.py:283-298` cancels nothing). The page now disables Save while the search runs, which closes the path from one browser tab; another tab or another person can still do it.
- `analyzed -> resolved` and `running -> done` happen only inside a GET (`checklist_resolve.py:339-343`, `checklist_execution.py:496-502`), so the list cannot show that work has finished until somebody opens the checklist.
- `DELETE /uploads/{id}` does not check for checklists (`application/checklist_upload.py:137-149`). The dialog reads the list again right before the delete; a few milliseconds of race remain.
- `agent_loop_enabled` in `GET /vision/policy` reports one of the two flags the checklist needs (`api/v1/routes/vision.py:315` against `checklist_agent_rows.py:233`).
