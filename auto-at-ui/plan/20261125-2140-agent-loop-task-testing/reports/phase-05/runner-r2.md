STATUS: DONE

# Phase 05 runner r2 (mongchiton.vn, read-only trial, after bridge token re-export)

Ket qua tu doi chieu cua runner, chua phai mat nguoi. Du lieu: `.pytest-artifacts/task-trial-mongchiton/r2/runs.jsonl`.

## Thiet lap (chep tu r1)
- Project `Project-MCT` (id `8f2d5531-f00d-4ce9-981e-f4b626657818`, tenant demo-tenant), allowed origins chi `https://mongchiton.vn`, `vision_owned_test_target=false`. Khong chay `prepare`, khong doi project.
- Suite `tasks.json` (khong sua): `home-requirements` (chu "Android 12 / iOS 15, RAM 6GB tro len", ky vong achieved), `home-license` (so "405/GP-BTTTT" o chan trang + ten "Mong Chi Ton", achieved), `home-missing-shop` (muc menu "Cua hang vat pham" + tieu de "Bang gia nap the", not_achieved). Tat ca chi doc.
- Trang la Next.js render phia client. Bang curl thay duoc chuoi "Android 12 / iOS 15, RAM 6GB..." (1 lan) va "405/GP-BTTTT" (1 lan) trong HTML, nen hai ky vong do co tren trang; menu va "Cua hang"/"Bang bang gia" khong co trong HTML tinh (curl khong kiem duoc menu).
- Token bridge da export lai (user duyet, phien chinh). Phien thu dau: bridge hoat dong, khong con `bridge_model_unavailable`.
- Tong so phien r2: 6 (tran 7). 6 phien cua r1 khong tinh.

## Ket qua tung phien
| Task | Lan | Session id | State | Ly do / assessment | Thoi gian |
| --- | ---: | --- | --- | --- | ---: |
| home-requirements | 1 | baef46fe-f1a4-4981-9a87-588d3e17c1af | unavailable | state_changed_during_observation | 45,7 s |
| home-requirements | 2 | 8a716d16-52d0-4afb-8f48-e45bba825ec4 | unavailable | state_changed_during_observation | 65,8 s |
| home-license | 1 | a33d11d8-5406-4c2e-b6da-12806e35bc09 | unavailable | state_changed_during_observation | 50,7 s |
| home-license | 2 | bedcbcce-e7b0-4cea-9017-dbb3e77eca87 | unavailable | state_changed_during_observation | 50,7 s |
| home-missing-shop | 1 | c661c3b3-5ef1-4cc2-86c5-c4588b2a53fa | unavailable | state_mismatch | 40,6 s |
| home-missing-shop | 2 | c2f9d89f-4d00-40ab-92a6-46f468040065 | completed | `not_achieved`, stop `agent_done`, 2 hanh dong hoan tat, 0 loi | 40,6 s |

So lan goi model moi phien khong doc duoc (khong co o nay trong API session; log bridge khong in dong request).

Phien duy nhat completed (home-missing-shop #2): agent bao menu chi co TRANG CHU, SU KIEN, CAM NANG, DIEU KHOAN, CONG DONG, HO TRO, TREN WINDOW, khong co "Cua hang vat pham" -> check 1 `not_met`; check 2 (tieu de "Bang gia nap the") `not_checked` vi con 17 muc chua xem va chua xem anh chup. Ket luan tong `not_achieved` khop ky vong. Doi chieu runner: **khong xac dinh** cho tung chi tiet, vi curl khong thay menu va chua xem frame; huong ket luan (khong co muc Cua hang) hop ly voi landing game; agent trung thuc khi danh dau `not_checked` thay vi khang dinh. Xem tren dashboard (http://localhost:3000, tab Vision) bang session id o tren.

## Phan tich
- (a) Engine mo duoc phien tren site that, o origin duoc phep, khong bi chinh sach tu choi. Nhung chi 1/6 phien ra ket qua. 5/6 phien dung vi worker khong coi trang la dung yen: log worker co `vision.state.mismatch` o `dom_observation`/`operation_prepare` ("Page state changed before dispatch"). Day la nguyen nhan da biet voi landing co carousel/animation (mct-47). Ty le agent dung theo task: home-requirements 0/2 (khong co ket qua), home-license 0/2, home-missing-shop 1/2 (1 dung huong, 1 khong ket qua). Nhat quan giua 2 lan: khong danh gia duoc (task 1 va 2 deu fail giong nhau, task 3 khac nhau).
- (b) Tai nguyen worker (peak luy ke tu khi container khoi dong): truoc r1 memory.peak 911.241.216, pids.peak 118; truoc r2 memory.peak 1.073.917.952 (1,0 GiB), pids.peak 118. Sau r2: pids.peak 119, memory.peak 1.073.917.952, pids.current 49, memory.current 590.188.544. Mau trong luc phien thu: pids 119, memory.current 1.040.416.768 -> 1.073.635.328 -> 1.069.699.072 (sat gioi han 1 GiB). `memory.events`: `max 2505` (truoc r1 la 0), `oom 0`, `oom_kill 0` -> bo nho cham tran 2505 lan nhung khong bi giet. So voi fixture (120 pids, 394 MiB): pids tuong duong, bo nho gap khoang 2,7 lan. Khong co dong loi chup anh trong log worker (grep screenshot/capture: 0). Chua the ket luan mem cham tran co gay `state_changed` hay khong; chi la so do. Khong doi gioi han.
- (c) Tieu chi phase 05: 1 va 3 khong ap dung (khong phai FE cua user, co tat co y). 2 khong ap dung theo cach nay (dung project co san). 4 dat (worker mo duoc origin). 5 chua dat (chi 1/6 phien co assessment, doi chieu bang mat nguoi chua lam). 6 dat mot phan (co so do + mau, khong co loi chup anh). 7 chua du bang chung: khong the ket luan engine du tot tren trang nay.
- (d) Quyet dinh cho user: (1) co chap nhan trang landing co animation la khong phu hop engine hien tai, hay muon thu lai tren trang tinh/FE cua user; (2) co dieu tra ly do worker khong coi trang dung yen (carousel) va mem cham tran, khi nao do la viec rieng; (3) gioi han container worker (256 pids / 1 GiB): so do tren cho thay bo nho dang o tran tren trang that, nhung quyet dinh nang la cua user; (4) xem frame tren dashboard de xac nhan tay.
