import { readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const root = "D:/Person/CaoHoc/KhoaLuanTotNghiep/agent-at/auto-at-ui";
const sample = readFileSync(`${root}/plan/20261217-1839-log-tab/reports/phase-01/sql-samples.txt`, "utf8");
const block = sample.split(/\r?\n/);
const start = block.findIndex((l) => l.startsWith("== 6."));
const end = block.findIndex((l, i) => i > start && l.startsWith("(515 sessions"));
const raw = block.slice(start + 2, end).join(" ");
// the list is comma separated; free-text values contain spaces but no commas
const values = raw.split(",").map((s) => s.trim()).filter(Boolean);

const mod = await import(`file:///${root}/apps/dashboard/app/components/vision-provider-model.ts`);
const { visionStopMessage, visionFailureMessage } = mod;

// HEAD (old) version, from git, to reproduce the old behaviour
const oldSrc = execFileSync("git", ["-C", root, "show", "HEAD:auto-at-ui/apps/dashboard/app/components/vision-provider-model.ts"], { encoding: "utf8" });
const scratch = "C:/Users/hen/AppData/Local/Temp/claude/s/285838485915/scratchpad/old-model";
const { mkdirSync, copyFileSync } = await import("node:fs");
mkdirSync(scratch, { recursive: true });
writeFileSync(`${scratch}/vision-provider-model.ts`, oldSrc);
copyFileSync(`${root}/apps/dashboard/app/generation-types.ts`, `${scratch}/generation-types.ts`);
const old = await import(`file:///${scratch}/vision-provider-model.ts`);

console.log("distinct values parsed:", values.length, "unique:", new Set(values).size);
let empty = 0, generic = 0, oldUndefined = 0;
const rows: string[] = [];
for (const v of values) {
  const now = visionStopMessage(v);
  const before = old.visionFailureMessage(v);
  if (!now || !now.trim()) empty++;
  if (now && /Check the exploration report/i.test(now)) generic++;
  if (before === undefined) oldUndefined++;
  rows.push(`${before === undefined ? "OLD:none" : "OLD:text"} | ${v} => ${now}`);
}
console.log(rows.join("\n"));
console.log(`SUMMARY total=${values.length} empty_now=${empty} generic_now=${generic} old_without_text=${oldUndefined}`);
console.log("unknown mock:", JSON.stringify(visionStopMessage("future_mock_code_xyz")));
console.log("null/undefined/blank:", visionStopMessage(null), visionStopMessage(undefined), visionStopMessage(""), visionStopMessage("  "));
