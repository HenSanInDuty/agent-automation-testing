import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import type { VisionPolicy, VisionProvider } from "../generation-types";
import { agentStepView, blockedReasonMessage, codexReadinessLabel, engineRequestFields, explorationEngine, hasImageConsent, hasUnsavedVisionPolicy, hasVisionConsent, screenshotDisclosure, switchVisionProvider, visionConfirmation, visionDisclosure, visionFailureMessage, visionProviderLabel, visionStopMessage } from "./vision-provider-model.ts";

const saved: VisionPolicy = { enabled: true, provider: "huggingface", model: "custom/hf-model", raw_screenshot_transfer_accepted: true, max_steps: 3, max_screenshot_bytes: 1000, max_session_seconds: 120, max_cost_usd: 0, max_requests_per_minute: 5 };
const gemini: VisionProvider = { id: "gemini", display_name: "Gehihi (Google Gemini)", models: [{ id: "gemini-3.8-flash", display_name: "gemini-3.8-flash" }], configured: true, supports_inline_images: true };
const codex: VisionProvider = { id: "codex_cli", display_name: "Codex (existing account)", models: [{ id: "gpt-6-luna", display_name: "gpt-6-luna" }], configured: true, supports_inline_images: true,
  bridge_readiness: { configured: true, online: true, authenticated: true, capabilities_qualified: true, model_access: "unverified", failure_code: null } };

test("Codex DOM-only consent is independent and switching recipients resets both", () => {
  const reset = switchVisionProvider(saved, codex);
  assert.equal(hasVisionConsent(reset), false);
  assert.equal(hasImageConsent(reset), false);
  const accepted = { ...reset, enabled: true, codex: { ...reset.codex!, dom_transfer_accepted: true, dom_transfer_provider: "codex_cli" as const }, input_policy_fingerprint: "a".repeat(64) };
  assert.equal(hasVisionConsent(accepted), true);
  assert.equal(hasImageConsent(accepted), false);
  assert.match(visionDisclosure(accepted), /Screenshot transfer is disabled/);
  assert.match(visionDisclosure(accepted), /does not mean offline/);
  assert.deepEqual(visionConfirmation(accepted), { expected_provider: "codex_cli", expected_model: "gpt-6-luna", expected_input_policy_fingerprint: "a".repeat(64) });
  assert.equal(hasUnsavedVisionPolicy(accepted, structuredClone(accepted)), false);
  const changed = switchVisionProvider(accepted, gemini);
  assert.equal(changed.codex, null);
  assert.equal(changed.input_policy_fingerprint, null);
  assert.equal(changed.enabled, false);
});

test("Codex readiness distinguishes connection, login, compatibility, model access and busy", () => {
  assert.match(codexReadinessLabel(codex), /ready; model access unverified/);
  for (const [change, expected] of [
    [{ online: false }, /disconnected/], [{ authenticated: false }, /login required/],
    [{ capabilities_qualified: false }, /compatible CLI/], [{ model_access: "unavailable" }, /model unavailable/],
    [{ busy: true }, /busy/], [{ model_access: "available" }, /bridge ready/],
  ] as const) assert.match(codexReadinessLabel({ ...codex, bridge_readiness: { ...codex.bridge_readiness!, ...change } }), expected);
  for (const reason of ["bridge_login_required", "bridge_stale_result", "bridge_interrupted", "bridge_cleanup_pending", "image_consent_required", "step_limit", "exploration_call_limit", "exploration_coverage_incomplete"]) assert.ok(visionFailureMessage(reason));
});

test("switching recipient resets consent, enablement and model without changing saved policy", () => {
  const draft = switchVisionProvider(saved, gemini);
  assert.equal(draft.model, "gemini-3.8-flash");
  assert.equal(draft.enabled, false);
  assert.equal(draft.raw_screenshot_transfer_accepted, false);
  assert.equal(draft.raw_screenshot_transfer_provider, null);
  assert.equal(hasUnsavedVisionPolicy(saved, draft), true);
  assert.equal(saved.model, "custom/hf-model");
  assert.equal(hasVisionConsent(saved), true);
  assert.equal(hasVisionConsent({ ...draft, raw_screenshot_transfer_accepted: true }), false);
  assert.equal(hasVisionConsent({ ...draft, raw_screenshot_transfer_accepted: true, raw_screenshot_transfer_provider: "gemini" }), true);
});

