STATUS: PASS
VERDICT: PASS
CONVENTION: AGENTS.md "Required checks" 4 (giu contract v1) - khop. contract.ts, execution.py khong doi; chi them khoa `tests`, `tests_truncated` trong runner_metadata.
GRAPH: hgraph check --changed chi bao uncovered-changed cho execute.ts, contract.spec.ts, execute-results.spec.ts (phase 11 lap graph) - chap nhan; file moi vao graph: chua (theo plan).
BLOCKING: khong co.
OPTIONAL:
- execute.ts (kind): title "playwright" + attachment "2" slug ra `playwright-2`, trung kind kieu cu `playwright-N` cua file khong thuoc test. Cuc hiem; them tien to rieng neu muon chac.
- shrink: slug cat 60 ky tu moi phan, `tests_truncated` luon co - nho, giu duoc.
Over-engineering (ponytail): khong co delete/yagni/stdlib/native, khong dependency moi.
Kiem theo yeu cau:
- Doc JSON an toan: error_message bo ANSI + cat 500; toi da 200 test (co tests_truncated); moi kieu qua isObject/Array.isArray; JSON thieu/hong -> readFile.catch -> undefined -> khong co `tests`. Path attachment: file artifact lay tu filesBelow(resultDirectory); byPath chi tra ten, nen path la trong JSON khong doc duoc file ngoai thu muc output.
- env whitelist: chi them PLAYWRIGHT_JSON_OUTPUT_NAME tro vao workspace, ngoai test-results nen khong thanh artifact. Tran 65_000 va timeout 60000 khong doi.
- Mot-test: perTest = tests.length>1; mot test giu playwright-N, owner.kind ghi de ve kind that nen tests[].attachments[].kind van dung. Bao cao dev dan so sanh baseline: danh sach kind y het.
- Quyet dinh kind: lech chu giua muc tieu (run mot-test khong doi) va buoc 4 (kind theo title); cach giai hop ly; phase 5/6 phai map qua runner_metadata.tests[].attachments (khong suy tu kind) - khong pha. Khong phai lua chon nghiep vu can user quyet.
- Spike/SIGKILL: lo bi kill thi khong co results.json -> khong co `tests`, run roi vao duong loi hien co (dung spike: SIGKILL va SIGTERM deu khong ghi file); phase 5 do co lo. Phan anh dung, khong co va.
- Test: 7 ca thuan + 2 ca container + 1 ca contract.spec; phu dat/sai/timeout/skipped/interrupted/flaky/long/trung title/annotation/201->200/500 ky tu/slug/JSON hong/hoi quy. Dev dan log 31 passed, 0 skipped trong container (toi khong chay lai ca container).
- Pham vi: git status workers/ chi 3 file dung pham vi.
EVIDENCE:
- (workers/playwright) npm run typecheck: tsc --noEmit, khong loi.
- npx eslint src/execute.ts src/execute-results.spec.ts src/contract.spec.ts: khong output (sach).
- hgraph check --changed: 3 file phase 2 chi "chua thuoc graph nao".
NEEDS_USER_INPUT: khong.
