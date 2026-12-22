---
phase: 6
title: "Sửa job dọn artifact"
status: completed
priority: P1
owner: be-developer
qa: required
dependencies: [1, 4]
---

## Mục tiêu

Job `expire_artifacts_forever` chạy được: tìm nguyên nhân nó lỗi ở mọi vòng, sửa, và để nó xoá artifact đã quá hạn theo chính sách đang có.

Số đo nền: `artifact.retention.failed` xuất hiện mỗi giờ một lần, lần đầu 4 giây sau khi temporal-worker khởi động. 3 703 / 9 570 dòng `artifacts` có `retention_until <= now()`, cái cũ nhất hết hạn 2026-08-22. Dòng log hiện không có loại lỗi nên chưa biết nguyên nhân.

Đây là sửa lỗi có nguyên nhân chưa biết: **không đoán**. Bước 1 lấy bằng chứng, bước 2 mới sửa.

## Database Impact

Không đổi schema.

- Khi job chạy được, nó xoá các dòng `artifacts` có `retention_until <= now()` và object tương ứng trong RustFS, tối đa 100 dòng mỗi vòng (`application/artifact_retention.py:25`, `repositories.py:873-882`), mỗi giờ một vòng. 3 703 dòng đang quá hạn sẽ hết sau khoảng 38 giờ. **Không hoàn tác được.**
- Trước lần chạy đầu trên stack thật, phiên chính dừng hỏi user (xem "Các bước", bước 5).
- Người đọc khác của `artifacts`: trang chi tiết run (liệt kê và tải artifact). Run cũ sẽ không còn bằng chứng đã hết hạn; trang phải hiển thị được trạng thái đó.

## File liên quan

Sửa:
- `apps/control-plane/application/artifact_retention.py` — `ExpireArtifacts` (dòng 25-30 nuốt lỗi từng artifact).
- File chứa nguyên nhân, xác định ở bước 1. Ứng viên theo đường chạy của job: `apps/control-plane/infrastructure/artifacts/rustfs.py` (dựng client, `delete`; **đang có thay đổi chưa commit**), `apps/control-plane/infrastructure/persistence/repositories.py` (`list_expired`, dòng 873-892; file này thuộc phase 4, và phase 6 phụ thuộc phase 4 nên được sửa nếu cần), `apps/control-plane/infrastructure/workflows/temporal_worker.py` (vòng lặp, 145-163; thuộc phase 1, đã xong).
- Test: file test sẵn có của retention (grep `ExpireArtifacts` trong `tests/`).

Không tạo file sản phẩm mới.

## Luồng dữ liệu của phase này

Mỗi 3 600 giây: `expire_artifacts_forever` → mở transaction → `ExpireArtifacts(SqlAlchemyArtifactRepository, RustFSArtifactStore).execute()` → `list_expired` → với từng artifact: `store.delete` rồi xoá dòng (lỗi từng artifact được đếm vào `failed_count`, không ném ra) → commit → dòng `artifact.retention.completed`. Lỗi ném ra ngoài `execute` (dựng store, `list_expired`, commit) thành `artifact.retention.failed`.

## Convention áp dụng

`AGENTS.md`: "Boundaries requiring user direction" — thời hạn giữ dữ liệu do user quyết; phase này **không đổi** thời hạn (`retain_days` của từng artifact đã có sẵn), chỉ làm job thực thi được. "Code organization rules": `application/` điều phối, `infrastructure/` hiện thực; kèm test. ADR-006 (`docs/adr/006-proposed-retention-and-deletion.md`) là chính sách đang áp dụng.

## Graph liên quan

- `hgraph which apps/control-plane/application/artifact_retention.py` để biết graph chứa nó; đọc graph đó trước.
- Không thêm hay xoá file. Sau khi xong chạy `hgraph check`, đọc exit code trực tiếp.

## Các bước thực hiện

1. **Lấy bằng chứng** (cần phase 1 đã được dựng lại trên stack; phiên chính làm phần chạm stack):
   - `error_type` của `artifact.retention.failed` đã được QA phase 1 chép vào báo cáo của phase đó; phiên chính đưa giá trị này cho developer. Xem thêm `artifact.promotion_failed` (`infrastructure/workflows/temporal.py:88`): nếu nó cũng lỗi với cùng `error_type` thì hai lỗi có thể chung gốc ở RustFS;
   - developer đọc đường chạy của job, đối chiếu `error_type` với nơi có thể ném lỗi đó, rồi **tái hiện bằng một test** (hoặc một lệnh chỉ đọc) trước khi sửa. Ghi chuỗi nhân quả vào báo cáo: lỗi gì, ở dòng nào, vì sao xảy ra ở mọi vòng.
   - Nếu `error_type` không đủ để định vị, thêm `failure_stage` (tên bước: `store_init`, `list_expired`, `commit`) vào dòng `artifact.retention.failed` theo đúng cách `vision_operations.py` đang làm với `failure_stage`, rồi lặp lại bước này. Không ghi message của exception.