test("confirmation freezes saved recipient through unsaved edits or failed save", () => {
  const snapshot = visionConfirmation(saved);
  const draft = switchVisionProvider(saved, gemini);
  assert.deepEqual(snapshot, { expected_provider: "huggingface", expected_model: "custom/hf-model" });
  assert.deepEqual(visionConfirmation(saved), snapshot);
  assert.notDeepEqual(visionConfirmation(draft), snapshot);
  assert.equal(hasUnsavedVisionPolicy(saved, { ...saved }), false);
  assert.equal(switchVisionProvider(draft, gemini), draft);
});

test("recipient labels and error messages do not expose arbitrary provider diagnostics", () => {
  assert.equal(visionProviderLabel("gemini"), "Gehihi (Google Gemini)");
  assert.equal(visionProviderLabel("secret-like unknown value"), "Unknown Vision provider");
  assert.equal(visionProviderLabel("constructor"), "Unknown Vision provider");
  assert.match(screenshotDisclosure("gemini"), /sent to Google/);
  assert.match(screenshotDisclosure("gemini"), /data-use conditions/);
  assert.equal(visionProviderLabel("claude_cli"), "Claude (claude -p, existing account)");
  assert.match(screenshotDisclosure("claude_cli"), /sent to Anthropic/);
  assert.match(screenshotDisclosure("codex_cli"), /sent to OpenAI/);
  for (const code of ["provider_not_configured", "provider_auth_failed", "provider_billing_required", "provider_rate_limited", "provider_model_unavailable", "provider_timeout", "model_output_invalid", "policy_disabled", "model_unavailable", "image_delivery_auth_required", "worker_state_unavailable", "session_timeout"]) assert.ok(visionFailureMessage(code));
  assert.equal(visionFailureMessage("arbitrary provider body"), undefined);
  assert.equal(visionFailureMessage("__proto__"), undefined);
});

test("claude_cli uses the DOM-first bridge consent bound to its own provider", () => {
  const claude: VisionProvider = { id: "claude_cli", display_name: "Claude", models: [{ id: "claude-opus-5-5", display_name: "claude-opus-5-5" }], configured: true, supports_inline_images: false };
  const draft = switchVisionProvider(saved, claude);
  assert.equal(draft.model, "claude-opus-5-5");
  assert.equal(draft.codex?.input_mode, "dom_first");
  assert.equal(hasVisionConsent(draft), false);
  const accepted = { ...draft, codex: { ...draft.codex!, dom_transfer_accepted: true, dom_transfer_provider: "claude_cli" as const } };
  assert.equal(hasVisionConsent(accepted), true);
  assert.equal(hasVisionConsent({ ...accepted, codex: { ...accepted.codex, dom_transfer_provider: "codex_cli" as const } }), false);
  assert.match(visionDisclosure(accepted), /Anthropic using the existing Claude Code account/);
});

const agentCodes = ["stale_ref", "invalid_ref", "origin_blocked", "sensitive_action_blocked", "action_kind_blocked", "ineligible_target", "batch_stopped", "agent_step_limit", "agent_done", "agent_stopped"];

test("agent-loop reason codes map to their own copy, not the generic fallback", () => {
  const messages = agentCodes.map((code) => visionFailureMessage(code));
  for (const message of messages) assert.ok(message);
  assert.equal(new Set(messages).size, agentCodes.length);
  assert.match(visionFailureMessage("stale_ref")!, /page changed/);
  assert.match(visionFailureMessage("sensitive_action_blocked")!, /No text was typed/);
});

