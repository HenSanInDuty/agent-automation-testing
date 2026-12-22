STATUS: BLOCKED

# Sửa assertion QA-R03 cho khớp fix F-W1 (fe-developer-junior, r1)

Lý do BLOCKED: code và test đã xong và xanh. Chỉ cổng `hgraph check --changed` còn exit 1, và lỗi này do các thay đổi chưa commit của phase khác (115+ file), không do thay đổi này. Cần leader quyết định cách xử lý graph trước khi tuyên bố xong.

CONTEXT_CHECK
- conventions: AGENTS.md (đọc các mục Product direction, Code organization, Required checks); docs/code-standards.md (chỉ là chỉ mục, trỏ tới AGENTS.md)
- graphs: playwright-vision-worker (execute.ts, contract.spec.ts, execute-results.spec.ts, run-gate.spec.ts, observability.spec.ts); execute-results.qa.spec.ts chưa thuộc graph nào (có sẵn trước task)
- blast radius: 6 file phụ thuộc (hgraph brief), không cần đổi ngoài file test

## Nguồn
- `plan/20261130-2347-fix-worker-concurrency/reports/qa-r1.md:9`: QA-R03 cần `{ policy_blocked: false, infra_error: "timeout" }`.
- `workers/playwright/src/execute.ts:197` (`infraResult`): `status: "errored"`, `policy_blocked: false`, `infra_error: kind`. Với timeout, `infraKindOf` (execute.ts ~dòng 205) trả `kind: "timeout"`.
- Test QA-R03 không kiểm `summary`, nên không đổi gì khác.

## Thay đổi
- `workers/playwright/src/execute-results.qa.spec.ts:157`: `toMatchObject({ policy_blocked: true })` đổi thành `toMatchObject({ policy_blocked: false, infra_error: "timeout" })`. Các assertion khác của QA-R03 giữ nguyên.

## Rà soát các spec còn lại
`grep "policy_blocked|blocked by execution policy|infra_error" workers/playwright/src/*.spec.ts`:
- `contract.spec.ts:149-150`: `source_hash` sai, policy thật. GIỮ NGUYÊN.
- `contract.spec.ts:195`: `policy_blocked: false` (passed). Không liên quan.
- `run-gate.spec.ts:103-104`: worker_busy, đã đúng (`policy_blocked: false`, không chứa "blocked by execution policy").
- `run-gate.spec.ts:152`: infraResult timeout, đã đúng.
- `execute-results.spec.ts`: không có assertion policy/timeout nào.
- Không còn spec nào khác đòi policy cho timeout hay spawn. Không sửa thêm.

## Kiểm tra (image `auto-at-ui-playwright-worker`, `docker run --rm`, không rebuild/restart stack)
Mount: `workers/playwright/src` vào `/worker/src`, `packages` vào `/packages`, và `apps/dashboard/app` vào `/apps/dashboard/app` (các import tương đối cần các thư mục này; lần chạy đầu thiếu `/packages` nên 13 test fail do fixture, đã chạy lại).

Lệnh:
```
MSYS_NO_PATHCONV=1 docker run --rm -w /worker -v "<repo>/workers/playwright/src:/worker/src" -v "<repo>/packages:/packages" auto-at-ui-playwright-worker sh -c 'npx playwright test src/execute-results.qa.spec.ts src/execute-results.spec.ts src/run-gate.spec.ts src/contract.spec.ts src/observability.spec.ts --reporter=list'
```
Output thật (`scratchpad/fix-spec-r1-test2.txt`):
```
Running 54 tests using 5 workers
QA-R02 status: errored {...,"policy_blocked":true,"policy_reason":"ENOENT ... leak-a-outside./tmp/auto-at-generate..."}
  ✘  49 src/execute-results.qa.spec.ts:125:1 › QA-R02 real run: a path attachment is published safely ... (2.9s)
QA-R03 elapsed ms: 65058 status: errored keys: browser,source_hash,policy_blocked,infra_error,infra_reason,evidence
  ✓  52 src/execute-results.qa.spec.ts:145:1 › QA-R03 real run: a test over the 65 s ceiling is killed ... (1.1m)
  ...
  54 passed (1.3m)
```
- 54 passed, 0 failed, 0 skipped. QA-R03 chạy 65.06 s.
- Dòng ✘ của QA-R02 là ca `test.fail()` có chủ ý (`execute-results.qa.spec.ts:123-125`, lỗi `.pop()` đã biết). Summary vẫn 54 passed, không tính là failed.

`npm run typecheck` (cùng image, mount đủ như trên): output `scratchpad/fix-spec-r1-tc2.txt`, `TC_EXIT=0`. Lần đầu có 7 lỗi TS2307 do thiếu mount `apps/dashboard/app`, không phải lỗi code.

`hgraph check --changed`: exit 1 (output `scratchpad/fix-spec-r1-hgraph.txt`). Danh sách gồm nhiều file chưa có graph và file drift của các phase khác (vd. `checklist/*.py`, `contract.spec.ts`, `execute.ts`). Không tự sửa graph của phase khác.

## Ghi chú cho leader
- `execute-results.qa.spec.ts` là file untracked và đang ở dạng CRLF (184/184 dòng, đã kiểm bằng python). Convention `code-standards`/brief yêu cầu TS giữ LF. Đây là trạng thái có sẵn trước task, file không có baseline trong git. Tôi không đổi toàn file để giữ đúng "không đổi gì khác". Nếu cần LF thì leader quyết định.
- Cần quyết định graph: thêm `workers/playwright/src/execute-results.qa.spec.ts` vào `playwright-vision-worker` (`hgraph add`) hay để QA spec ngoài graph. Tôi không chạy `hgraph add`/`sync` vì file không do task này tạo.
- Không commit, không stash, không `git add`. Không dùng container stack. Các container `docker run --rm` đã tự thoát.

## GRAPH_UPDATE
- graph đã cập nhật: không cần, không thêm/xoá file, không đổi import.
- file mới đã đưa vào graph: không có.
- hgraph check --changed: exit 1 (xem trên, lỗi có sẵn từ các thay đổi chưa commit khác).
