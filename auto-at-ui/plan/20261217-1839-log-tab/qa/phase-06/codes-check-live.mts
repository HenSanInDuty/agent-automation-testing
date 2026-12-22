// QA phase 6, AC7: run the dashboard's visionStopMessage over the values returned by a fresh SELECT
// (ac7-select-reasons.txt: "<safe_failure_reason>|<count>" per line, produced by psql -At).
// Run: node --experimental-strip-types codes-check-live.mts   (from this folder)
import { readFileSync } from "node:fs";

const here = new URL(".", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const root = `${here}../../../../`;
const mod = await import(`file:///${root}apps/dashboard/app/components/vision-provider-model.ts`);
const { visionStopMessage } = mod;
const rows = readFileSync(`${here}ac7-select-reasons.txt`, "utf8").split(/\r?\n/).filter(Boolean).map((l) => {
  const i = l.lastIndexOf("|");
  return { value: l.slice(0, i), n: Number(l.slice(i + 1)) };
});
let empty = 0, generic = 0, total = 0;
for (const { value, n } of rows) {
  const msg = visionStopMessage(value);
  total += n;
  if (!msg || !msg.trim()) empty++;
  if (msg && /Check the exploration report/i.test(msg)) generic++;
  console.log(`${String(n).padStart(3)} x ${value} => ${msg}`);
}
console.log(`SUMMARY distinct=${rows.length} sessions=${total} empty=${empty} generic=${generic}`);
console.log("unknown code:", JSON.stringify(visionStopMessage("future_mock_code_xyz")));