test("unknown or hostile skipped reasons fall back to a bounded, non-generic line", () => {
  assert.equal(blockedReasonMessage(undefined), "Skipped before it was sent to the browser.");
  assert.equal(blockedReasonMessage(""), "Skipped before it was sent to the browser.");
  assert.equal(blockedReasonMessage("future_new_code"), "Skipped (future new code).");
  assert.notEqual(blockedReasonMessage("future_new_code"), blockedReasonMessage("stale_ref"));
  assert.match(blockedReasonMessage("__proto__"), /^Skipped \(/);
  assert.equal(blockedReasonMessage("x".repeat(500)).length, "Skipped ()." .length + 80);
});

test("agent step view is absent without a step and renders three fields for a step", () => {
  assert.equal(agentStepView({} as never), null);
  assert.equal(agentStepView({ agent_step: null } as never), null);
  assert.deepEqual(agentStepView({ agent_step: {} } as never), { previous: "Not recorded", memory: "Not recorded", next: "Not recorded", blocked: [] });
  const view = agentStepView({ agent_step: { step_index: 1, evaluation_previous_goal: "  Đã mở trang sản phẩm  ", memory: "   ", next_goal: "y".repeat(2000),
    skipped_actions: [{ index: 2, kind: "click", skipped_reason: "stale_ref" }, { index: 3, kind: "type", skipped_reason: "future_code" }] } } as never);
  assert.ok(view);
  assert.equal(view.previous, "Đã mở trang sản phẩm");
  assert.equal(view.memory, "Not recorded");
  assert.equal(view.next.length, 601);
  assert.ok(view.next.endsWith("…"));
  assert.match(view.blocked[0], /^click: The page changed after the agent chose this element/);
  assert.equal(view.blocked[1], "type: Skipped (future code).");
  const longKind = agentStepView({ agent_step: { step_index: 2, evaluation_previous_goal: "", memory: "", next_goal: "", skipped_actions: [{ kind: "k".repeat(200), skipped_reason: "agent_done" }] } } as never);
  assert.equal(longKind?.blocked[0].split(":")[0].length, 40);
});

test("engine values: unknown strings act as Planner and only Agent loop adds the request field", () => {
  assert.equal(explorationEngine("agent_loop"), "agent_loop");
  assert.equal(explorationEngine("planner"), "planner");
  assert.equal(explorationEngine("constructor"), "planner");
  assert.equal(explorationEngine(undefined), "planner");
  assert.deepEqual(engineRequestFields("planner"), {});
  assert.deepEqual(engineRequestFields("agent_loop"), { engine: "agent_loop" });
});

test("QA: agent step view tolerates malformed skipped actions and caps the blocked list", () => {
  const many = Array.from({ length: 50 }, (_, i) => ({ index: i, kind: "click", skipped_reason: "origin_blocked" }));
  assert.equal(agentStepView({ agent_step: { step_index: 1, evaluation_previous_goal: "a", memory: "b", next_goal: "c", skipped_actions: many } } as never)?.blocked.length, 20);
  const bad = agentStepView({ agent_step: { step_index: 1, evaluation_previous_goal: "a", memory: "b", next_goal: "c", skipped_actions: "oops" } } as never);
  assert.deepEqual(bad?.blocked, []);
  const nulls = agentStepView({ agent_step: { step_index: 1, evaluation_previous_goal: 7, memory: null, next_goal: "Chuyển sang trang thanh toán", skipped_actions: [null, { kind: 5, skipped_reason: 9 }] } } as never);
  assert.equal(nulls?.previous, "Not recorded");
  assert.equal(nulls?.next, "Chuyển sang trang thanh toán");
  assert.deepEqual(nulls?.blocked, ["Action: Skipped before it was sent to the browser.", "Action: Skipped before it was sent to the browser."]);
});

// Every distinct non-null `safe_failure_reason` in `visual_exploration_sessions` on 2026-12-17 (41 values):
// `select safe_failure_reason from visual_exploration_sessions where safe_failure_reason is not null group by 1 order by 1`.
const storedStopReasons = [
  "agent_done", "agent_stopped", "bridge_io_error", "bridge_malformed_output", "bridge_model_unavailable", "bridge_offline",
  "bridge_policy_revoked", "bridge_provider_unavailable", "bridge_stale_result", "capture_or_action_failed", "dom_observation_unavailable",
  "dom_snapshot_limit", "download_unsupported", "exploration_call_limit", "exploration_coverage_incomplete", "image_delivery_auth_required",
  "initial_capture_failed", "model_output_invalid", "model_unavailable", "observed", "operation_unavailable", "origin_blocked",
  "policy_disabled", "provider_billing_required", "provider_timeout", "provider_unavailable", "session_timeout", "settle_timeout",
  "state_changed_during_observation", "state_changed_during_prepare", "state_mismatch", "state_restore_failed", "step_timeout",
  "unsafe_replay", "vision model is unavailable", "vision model returned an invalid action",
  "vision model returned an invalid candidate batch", "visual exploration is unavailable", "visual_exploration_unavailable",
  "worker_result_mismatch", "worker_state_unavailable",
];
// Of the 13 stored values with no entry in `failureMessages`: these 8 codes, the 4 legacy strings below, and `observed` (shown as a formatted code).
const stopOnlyCodes = ["capture_or_action_failed", "download_unsupported", "operation_unavailable", "settle_timeout", "state_changed_during_prepare", "unsafe_replay", "visual_exploration_unavailable", "worker_result_mismatch"];
const legacyStopText = ["vision model is unavailable", "vision model returned an invalid action", "vision model returned an invalid candidate batch", "visual exploration is unavailable"];

test("every stored stop reason gives a non-empty line that is not the old generic sentence", () => {
  assert.equal(storedStopReasons.length, 41);
  assert.equal(new Set(storedStopReasons).size, 41);
  for (const reason of storedStopReasons) {
    const line = visionStopMessage(reason);
    assert.ok(line && line.trim(), reason);
    assert.doesNotMatch(line, /Check the exploration report/, reason);
  }
});

test("stop-only codes and the four legacy strings have their own copy, distinct from each other and from the code", () => {
  const lines = [...stopOnlyCodes, ...legacyStopText].map((reason) => visionStopMessage(reason)!);
  for (const line of lines) assert.ok(line.startsWith("Exploration "), line);
  assert.equal(new Set(lines).size, lines.length);
  assert.equal(visionStopMessage("unsafe_replay"), "Exploration ended with incomplete coverage because going back to an earlier page would have meant repeating an action that is not safe to repeat. Earlier evidence is saved.");
  assert.match(visionStopMessage("download_unsupported")!, /file download/);
  assert.match(visionStopMessage("settle_timeout")!, /never became stable/);
  assert.match(visionStopMessage("vision model returned an invalid action")!, /invalid action/);
  assert.equal(visionStopMessage("vision model returned an invalid candidate batch"), "Exploration stopped because the Vision model request failed, or its response contained candidate actions that could not be used. No action was taken from that step.");
  assert.doesNotMatch(visionStopMessage("vision model returned an invalid candidate batch")!, /invalid list|that response|older version/);
});

test("already translated codes give exactly the existing copy, and the new copy stays out of failureMessages", () => {
  for (const reason of storedStopReasons.filter((value) => visionFailureMessage(value))) assert.equal(visionStopMessage(reason), visionFailureMessage(reason), reason);
  for (const reason of [...stopOnlyCodes, ...legacyStopText, "observed"]) assert.equal(visionFailureMessage(reason), undefined, reason);
  assert.equal(visionStopMessage("observed"), "observed");
});

test("legacy free text matches whole strings only", () => {
  for (const near of ["Vision model is unavailable", "vision model is unavailable.", " vision model is unavailable", "vision model is unavailable ", "vision model"]) {
    const line = visionStopMessage(near)!;
    assert.doesNotMatch(line, /^Exploration stopped/, near);
    assert.equal(line, near.trim().slice(0, 80), near);
  }
});

test("an unknown code shows as a readable bounded code, never a generic sentence", () => {
  assert.equal(visionStopMessage("future_new_code"), "future new code");
  assert.equal(visionStopMessage("a__b___c"), "a  b   c");
  assert.equal(visionStopMessage("Unsafe_Replay"), "Unsafe Replay");
  assert.equal(visionStopMessage("__proto__"), "  proto  ");
  assert.equal(visionStopMessage("constructor"), "constructor");
  assert.equal(visionStopMessage("hasOwnProperty"), "hasOwnProperty");
  assert.equal(visionStopMessage("  future_new_code  "), "future new code");
  assert.equal(visionStopMessage("không_thể_tải_trang"), "không thể tải trang");
  const long = visionStopMessage("x".repeat(10_000))!;
  assert.equal(long.length, 80);
  const emoji = visionStopMessage("😀".repeat(200))!;
  assert.equal(Array.from(emoji).length, 80);
  assert.ok(!/[\ud800-\udfff]/.test(emoji.replace(/[\ud800-\udbff][\udc00-\udfff]/g, "")));
  assert.doesNotMatch(long, /Check the exploration report/);
});

test("a missing or blank reason has nothing to show", () => {
  for (const reason of [null, undefined, "", " ", "\t\n  "]) assert.equal(visionStopMessage(reason), undefined);
});

// `visionFailureMessage` output for every key of `failureMessages` as of commit 7f51706 (`git show HEAD:...`), before `visionStopMessage` was added.
const failureMessagesAtHead: Record<string, string> = {
  state_mismatch: "The page changed after its saved screenshot. Exploration stopped before using stale targets. Reload to capture the current page.",
  state_changed_during_observation: "The page changed while its controls were being read. No action was taken from that observation. Reload to try again.",
  dom_snapshot_limit: "The session reached its page observation limit. Saved controls and screenshots remain available.",
  dom_observation_unavailable: "The browser could not read the page controls. Saved screenshots remain available; reload to start a new session.",
  unattributed_popup: "A new tab appeared outside a recorded browser action. Exploration stopped because the source of that tab could not be verified.",
  popup_open_timeout: "The link was clicked, but its new tab did not open within the allowed time. The click was not repeated.",
  bridge_offline: "The Codex bridge is disconnected. Start the bridge, then reload to create a new session.",
  bridge_cli_unsupported: "The Codex bridge needs a compatible CLI before it can accept requests.",
  bridge_login_required: "The Codex login is unavailable or expired. Renew the existing login, then reload.",
  bridge_model_unavailable: "The selected Codex model is unavailable for the existing account.",
  bridge_provider_unavailable: "Codex could not complete the request. Check account access, quota and service availability.",
  bridge_stale_result: "The page or session changed while Codex was working. The result was discarded.",
  bridge_malformed_output: "Codex returned an invalid proposal. No action was taken from that response.",
  bridge_cancelled: "The Codex request was cancelled. Retained browser evidence is still available.",
  bridge_deadline_exceeded: "The Codex request exceeded the session deadline and was stopped.",
  bridge_policy_revoked: "The Codex request stopped because its transfer permission changed or expired.",
  bridge_interrupted: "The Codex bridge restarted during this request. Reload to start a new session.",
  bridge_io_error: "The Codex bridge could not exchange a request safely. Exploration stopped.",
  bridge_output_limit: "The Codex response exceeded its size limit and was discarded.",
  bridge_queue_full: "The Codex bridge queue is full. Try a new session when it is available.",
  bridge_tool_rejected: "Codex attempted an unsupported tool action. The proposal request was stopped.",
  bridge_cleanup_pending: "The request was cancelled, but the bridge has not yet confirmed temporary-file cleanup.",
  image_consent_required: "This page needs an image, but screenshot transfer is disabled. No image was sent.",
  step_limit: "The model-call limit was reached. Image requests count toward the same limit.",
  worker_state_unavailable: "The browser session was interrupted and cannot be resumed. The last saved screen is shown. Use Reload to start a new session; previous evidence is preserved.",
  session_timeout: "The exploration time limit was reached. The last saved screen is shown. Use Reload to start a new session.",
  step_timeout: "This step exceeded its time limit. Earlier evidence is saved; an interrupted click is not repeated automatically.",
  worker_idle_timeout: "The browser was closed after the controller stopped sending work. Earlier evidence is saved.",
  state_restore_failed: "Vision could not restore the recorded page state, so exploration stopped. Check the rejected operations below for the underlying cause.",
  origin_denied: "The browser blocked a request outside the project's allowed origins. Review the permitted domains before starting a new session.",
  initial_capture_failed: "Vision could not capture the opened page. Exploration stopped before requesting model actions. Use Reload to start a new session.",
  exploration_call_limit: "Partial exploration: the model-call budget was reached. Some controls or page regions remain unchecked; retained actions are not a full-site test result.",
  exploration_coverage_incomplete: "Partial exploration: some controls were skipped, rejected or remain unchecked. Review the retained evidence and page inventory.",
  capture_failed: "Vision could not capture the page after a browser action. Exploration stopped; recorded actions remain available.",
  provider_not_configured: "The Vision provider is not configured on the server. Ask a tenant administrator to check its availability.",
  provider_auth_failed: "The Vision provider rejected access. An administrator must check the server credentials and permissions.",
  provider_billing_required: "The Vision provider requires billing for this request. Exploration stopped; no provider fallback was attempted.",
  provider_rate_limited: "The Vision provider quota or request rate limit was reached. Exploration stopped.",
  provider_unavailable: "The Vision provider or selected model is unavailable.",
  provider_model_unavailable: "The selected Vision model is unavailable from its provider.",
  model_unavailable: "The Vision model is unavailable. Retained evidence remains available.",
  provider_timeout: "The Vision provider did not respond within the allowed time. Exploration stopped.",
  model_output_invalid: "The Vision model returned an invalid response or coordinates. No action was taken from that response.",
  vision_reload_active: "This session is still running. Wait for it to finish before reloading.",
  vision_reload_intent_unavailable: "The saved request has expired or is unavailable. Enter the target URL and exploration intent to start a new session.",
  policy_disabled: "Exploration stopped because its policy or consent was disabled or changed.",
  policy_changed: "Exploration stopped because its policy or consent changed.",
  vision_policy_changed: "Vision settings changed. Review the refreshed settings and confirm a new exploration.",
  invalid_vision_policy: "Vision settings are invalid. Check the model and provider consent before saving.",
  image_delivery_auth_required: "Exploration stopped because Google Drive authorization must be renewed. An administrator must reconnect image delivery, then start a new exploration. Button coverage is incomplete.",
  stale_ref: "The page changed after the agent chose this element, so that action was skipped. No browser action was taken from it.",
  invalid_ref: "The agent referred to an element that is not in the current page snapshot. That action was skipped.",
  origin_blocked: "The action would leave the project's allowed origins, so it was skipped.",
  sensitive_action_blocked: "The action could submit a form or send restricted input, so it was skipped. No text was typed.",
  action_kind_blocked: "The agent proposed an action type this exploration does not allow. It was skipped.",
  ineligible_target: "The target element cannot take this action, for example because it is disabled or not editable. It was skipped.",
  batch_stopped: "An earlier action in this step changed the page, so the remaining actions were not run.",
  agent_step_limit: "The agent reached its step limit. Retained steps remain available; this is not a test verdict.",
  agent_done: "The agent finished its exploration goal. Retained steps remain available; this is not a test verdict.",
  agent_stopped: "The agent stopped because it found no safe action to continue. Retained steps remain available.",
};

test("regression: visionFailureMessage is unchanged for every key it knew at HEAD, and no key was added", () => {
  assert.equal(Object.keys(failureMessagesAtHead).length, 60);
  for (const [code, message] of Object.entries(failureMessagesAtHead)) assert.equal(visionFailureMessage(code), message, code);
  // `failureMessages` is private: read its keys from the source so a key added to it fails here.
  const source = readFileSync(new URL("./vision-provider-model.ts", import.meta.url), "utf8");
  const block = source.match(/const failureMessages: Record<string, string> = \{\r?\n([\s\S]*?)\r?\n\};/)![1];
  assert.deepEqual([...block.matchAll(/^ {2}([a-z_]+): /gm)].map((match) => match[1]), Object.keys(failureMessagesAtHead));
});