2. Sửa nguyên nhân ở đúng chỗ. Không bọc thêm `try/except` để che lỗi.
3. Giới hạn mỗi vòng đã có sẵn (100 dòng): giữ nguyên, không thêm cấu hình.
4. Test, `uv run ruff check .`, `uv run pytest`.
5. **Điểm dừng bắt buộc.** Trước khi dựng lại `temporal-worker` với bản sửa, phiên chính trình user:
   - nhịp xoá: tối đa 100 dòng mỗi giờ, khoảng 38 giờ để hết số đang quá hạn; dừng `temporal-worker` là dừng xoá;
   - số dòng và tổng dung lượng sẽ bị xoá: `select count(*), pg_size_pretty(sum(size)::bigint), min(retention_until), max(retention_until) from artifacts where retention_until <= now()`;
   - phân theo `kind`;
   - câu hỏi: chạy xoá / hoãn (giữ bản sửa nhưng chưa dựng lại) / đổi thời hạn trước.
   Chỉ dựng lại khi user đồng ý.

## Unit test phải viết

- Test tái hiện đúng lỗi ở bước 1: đỏ trước khi sửa, xanh sau khi sửa.
- `ExpireArtifacts.execute`: artifact quá hạn bị xoá ở store và ở repository; artifact chưa quá hạn không bị đụng.
- Lỗi khi xoá một artifact không chặn các artifact còn lại và được đếm vào `failed_count`.
- Nhiều hơn 100 artifact quá hạn → một vòng chỉ xoá 100.
- Vòng lỗi ghi `artifact.retention.failed` có `error_type` (và `failure_stage` nếu đã thêm).

## Tiêu chí xong (checklist)

- [ ] Báo cáo nêu nguyên nhân kèm bằng chứng (`error_type`, `file:line`, test tái hiện).
- [ ] Test tái hiện xanh sau khi sửa.
- [ ] User đã trả lời ở điểm dừng bước 5.
- [ ] Sau khi dựng lại (nếu user đồng ý): một vòng ghi đúng một dòng `artifact.retention.completed` có `deleted_count` từ 1 đến 100 và `failed_count = 0`, không có `artifact.retention.failed`.
- [ ] `uv run ruff check .` và `uv run pytest` qua.

QA (bắt buộc), chỉ chạy phần chạm stack sau khi user đồng ý ở bước 5:
- Trước và sau một vòng: `select count(*) from artifacts where retention_until <= now()`; số sau nhỏ hơn số trước đúng bằng `deleted_count` của vòng đó (tiêu chí 9 của plan).
- Lấy ngẫu nhiên 3 artifact đã xoá: dòng không còn trong bảng và object không còn trong RustFS (GET trả không tìm thấy).
- Lấy 3 artifact chưa quá hạn: vẫn tải được.
- Mở trang chi tiết của một run cũ đã mất bằng chứng: trang hiển thị bình thường, không lỗi.

## Rủi ro & tín hiệu nhận biết hỏng

- Xoá nhầm artifact chưa quá hạn. Tín hiệu: `deleted_count` lớn hơn số đếm ở bước 5. Trước khi dựng lại, so điều kiện của `list_expired` với câu SQL ở bước 5.
- Artifact do benchmark vision tham chiếu (`benchmark/vision/accuracy/runs/**`) có thể trỏ tới object sắp xoá. Kiểm xem harness benchmark có đọc lại artifact từ RustFS không; nếu có, nêu ở điểm dừng bước 5.
- RustFS bản alpha có hành vi đọc-sau-ghi bất thường (đã có vòng thử lại ở `rustfs.py:158-175`); `delete` có thể có lỗi tương tự. Tín hiệu: `failed_count` cao lặp lại qua nhiều vòng.
- `rustfs.py` đang có thay đổi chưa commit: đọc `git diff` trước khi sửa.
- Nguyên nhân có thể nằm ngoài code (cấu hình bucket, quyền của khoá truy cập trong compose). Khi đó sửa ở cấu hình và ghi rõ; nếu cần đổi secret thì dừng, ghi `NEEDS_USER_INPUT`.
