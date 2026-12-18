# Đặc tả Kỹ thuật Module `tbu_finance` (P09 — Biểu phí Tín chỉ Phiên bản hóa, Miễn giảm, Sinh hóa đơn `account.move` chống trùng theo `charge_key`, Điều chỉnh Rút/Đổi lớp & Portal Công nợ — Gate R3 TBU-UIS)

- **Mã hạng mục:** `P09` (**Chốt Gate Release 3 — Gate R3**)
- **Tên kỹ thuật module:** `tbu_finance`
- **Thư mục cài đặt:** `D:\coding\Odoo_20\custom_addons\tbu_finance\`
- **Phiên bản đích:** `Odoo 20.0-20261217` (Community Edition, Python 3.12.3, PostgreSQL 16.14)
- **Phụ thuộc bắt buộc:** `P07b (tbu_enrollment)` (đã `DONE` / Gate R1) và module lõi `account` (Odoo 20.0 Community Invoicing)
- **Trạng thái đặc tả:** `DRAFT — CHỜ NGƯỜI DÙNG / A0 DUYỆT SPEC TRƯỚC NHỊP 2`
- **Tham chiếu chuẩn lõi Odoo 20.0 & dự án (CHỈ ĐỌC):**
  - `server/odoo/orm/table_objects.py` (`models.Constraint`, `models.Index`, `models.UniqueIndex`)
  - `server/odoo/addons/account/models/account_move.py` (`move_type='out_invoice'` & `'out_refund'`, `invoice_line_ids`, `state`, `payment_state`, `amount_total`, `amount_residual`, `amount_total_signed`, `amount_residual_signed`, `reversed_entry_id`, `invoice_origin`, `action_post()`, `button_cancel()`)
  - `server/odoo/addons/account/models/account_move_line.py` (`_compute_account_id`: cơ chế tự động giải quyết `asset_receivable` từ `commercial_partner_id`, `company_id.partner_id`, hoặc fallback `account_account_res_company_rel` khi DB chưa nạp `l10n_*`)
  - `server/odoo/addons/account/models/account_account.py` (`company_ids` M2M, `code` / `code_store`, `account_type='income'|'asset_receivable'`, `reconcile=True`)
  - `server/odoo/addons/account/models/account_journal.py` (`type='sale'`, `default_account_id`, `code`, `company_id`)
  - `server/odoo/addons/account/security/account_security.xml` & `ir.access.csv` (`account.group_account_invoice` cấp `crud` trên `account.move`/`account.move.line`, `r` trên `account.journal`; `base.group_user` có `r` trên `account.account`; `base.group_portal` có `r` trên `account.move`/`account.move.line` đã `posted` của `commercial_partner_id`)
  - `server/odoo/addons/base/security/ir.access.csv` (`base.group_everyone` có `r` trên `res.currency` và `res.company`)
  - `custom_addons/tbu_base/security/tbu_base_security.xml` & `tests/test_tbu_base_security.py` (`assertIn(group_user, group_accountant.implied_ids)`)
  - `custom_addons/tbu_catalog/models/tbu_major.py`, `tbu_cohort.py`, `tbu_semester.py` & `security/ir.access.csv` (`tbu.major.degree_level`, `tbu.major.training_type`; `group_tbu_accountant` đã có `r` trên `tbu.faculty`, `tbu.major`, `tbu.cohort`, `tbu.academic.year`, `tbu.semester`)
  - `custom_addons/tbu_people/models/tbu_student.py` & `security/ir.access.csv` (`group_tbu_accountant` đã có `r` trên `tbu.student` — gồm `partner_id`, `cohort_id`, `major_id`, `faculty_id`, trừ các trường PII)
  - `custom_addons/tbu_enrollment/models/tbu_enrollment.py`, `enrollment_lock.py` & `security/ir.access.csv` (`group_tbu_accountant` đã có `r` trên `tbu.enrollment` với domain `[('state', 'in', ('enrolled', 'dropped'))]`, cùng `credits_snapshot`, `enrollment_type`, `student_id`, `semester_id`, `faculty_id`, và các Safe Labels `course_code`/`course_name`/`section_code`/`section_name`)
  - `custom_addons/tbu_portal/controllers/portal.py` & `views/tbu_portal_templates.xml` (`TbuPortalController`, hooks `#tbu_portal_student_sidebar_links`, `#tbu_portal_student_cards`, `portal.portal_breadcrumbs`)
  - `docs/DECISIONS.md` (ADR-001..007 & Ma trận 6 nhóm quyền TBU-UIS)

---

## 1. Phạm vi & Phụ thuộc DAG

### 1.1. Vị trí trong DAG (Một chiều tuyệt đối — ADR-002)

```mermaid
flowchart LR
  TB["tbu_base (P01 - DONE)"] --> TC["tbu_catalog (P02 - DONE)"]
  TC --> TK["tbu_curriculum (P03 - DONE)"]
  TC --> TP["tbu_people (P04 - DONE)"]
  TK --> TR["tbu_records (P05 - DONE)"]
  TP --> TR
  TK --> TS["tbu_scheduling (P06 - DONE)"]
  TP --> TS
  TP --> TO["tbu_portal (P07a - DONE)"]
  TR --> TE["tbu_enrollment (P07b - DONE / Gate R1)"]
  TS --> TE
  TO --> TE
  TR --> TG["tbu_grading (P08 - DONE / Gate R2)"]
  TE --> TG
  TE --> TF["tbu_finance (P09 - Gate R3)"]
  ACC["account (Odoo 20 Core)"] --> TF
```

- **`depends` trong `__manifest__.py`:** `['tbu_enrollment', 'account']`
  - `tbu_enrollment` kéo theo `tbu_records`, `tbu_scheduling`, `tbu_portal`, `tbu_curriculum`, `tbu_people`, `tbu_catalog`, `tbu_base`; cung cấp `tbu.enrollment` (nguồn đăng ký/rút học phần đã có quyền đọc cho `group_tbu_accountant`) và `TbuPortalController` + hooks Portal.
  - `account` là module kế toán/hóa đơn chuẩn của Odoo 20.0 Community; cung cấp `account.move`, `account.move.line`, `account.journal`, `account.account`, `account.group_account_invoice`, và ACL đọc hóa đơn đã vào sổ cho `base.group_portal`.
- **Khẳng định DAG một chiều:**
  - `tbu_finance` **TUYỆT ĐỐI KHÔNG** phụ thuộc vào `tbu_grading` (`P08`) — đảm bảo cô lập tuyệt đối giữa phân hệ Tài chính/Học phí và phân hệ Khảo thí/Điểm, cho phép cài đặt độc lập trên nhánh `tbu_enrollment`.
  - **KHÔNG** phụ thuộc `website`, `web_enterprise`, `account_accountant`, hay bất kỳ gói địa phương hóa `l10n_*` nào (ADR-005).
- **`application` trong `__manifest__.py`:** `False`.
- **Menu gốc của module:**
  - `menu_tbu_finance_root`: `name="Tài chính & Học phí"`, `parent="tbu_base.menu_tbu_root"`, `sequence="85"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_accountant"` (tách biệt hoàn toàn khỏi `tbu_catalog` `20`, `tbu_curriculum` `30`, `tbu_people` `40`, `tbu_records` `50`, `tbu_scheduling` `60`, `tbu_enrollment` `70`, `tbu_grading` `80`, và `tbu_base.menu_tbu_config` `90`).

### 1.2. Phạm vi Chức năng của `tbu_finance`

1. **Biểu giá Tín chỉ Phiên bản hóa (`tbu.tuition.fee.schedule`) — 0 Hard-code đơn giá (ADR-004):**
   - Lưu đơn giá theo tín chỉ (`unit_price_per_credit`), hệ số học lại (`retake_multiplier`), hệ số học cải thiện (`improvement_multiplier`), tiền tệ (`currency_id`), khoảng ngày hiệu lực (`effective_from_date`, `effective_to_date`), tùy chọn gắn `semester_id`, `cohort_ids`, `major_ids`, `degree_level`, `training_type`, `journal_id`, `income_account_id`.
   - Hàm `resolve_fee_schedule(student, semester, target_date=None)` tự động tìm biểu giá `active` có độ khớp đặc thù cao nhất (`Khóa+Ngành > Ngành > Khóa > Hệ/Trình độ > Mặc định`).
2. **Chính sách / Bản ghi Miễn giảm Học phí (`tbu.tuition.exemption`):**
   - Quản lý miễn giảm theo sinh viên (phần trăm `(0, 100]` kèm tùy chọn trần `max_discount_amount`, hoặc số tiền cố định `fixed_amount > 0`), gắn khoảng ngày hiệu lực và tùy chọn `semester_id`, quy trình duyệt `draft -> approved -> cancelled`, bất biến sau khi duyệt nếu đã áp dụng vào công nợ.
3. **Công nợ Học phí (`tbu.tuition.charge`) & Đợt tính Học phí (`tbu.tuition.billing.batch`):**
   - Sinh bản ghi công nợ theo từng lượt đăng ký học phần với khóa chống trùng bất biến **`charge_key`** (`UniqueIndex` ở tầng PostgreSQL).
   - Toàn bộ phép tính thành tiền, miễn giảm và điều chỉnh dùng **`decimal.Decimal` với `ROUND_HALF_UP`** theo `currency_id.decimal_places`.
   - Gom công nợ theo `(student_id, semester_id, currency_id, journal_id)` để sinh hoặc cập nhật hóa đơn nháp `account.move` (`move_type='out_invoice'`) theo cơ chế **idempotent 100%** (chạy lặp lại không tạo hóa đơn trùng, không tạo dòng trùng).
   - **Điều chỉnh khi sinh viên rút / đổi lớp (`enrollment.state == 'dropped'`):**
     - Nếu hóa đơn gốc đang **`draft`**: gỡ dòng tương ứng khỏi hóa đơn nháp (và hủy hóa đơn nháp nếu không còn dòng nào), chuyển charge gốc sang `cancelled`.
     - Nếu hóa đơn gốc đã **`posted`**: **bất biến hóa đơn gốc**, tự động sinh bản ghi điều chỉnh `tbu.tuition.charge` (`charge_type='drop_adjustment'`, `charge_key=...-DROP`) và sinh phiếu ghi có nháp **`account.move` (`move_type='out_refund'`)** bù trừ chính xác số tiền của học phần đã rút, chuyển charge gốc sang `adjusted`.
4. **Mở rộng Truy vết Nhẹ trên `account.move` (`_inherit = 'account.move'`):**
   - Bổ sung `tbu_student_id`, `tbu_semester_id`, `tbu_billing_batch_id`, `tbu_charge_ids` và Safe Portal Labels (`tbu_semester_code`, `tbu_semester_name`) để truy vết hai chiều giữa công nợ TBU và chứng từ kế toán Odoo 20.0 mà không sửa lõi `account`.
5. **Cổng Công nợ & Hóa đơn Sinh viên (`TbuFinancePortalController`):**
   - `GET /my/tbu/student/finance` và `GET /my/tbu/student/finance/invoice/<int:move_id>` (`auth='user'`, `readonly=True`, **0 `.sudo()`**).
   - Hiển thị tổng học phí đã phát hành, tổng điều chỉnh/ghi có, đã thanh toán, còn nợ (`amount_residual`), danh sách hóa đơn & phiếu ghi có đã `posted` của chính sinh viên; tuyệt đối ẩn hóa đơn `draft`/`cancel` và trả `403 Forbidden` với mọi truy cập IDOR.

### 1.3. Ranh giới ngoài phạm vi (`Out of Scope`) & Quy tắc Bảo vệ Module Đã `DONE`

- **KHÔNG** hard-code bất kỳ đơn giá tín chỉ, hệ số học lại/cải thiện, hay mức miễn giảm nào trong Python (ADR-004).
- **KHÔNG** sửa bất kỳ file nào trong `server\`, `tbu_base`..`tbu_grading`. Mọi mở rộng quyền Kế toán (`account.group_account_invoice`) nằm trong `custom_addons/tbu_finance/security/tbu_finance_security.xml`; mọi mở rộng field trên `account.move` nằm trong `custom_addons/tbu_finance/models/account_move.py`.
- **KHÔNG** tích hợp cổng thanh toán trực tuyến bên ngoài (VNPay/MoMo/QR) hay xuất hóa đơn điện tử thuế (MISA/VNPT) trong phạm vi `P09`. Việc ghi nhận thanh toán kế toán sử dụng luồng tiêu chuẩn của `account` (`account.payment.register` / `account.payment`).

---

## 2. Mở rộng Nhóm quyền Kế toán & Tương thích `tbu_base` (ADR-006)

### 2.1. Khai báo `security/tbu_finance_security.xml`

```xml
<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <data noupdate="0">
        <!-- Cấp quyền lập & quản lý hóa đơn chuẩn Odoo 20.0 cho Kế toán TBU-UIS -->
        <!-- Giữ nguyên base.group_user qua Command.link để bảo toàn 100% test tbu_base -->
        <record id="tbu_base.group_tbu_accountant" model="res.groups">
            <field name="implied_ids" eval="[Command.link(ref('account.group_account_invoice'))]"/>
        </record>
    </data>
</odoo>
```

### 2.2. Xác minh Tính An toàn & Tương thích trên Odoo 20.0

| Khía cạnh kiểm tra | Kết quả xác minh trực tiếp trên source `tbu_base` & `account` |
|---|---|
| **Tương thích `tbu_base` tests** | `test_tbu_base_security.py` (L123) dùng `self.assertIn(group_user, self.group_accountant.implied_ids)` và (L137) `self.assertFalse(user_accountant.share)`. Dùng `Command.link(ref('account.group_account_invoice'))` giữ nguyên `base.group_user`, và `account.group_account_invoice` là Internal group (`implies base.group_user`) nên `share` vẫn là `False` → **100% PASS**. |
| **Quyền Kế toán trên `account` (0 `.sudo()`)** | Theo `server/odoo/addons/account/security/ir.access.csv`: `account.group_account_invoice` cấp `crud` trên `account.move`, `account.move.line`, `account.payment`, `cru` trên `account.payment.register`, `r` trên `account.journal`; `base.group_user` đã có `r` trên `account.account`. Kế toán thao tác trọn luồng sinh/sửa/vào sổ/hủy/ghi có `account.move` mà **không cần `.sudo()`**. |
| **Cô lập tuyệt đối Kế toán ↔ Đào tạo/Điểm** | Kế toán giữ **`0` quyền** trên `tbu_grading`, `tbu_records`, `tbu_curriculum`, `tbu_scheduling`, và các trường PII của `tbu.student`. |
| **Cô lập tuyệt đối Đào tạo/Khoa/GV ↔ Tài chính** | `group_tbu_academic_office`, `group_tbu_faculty_leader`, `group_tbu_lecturer` không có `account.group_account_invoice` và không có dòng nào trong `tbu_finance/security/ir.access.csv` → **`0` quyền** trên toàn bộ model `tbu_finance` và `account.move`. |
| **Quyền Portal Sinh viên trên `account.move` (0 `.sudo()`)** | `group_tbu_student` implies `base.group_portal`. Theo `account/security/ir.access.csv` (L32, L36): `base.group_portal` sẵn có `r` trên `account.move` và `account.move.line` với domain `[('state', 'not in', ('cancel', 'draft')), ('move_type', 'in', ('out_invoice', 'out_refund', 'in_invoice', 'in_refund')), ('partner_id', 'child_of', [user.commercial_partner_id.id])]`. Do `tbu.student.partner_id == tbu.student.user_id.partner_id` (được ràng buộc tại `tbu_people`), Sinh viên đọc trực tiếp hóa đơn/credit note đã `posted` của chính mình mà **không cần `.sudo()`** và tự động bị chặn với hóa đơn `draft`/`cancel` hoặc hóa đơn SV khác! |

---

## 3. Sơ đồ ERD (`erDiagram`)

```mermaid
erDiagram
    tbu_semester |o--o{ tbu_tuition_fee_schedule : "semester_id (restrict)"
    tbu_tuition_fee_schedule }o--o{ tbu_cohort : "cohort_ids (M2M)"
    tbu_tuition_fee_schedule }o--o{ tbu_major : "major_ids (M2M)"
    account_journal |o--o{ tbu_tuition_fee_schedule : "journal_id (restrict)"
    account_account |o--o{ tbu_tuition_fee_schedule : "income_account_id (restrict)"
    res_currency ||--o{ tbu_tuition_fee_schedule : "currency_id (restrict)"

    tbu_student ||--o{ tbu_tuition_exemption : "student_id (restrict)"
    tbu_semester |o--o{ tbu_tuition_exemption : "semester_id (restrict)"
    res_currency ||--o{ tbu_tuition_exemption : "currency_id (restrict)"

    tbu_semester ||--o{ tbu_tuition_billing_batch : "semester_id (restrict)"
    account_journal ||--o{ tbu_tuition_billing_batch : "journal_id (restrict)"
    account_account |o--o{ tbu_tuition_billing_batch : "income_account_id (restrict)"

    tbu_student ||--o{ tbu_tuition_charge : "student_id (restrict)"
    tbu_semester ||--o{ tbu_tuition_charge : "semester_id (restrict)"
    tbu_enrollment ||--o{ tbu_tuition_charge : "enrollment_id (restrict)"
    tbu_tuition_fee_schedule ||--o{ tbu_tuition_charge : "fee_schedule_id (restrict)"
    tbu_tuition_exemption |o--o{ tbu_tuition_charge : "exemption_id (restrict)"
    tbu_tuition_billing_batch |o--o{ tbu_tuition_charge : "billing_batch_id (restrict)"
    tbu_tuition_charge |o--o{ tbu_tuition_charge : "origin_charge_id (restrict)"
    account_move |o--o{ tbu_tuition_charge : "invoice_id (restrict)"
    account_move_line |o--o{ tbu_tuition_charge : "invoice_line_id (set null)"

    tbu_student |o--o{ account_move : "tbu_student_id (restrict)"
    tbu_semester |o--o{ account_move : "tbu_semester_id (restrict)"
    tbu_tuition_billing_batch |o--o{ account_move : "tbu_billing_batch_id (restrict)"
```

---

## 4. Data Dictionary Chi tiết

### Quy ước Phân nhóm Trường (`groups=`) dùng chung trong `tbu_finance`

- `FINANCE_ADMIN = 'tbu_base.group_tbu_accountant,tbu_base.group_tbu_sys_admin'`
- `FINANCE_STUDENT = 'tbu_base.group_tbu_accountant,tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_student'`
- Mọi trường liên kết tới model mà Sinh viên không có quyền đọc (`tbu.semester`, `tbu.tuition.fee.schedule`, `tbu.tuition.exemption`, `tbu.tuition.billing.batch`) đều đặt `groups=FINANCE_ADMIN` trên `tbu.tuition.charge` và `account.move`; thay vào đó cung cấp các trường **Safe Portal Labels** (`Char`, `compute_sudo=True`, `store=True`, `readonly=True`) để Portal hiển thị mượt mà mà **không cần `.sudo()`**.

---

### 4.1. Model `tbu.tuition.fee.schedule` — Biểu giá tín chỉ phiên bản hóa

- **Bảng DB:** `tbu_tuition_fee_schedule`
- **`_rec_name`:** `name`, **`_rec_names_search`:** `['code', 'name']`
- **`_order`:** `effective_from_date desc, code asc, id desc`

| Field | Kiểu | Bắt buộc / Mặc định | `ondelete` / `index` / `compute` | Mô tả nghiệp vụ |
|---|---|---|---|---|
| `code` | `Char` | `required=True`, `trim=True` | `index=True` | Mã biểu giá duy nhất (không phân biệt hoa/thường), chỉ gồm `[A-Za-z0-9_.-]+`, VD: `FEE-2026-CNTT-K20` |
| `name` | `Char` | `required=True`, `trim=True` | `index=True` | Tên biểu giá học phí |
| `company_id` | `Many2one('res.company')` | `required=True`, default `self.env.company` | `ondelete='restrict'`, `index=True` | Đơn vị/Công ty áp dụng |
| `currency_id` | `Many2one('res.currency')` | `required=True`, default `company_id.currency_id` | `ondelete='restrict'` | Tiền tệ đơn giá (mặc định tiền tệ công ty) |
| `effective_from_date` | `Date` | `required=True` | `index=True` | Ngày bắt đầu hiệu lực |
| `effective_to_date` | `Date` | `default=False` | `index=True` | Ngày kết thúc hiệu lực (để trống = vô thời hạn cho đến khi lưu trữ) |
| `semester_id` | `Many2one('tbu.semester')` | `default=False` | `ondelete='restrict'`, `index=True` | Học kỳ áp dụng cụ thể (tùy chọn; để trống = mọi học kỳ nằm trong khoảng hiệu lực) |
| `cohort_ids` | `Many2many('tbu.cohort')` | `relation='tbu_fee_schedule_cohort_rel'` | `index` tự động | Danh sách Khóa tuyển sinh áp dụng (trống = mọi khóa) |
| `major_ids` | `Many2many('tbu.major')` | `relation='tbu_fee_schedule_major_rel'` | `index` tự động | Danh sách Ngành đào tạo áp dụng (trống = mọi ngành) |
| `degree_level` | `Selection` | `default=False` | `index=True` | Khớp 100% `tbu.major.degree_level`: `('bachelor', 'Đại học')`, `('engineer', 'Kỹ sư')`, `('master', 'Thạc sĩ')`, `('doctor', 'Tiến sĩ')`, `('college', 'Cao đẳng')` (trống = mọi trình độ) |
| `training_type` | `Selection` | `default=False` | `index=True` | Khớp 100% `tbu.major.training_type`: `('regular', 'Chính quy')`, `('in_service', 'Vừa làm vừa học')`, `('bridging', 'Liên thông')`, `('second_degree', 'Văn bằng 2')` (trống = mọi hình thức) |
| `unit_price_per_credit` | `Monetary` | `required=True`, `currency_field='currency_id'` | — | Đơn giá trên 1 tín chỉ (`> 0`, không hard-code) |
| `retake_multiplier` | `Float` | `required=True`, `default=1.0`, `digits=(6, 4)` | — | Hệ số nhân khi đăng ký học lại (`enrollment_type='retake'`, `> 0`) |
| `improvement_multiplier` | `Float` | `required=True`, `default=1.0`, `digits=(6, 4)` | — | Hệ số nhân khi đăng ký học cải thiện (`enrollment_type='improvement'`, `> 0`) |
| `journal_id` | `Many2one('account.journal')` | `default=False`, `domain="[('type', '=', 'sale'), ('company_id', '=', company_id)]"` | `ondelete='restrict'` | Sổ nhật ký doanh thu ưu tiên cho biểu giá này (tùy chọn; rỗng sẽ lấy từ `billing.batch`) |
| `income_account_id` | `Many2one('account.account')` | `default=False`, `domain="[('account_type', 'in', ('income', 'income_other')), ('company_ids', 'in', [company_id])]"` | `ondelete='restrict'` | Tài khoản doanh thu ưu tiên (tùy chọn; rỗng sẽ lấy từ `billing.batch` hoặc `journal_id.default_account_id`) |
| `state` | `Selection` | `required=True`, `default='draft'`, `readonly=True`, `copy=False` | `index=True` | `('draft', 'Nháp')`, `('active', 'Đang hiệu lực')`, `('archived', 'Đã lưu trữ')` |
| `active` | `Boolean` | `default=True` | `index=True` | Cờ hoạt động |
| `note` | `Text` | `default=False` | — | Ghi chú / Căn cứ quyết định ban hành học phí |
| `charge_count` | `Integer` | `compute='_compute_charge_count'` | `store=False` | Số bản ghi công nợ đã áp dụng biểu giá này |

#### API nghiệp vụ trên `tbu.tuition.fee.schedule`
- **`resolve_fee_schedule(student, semester, target_date=None)`** (`@api.model`):
  1. Xác định `check_date = target_date or semester.start_date or fields.Date.context_today(self)`.
  2. Tìm toàn bộ bản ghi `tbu.tuition.fee.schedule` thỏa: `state == 'active'`, `active == True`, `company_id == self.env.company.id`, `effective_from_date <= check_date`, `(| effective_to_date is False | effective_to_date >= check_date)`.
  3. Lọc theo phạm vi khớp đối tượng sinh viên & học kỳ:
     - Nếu `s.semester_id`: bắt buộc `s.semester_id == semester`.
     - Nếu `s.cohort_ids`: bắt buộc `student.cohort_id in s.cohort_ids`.
     - Nếu `s.major_ids`: bắt buộc `student.major_id in s.major_ids`.
     - Nếu `s.degree_level`: bắt buộc `student.major_id.degree_level == s.degree_level`.
     - Nếu `s.training_type`: bắt buộc `student.major_id.training_type == s.training_type`.
  4. Chấm điểm đặc thù (**Specificity Score** — hoàn toàn tất định, **Khóa+Ngành > Ngành > Khóa > Hệ/Trình độ > Mặc định**):
     - `score = (16 if s.major_ids else 0) + (8 if s.cohort_ids else 0) + (4 if s.training_type else 0) + (2 if s.degree_level else 0) + (1 if s.semester_id else 0)`
     - Bảng đối chiếu điểm đặc thù:
       - `Khóa + Ngành (+ Học kỳ)`: `24` (`25`)
       - `Ngành (+ Học kỳ)`: `16` (`17`)
       - `Khóa (+ Học kỳ)`: `8` (`9`)
       - `Hình thức đào tạo (+ Trình độ)`: `4` (`6`)
       - `Trình độ đào tạo`: `2`
       - `Học kỳ (mặc định kỳ)`: `1`
       - `Mặc định toàn trường`: `0`
  5. Sắp xếp ứng viên giảm dần theo tuple `(score, s.effective_from_date, s.id)` và trả về bản ghi đầu tiên.
  6. Nếu không tìm thấy ứng viên nào → `raise ValidationError(_('Không tìm thấy biểu giá học phí đang hiệu lực phù hợp cho sinh viên ...'))` (tuyệt đối không fallback giá hard-code).
- **`get_multiplier_for_enrollment_type(enrollment_type)`**:
  - `'retake'` → `self.retake_multiplier`
  - `'improvement'` → `self.improvement_multiplier`
  - `'normal'`, `'override'` → `1.0`

---

### 4.2. Model `tbu.tuition.exemption` — Chính sách / Bản ghi Miễn giảm Học phí

- **Bảng DB:** `tbu_tuition_exemption`
- **`_rec_name`:** `name`, **`_rec_names_search`:** `['code', 'name', 'student_code', 'student_name']`
- **`_order`:** `effective_from_date desc, code asc, id desc`

| Field | Kiểu | Bắt buộc / Mặc định | `ondelete` / `index` / `compute` | Mô tả nghiệp vụ |
|---|---|---|---|---|
| `code` | `Char` | `required=True`, `trim=True` | `index=True` | Mã quyết định/hồ sơ miễn giảm duy nhất (không phân biệt hoa/thường), VD: `EX-2026-SV001-01` |
| `name` | `Char` | `required=True`, `trim=True` | `index=True` | Tên chính sách miễn giảm (VD: `Miễn giảm 50% hộ cận nghèo`) |
| `company_id` | `Many2one('res.company')` | `required=True`, default `self.env.company` | `ondelete='restrict'`, `index=True` | Công ty áp dụng |
| `currency_id` | `Many2one('res.currency')` | `required=True`, default `company_id.currency_id` | `ondelete='restrict'` | Tiền tệ áp dụng cho `discount_amount` và `max_discount_amount` |
| `student_id` | `Many2one('tbu.student')` | `required=True` | `ondelete='restrict'`, `index=True` | Sinh viên được hưởng miễn giảm |
| `student_code` | `Char` | `related='student_id.student_code'` | `store=True`, `readonly=True`, `index=True`, `compute_sudo=True` | Mã SV phục vụ tra cứu nhanh |
| `student_name` | `Char` | `related='student_id.name'` | `store=True`, `readonly=True`, `compute_sudo=True` | Họ tên SV |
| `semester_id` | `Many2one('tbu.semester')` | `default=False` | `ondelete='restrict'`, `index=True` | Học kỳ áp dụng cụ thể (tùy chọn; rỗng = áp dụng mọi học kỳ trong khoảng ngày hiệu lực) |
| `effective_from_date` | `Date` | `required=True` | `index=True` | Ngày bắt đầu hiệu lực |
| `effective_to_date` | `Date` | `default=False` | `index=True` | Ngày kết thúc hiệu lực (tùy chọn) |
| `discount_type` | `Selection` | `required=True`, `default='percent'` | `index=True` | `('percent', 'Theo tỷ lệ (%)')`, `('fixed_amount', 'Số tiền cố định')` |
| `discount_percent` | `Float` | `default=0.0`, `digits=(6, 2)` | — | Tỷ lệ giảm giá trong `(0, 100]` khi `discount_type='percent'` |
| `discount_amount` | `Monetary` | `default=0.0`, `currency_field='currency_id'` | — | Số tiền miễn giảm cố định (`> 0`) khi `discount_type='fixed_amount'` (hạn mức tối đa trong 1 học kỳ) |
| `max_discount_amount` | `Monetary` | `default=0.0`, `currency_field='currency_id'` | — | Trần giảm giá tối đa trong 1 học kỳ cho loại `percent` (`0` = không giới hạn trần) |
| `reason` | `Text` | `required=True` | — | Lý do / Số quyết định miễn giảm |
| `state` | `Selection` | `required=True`, `default='draft'`, `readonly=True`, `copy=False` | `index=True` | `('draft', 'Nháp')`, `('approved', 'Đã duyệt')`, `('cancelled', 'Đã hủy')` |
| `approved_by_id` | `Many2one('res.users')` | `default=False`, `readonly=True`, `copy=False` | `ondelete='restrict'` | Kế toán phê duyệt |
| `approved_at` | `Datetime` | `default=False`, `readonly=True`, `copy=False` | — | Thời điểm phê duyệt |
| `active` | `Boolean` | `default=True` | `index=True` | Cờ hoạt động |
| `charge_count` | `Integer` | `compute='_compute_charge_count'` | `store=False` | Số công nợ đã tham chiếu miễn giảm này |

#### Quy tắc Áp dụng Miễn giảm (`resolve_exemption_and_discount`)
- Chỉ xét bản ghi `state == 'approved'`, `active == True`, `student_id == student`, `company_id == company`, `currency_id == currency`, `effective_from_date <= check_date`, `(| effective_to_date is False | effective_to_date >= check_date)`, và `(| semester_id is False | semester_id == semester)`.
- Khi tính cho 1 học kỳ của sinh viên (duyệt theo `enrollment.id ASC` để hoàn toàn tất định):
  - Với mỗi ứng viên `ex`, tính phần hạn mức miễn giảm còn lại của `ex` trong học kỳ đó (tính từ tổng `discount_amount` của các `tbu.tuition.charge` đang hiệu lực `charge_type='tuition'`, `state in ('draft', 'invoiced')` đã dùng `exemption_id = ex` cho `(student_id, semester_id)`):
    - Nếu `ex.discount_type == 'percent'`:
      - `raw = round_half_up(gross_dec * Decimal(str(ex.discount_percent)) / Decimal('100'), dp)`
      - Nếu `ex.max_discount_amount > 0`: `cap_left = max(Decimal('0'), cap_dec - already_used_dec)`, `disc = min(raw, cap_left, gross_dec)`.
      - Ngược lại: `disc = min(raw, gross_dec)`.
    - Nếu `ex.discount_type == 'fixed_amount'`:
      - `cap_left = max(Decimal('0'), fixed_dec - already_used_dec)`
      - `disc = min(cap_left, gross_dec)`
  - Nếu có nhiều chính sách `approved` cùng khớp cho SV trong học kỳ: chọn **1 chính sách có lợi nhất** theo tuple giảm dần `(disc, 1 if ex.semester_id else 0, ex.effective_from_date, ex.id)` (không cộng dồn nhiều chính sách).
  - Nếu `disc == 0` (ví dụ hạn mức cố định đã dùng hết ở các môn trước): `exemption_id = False`, `discount_amount = 0`.

---

### 4.3. Model `tbu.tuition.charge` — Công nợ Học phí theo Đăng ký / Điều chỉnh

- **Bảng DB:** `tbu_tuition_charge`
- **`_rec_name`:** `charge_key`, **`_rec_names_search`:** `['charge_key', 'student_code', 'student_name', 'course_code', 'course_name', 'semester_code', 'invoice_number']`
- **`_order`:** `semester_code desc, student_code asc, id asc`

| Field | Kiểu | Bắt buộc / Mặc định | `ondelete` / `index` / `compute` / `groups` | Mô tả nghiệp vụ |
|---|---|---|---|---|
| `charge_key` | `Char` | `required=True`, `readonly=True`, `copy=False`, `trim=True` | **`UniqueIndex('(charge_key)')`** | Khóa chống trùng tuyệt đối: `TUIT-S{sem_id}-ST{stu_id}-E{enr_id}-REG` hoặc `...-DROP` |
| `charge_type` | `Selection` | `required=True`, `default='tuition'`, `readonly=True`, `copy=False` | `index=True` | `('tuition', 'Học phí đăng ký')`, `('drop_adjustment', 'Điều chỉnh rút/đổi lớp')` |
| `company_id` | `Many2one('res.company')` | `required=True`, default `self.env.company`, `readonly=True` | `ondelete='restrict'`, `index=True` | Công ty |
| `currency_id` | `Many2one('res.currency')` | `required=True`, `readonly=True` | `ondelete='restrict'` | Tiền tệ lấy từ `fee_schedule_id.currency_id` |
| `student_id` | `Many2one('tbu.student')` | `required=True`, `readonly=True` | `ondelete='restrict'`, `index=True`, `groups=FINANCE_STUDENT` | Sinh viên phát sinh công nợ |
| `semester_id` | `Many2one('tbu.semester')` | `required=True`, `readonly=True` | `ondelete='restrict'`, `index=True`, `groups=FINANCE_ADMIN` | Học kỳ phát sinh |
| `enrollment_id` | `Many2one('tbu.enrollment')` | `required=True`, `readonly=True` | `ondelete='restrict'`, `index=True`, `groups=FINANCE_STUDENT` | Bản ghi đăng ký học phần gốc |
| `fee_schedule_id` | `Many2one('tbu.tuition.fee.schedule')` | `required=True`, `readonly=True` | `ondelete='restrict'`, `index=True`, `groups=FINANCE_ADMIN` | Biểu giá đã áp dụng |
| `exemption_id` | `Many2one('tbu.tuition.exemption')` | `default=False`, `readonly=True` | `ondelete='restrict'`, `index=True`, `groups=FINANCE_ADMIN` | Miễn giảm đã áp dụng (nếu có) |
| `billing_batch_id` | `Many2one('tbu.tuition.billing.batch')` | `default=False`, `readonly=True` | `ondelete='restrict'`, `index=True`, `groups=FINANCE_ADMIN` | Đợt tính học phí sinh ra bản ghi |
| `origin_charge_id` | `Many2one('tbu.tuition.charge')` | `default=False`, `readonly=True` | `ondelete='restrict'`, `index=True`, `groups=FINANCE_STUDENT` | Charge `tuition` gốc (bắt buộc có khi `charge_type='drop_adjustment'`, rỗng khi `'tuition'`) |
| `enrollment_type_snapshot` | `Selection` | `required=True`, `readonly=True` | — | Bản chụp `enrollment.enrollment_type`: `normal` / `retake` / `improvement` / `override` |
| `credits_snapshot` | `Float` | `required=True`, `digits=(5, 2)`, `readonly=True` | — | Bản chụp số tín chỉ từ `enrollment.credits_snapshot` (`> 0`) |
| `unit_price` | `Monetary` | `required=True`, `currency_field='currency_id'`, `readonly=True` | — | Đơn giá 1 tín chỉ tại thời điểm tính (`> 0`) |
| `multiplier` | `Float` | `required=True`, `default=1.0`, `digits=(6, 4)`, `readonly=True` | — | Hệ số nhân (`1.0` / `retake_multiplier` / `improvement_multiplier`, `> 0`) |
| `gross_amount` | `Monetary` | `required=True`, `currency_field='currency_id'`, `readonly=True` | — | Thành tiền trước miễn giảm (`>= 0`, làm tròn `Decimal` `ROUND_HALF_UP`) |
| `discount_amount` | `Monetary` | `required=True`, `default=0.0`, `currency_field='currency_id'`, `readonly=True` | — | Số tiền miễn giảm (`0 <= discount_amount <= gross_amount`) |
| `net_amount` | `Monetary` | `required=True`, `currency_field='currency_id'`, `readonly=True` | — | Thành tiền thực thu / thực hoàn (`gross_amount - discount_amount >= 0`) |
| `signed_net_amount` | `Monetary` | `compute='_compute_signed_net_amount'`, `store=True`, `currency_field='currency_id'`, `readonly=True` | — | `+net_amount` nếu `charge_type='tuition'` và `state != 'cancelled'`; `-net_amount` nếu `charge_type='drop_adjustment'` và `state != 'cancelled'`; `0.0` nếu `state='cancelled'` |
| `invoice_id` | `Many2one('account.move')` | `default=False`, `readonly=True`, `copy=False` | `ondelete='restrict'`, `index=True`, `groups=FINANCE_STUDENT` | Hóa đơn (`out_invoice`) hoặc Phiếu ghi có (`out_refund`) tương ứng |
| `invoice_line_id` | `Many2one('account.move.line')` | `default=False`, `readonly=True`, `copy=False` | `ondelete='set null'`, `index=True`, `groups=FINANCE_STUDENT` | Dòng chi tiết trên `account.move` tương ứng |
| `invoice_state` | `Selection` | `related='invoice_id.state'`, `store=True`, `readonly=True`, `compute_sudo=True` | `index=True` | Trạng thái hóa đơn (`draft` / `posted` / `cancel` / `False`) — dùng trực tiếp trong domain `ir.access` của Sinh viên (`invoice_state = 'posted'`) |
| `payment_state` | `Selection` | `related='invoice_id.payment_state'`, `store=True`, `readonly=True`, `compute_sudo=True` | `index=True` | Trạng thái thanh toán của hóa đơn (`not_paid`, `partial`, `in_payment`, `paid`, `reversed`, ...) |
| `state` | `Selection` | `required=True`, `default='draft'`, `readonly=True`, `copy=False` | `index=True` | `('draft', 'Nháp')`, `('invoiced', 'Đã lập hóa đơn')`, `('adjusted', 'Đã điều chỉnh')`, `('cancelled', 'Đã hủy')` |
| **Safe Portal Labels** | | | `compute='_compute_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | Tránh Portal đọc các model không có quyền |
| `student_code` | `Char` | — | `index=True` | Mã sinh viên |
| `student_name` | `Char` | — | — | Họ tên sinh viên |
| `semester_code` | `Char` | — | `index=True` | Mã học kỳ |
| `semester_name` | `Char` | — | — | Tên học kỳ |
| `course_code` | `Char` | — | `index=True` | Mã học phần (lấy từ `enrollment_id.course_code`) |
| `course_name` | `Char` | — | — | Tên học phần (lấy từ `enrollment_id.course_name`) |
| `section_code` | `Char` | — | `index=True` | Mã lớp học phần (lấy từ `enrollment_id.section_code`) |
| `fee_schedule_code` | `Char` | — | — | Mã biểu giá áp dụng |
| `exemption_code` | `Char` | — | — | Mã chính sách miễn giảm (hoặc `False`) |
| `invoice_number` | `Char` | — | `index=True` | Số hóa đơn/phiếu ghi có (`invoice_id.name`, cập nhật khi post) |

---

### 4.4. Model `tbu.tuition.billing.batch` — Đợt tính Học phí & Sinh Hóa đơn Hàng loạt

- **Bảng DB:** `tbu_tuition_billing_batch`
- **`_rec_name`:** `name`, **`_rec_names_search`:** `['code', 'name']`
- **`_order`:** `invoice_date desc, id desc`

| Field | Kiểu | Bắt buộc / Mặc định | `ondelete` / `index` / `compute` | Mô tả nghiệp vụ |
|---|---|---|---|---|
| `code` | `Char` | `required=True`, `trim=True` | `index=True` | Mã đợt tính học phí duy nhất (không phân biệt hoa/thường), VD: `BILL-2026-HK1-01` |
| `name` | `Char` | `required=True`, `trim=True` | `index=True` | Tên đợt tính học phí |
| `company_id` | `Many2one('res.company')` | `required=True`, default `self.env.company` | `ondelete='restrict'`, `index=True` | Công ty lập hóa đơn |
| `currency_id` | `Many2one('res.currency')` | `related='company_id.currency_id'` | `store=True`, `readonly=True` | Tiền tệ tổng hợp của đợt |
| `semester_id` | `Many2one('tbu.semester')` | `required=True` | `ondelete='restrict'`, `index=True` | Học kỳ tính học phí (bắt buộc `semester_id.state in ('open', 'closed')`) |
| `journal_id` | `Many2one('account.journal')` | `required=True`, `domain="[('type', '=', 'sale'), ('company_id', '=', company_id)]"` | `ondelete='restrict'` | Sổ nhật ký bán hàng mặc định cho đợt |
| `income_account_id` | `Many2one('account.account')` | `default=False`, `domain="[('account_type', 'in', ('income', 'income_other')), ('company_ids', 'in', [company_id])]"` | `ondelete='restrict'` | Tài khoản doanh thu mặc định (nếu trống sẽ fallback về `journal_id.default_account_id`) |
| `invoice_date` | `Date` | `required=True`, default `fields.Date.context_today` | `index=True` | Ngày lập hóa đơn / phiếu ghi có |
| `due_date` | `Date` | `required=True`, default `fields.Date.context_today` | — | Hạn thanh toán (`due_date >= invoice_date`) |
| `state` | `Selection` | `required=True`, `default='draft'`, `readonly=True`, `copy=False` | `index=True` | `('draft', 'Nháp')`, `('generated', 'Đã sinh công nợ & hóa đơn')`, `('done', 'Đã chốt đợt')` |
| `charge_ids` | `One2many('tbu.tuition.charge', 'billing_batch_id')` | `readonly=True` | — | Danh sách công nợ thuộc đợt |
| `invoice_ids` | `One2many('account.move', 'tbu_billing_batch_id')` | `readonly=True` | — | Danh sách hóa đơn & phiếu ghi có sinh từ đợt |
| `charge_count` | `Integer` | `compute='_compute_totals'` | `store=False` | Số dòng công nợ thuộc đợt |
| `invoice_count` | `Integer` | `compute='_compute_totals'` | `store=False` | Số hóa đơn `out_invoice` (khác `cancel`) liên quan tới đợt |
| `credit_note_count` | `Integer` | `compute='_compute_totals'` | `store=False` | Số phiếu ghi có `out_refund` (khác `cancel`) liên quan tới đợt |
| `total_gross_amount` | `Monetary` | `compute='_compute_totals'`, `currency_field='currency_id'` | `store=True` | Tổng học phí gốc (`tuition`, chưa hủy) |
| `total_discount_amount` | `Monetary` | `compute='_compute_totals'`, `currency_field='currency_id'` | `store=True` | Tổng miễn giảm (`tuition`, chưa hủy) |
| `total_net_amount` | `Monetary` | `compute='_compute_totals'`, `currency_field='currency_id'` | `store=True` | Tổng công nợ ròng (`sum(charge.signed_net_amount)`) |
| `generated_at` | `Datetime` | `default=False`, `readonly=True`, `copy=False` | — | Thời điểm chạy sinh công nợ gần nhất |
| `generated_by_id` | `Many2one('res.users')` | `default=False`, `readonly=True`, `copy=False` | `ondelete='restrict'` | Người chạy sinh công nợ gần nhất |
| `note` | `Text` | `default=False` | — | Ghi chú đợt tính học phí |

---

### 4.5. Mở rộng nhẹ `_inherit = 'account.move'` (`models/account_move.py`)

| Field | Kiểu | Bắt buộc / Mặc định | `ondelete` / `index` / `groups` | Mô tả nghiệp vụ |
|---|---|---|---|---|
| `tbu_student_id` | `Many2one('tbu.student')` | `default=False`, `copy=False`, `readonly=True` | `ondelete='restrict'`, `index='btree_not_null'`, `groups=FINANCE_STUDENT` | Sinh viên chủ hóa đơn/phiếu ghi có TBU |
| `tbu_semester_id` | `Many2one('tbu.semester')` | `default=False`, `copy=False`, `readonly=True` | `ondelete='restrict'`, `index='btree_not_null'`, `groups=FINANCE_ADMIN` | Học kỳ phát sinh (ẩn với Portal để không kích hoạt đọc `tbu.semester`) |
| `tbu_billing_batch_id` | `Many2one('tbu.tuition.billing.batch')` | `default=False`, `copy=False`, `readonly=True` | `ondelete='restrict'`, `index='btree_not_null'`, `groups=FINANCE_ADMIN` | Đợt tính học phí sinh ra hóa đơn |
| `tbu_charge_ids` | `One2many('tbu.tuition.charge', 'invoice_id')` | `readonly=True` | `groups=FINANCE_STUDENT` | Liên kết ngược tới các bản ghi công nợ học phí |
| `tbu_semester_code` | `Char` | `compute='_compute_tbu_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | `index='btree_not_null'` | Safe Portal Label: mã học kỳ |
| `tbu_semester_name` | `Char` | `compute='_compute_tbu_safe_labels'`, `compute_sudo=True`, `store=True`, `readonly=True` | — | Safe Portal Label: tên học kỳ |

> **Chống sai lệch dữ liệu trên `account.move`:** Nếu `tbu_student_id` được gắn, `partner_id` bắt buộc phải khớp `tbu_student_id.partner_id` (kiểm tra bằng `@api.constrains('tbu_student_id', 'partner_id')`). Đồng thời đảm bảo `tbu_charge_ids.invoice_number` được đồng bộ qua `@api.depends('invoice_id.name', 'invoice_id.state')` trên `tbu.tuition.charge`.

---

## 5. Ràng buộc Dữ liệu Odoo 20.0, Toán học `Decimal` & Thuật toán Sinh Hóa đơn

### 5.1. SQL Constraints & Indexes (`odoo/orm/table_objects.py`)

Tuân thủ 100% `D:\coding\Odoo_20\server\odoo\orm\table_objects.py` (mọi thuộc tính bắt đầu bằng `_`, không kết thúc bằng `_not_null`):

| Model | Tên thuộc tính | Khai báo Odoo 20.0 | Mục đích |
|---|---|---|---|
| `tbu.tuition.fee.schedule` | `_code_lower_uniq` | `models.UniqueIndex('(LOWER(code))', 'Mã biểu giá học phí đã tồn tại.')` | Mã duy nhất không phân biệt hoa/thường |
| `tbu.tuition.fee.schedule` | `_unit_price_positive` | `models.Constraint('CHECK (unit_price_per_credit > 0)', 'Đơn giá tín chỉ phải lớn hơn 0.')` | Cấm đơn giá `<= 0` |
| `tbu.tuition.fee.schedule` | `_multipliers_positive` | `models.Constraint('CHECK (retake_multiplier > 0 AND improvement_multiplier > 0)', 'Hệ số học lại và học cải thiện phải lớn hơn 0.')` | Cấm hệ số `<= 0` |
| `tbu.tuition.fee.schedule` | `_effective_dates_valid` | `models.Constraint('CHECK (effective_to_date IS NULL OR effective_to_date >= effective_from_date)', 'Ngày kết thúc hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.')` | Đảm bảo khoảng ngày hợp lệ |
| `tbu.tuition.fee.schedule` | `_lookup_state_dates_idx` | `models.Index('(company_id, state, active, effective_from_date, effective_to_date)')` | Tối ưu `resolve_fee_schedule` |
| `tbu.tuition.exemption` | `_code_lower_uniq` | `models.UniqueIndex('(LOWER(code))', 'Mã hồ sơ miễn giảm đã tồn tại.')` | Mã duy nhất không phân biệt hoa/thường |
| `tbu.tuition.exemption` | `_effective_dates_valid` | `models.Constraint('CHECK (effective_to_date IS NULL OR effective_to_date >= effective_from_date)', 'Ngày kết thúc hiệu lực miễn giảm phải >= ngày bắt đầu.')` | Khoảng ngày hợp lệ |
| `tbu.tuition.exemption` | `_percent_range_check` | `models.Constraint("CHECK (discount_type <> 'percent' OR (discount_percent > 0 AND discount_percent <= 100))", 'Tỷ lệ miễn giảm phải trong khoảng (0, 100].')` | Chặn tỷ lệ `<= 0` hoặc `> 100` |
| `tbu.tuition.exemption` | `_fixed_amount_check` | `models.Constraint("CHECK (discount_type <> 'fixed_amount' OR discount_amount > 0)", 'Số tiền miễn giảm cố định phải lớn hơn 0.')` | Chặn số tiền cố định `<= 0` |
| `tbu.tuition.exemption` | `_max_discount_non_negative` | `models.Constraint('CHECK (max_discount_amount IS NULL OR max_discount_amount >= 0)', 'Trần miễn giảm tối đa không được âm.')` | Chặn trần âm |
| `tbu.tuition.exemption` | `_student_state_idx` | `models.Index('(student_id, state, active, effective_from_date)')` | Tối ưu tra cứu miễn giảm theo SV |
| `tbu.tuition.charge` | `_charge_key_uniq` | **`models.UniqueIndex('(charge_key)', 'Khóa công nợ (charge_key) đã tồn tại — chống sinh trùng học phí.')`** | **Chốt chống trùng tuyệt đối ở tầng PostgreSQL** |
| `tbu.tuition.charge` | `_amounts_valid` | `models.Constraint('CHECK (credits_snapshot > 0 AND unit_price > 0 AND multiplier > 0 AND gross_amount >= 0 AND discount_amount >= 0 AND net_amount >= 0 AND discount_amount <= gross_amount)', 'Thông số số lượng, đơn giá, miễn giảm và thành tiền không hợp lệ.')` | Toàn vẹn giá trị tài chính |
| `tbu.tuition.charge` | `_drop_origin_consistency` | `models.Constraint("CHECK ((charge_type = 'drop_adjustment' AND origin_charge_id IS NOT NULL) OR (charge_type = 'tuition' AND origin_charge_id IS NULL))", 'Bản ghi điều chỉnh rút lớp bắt buộc gắn với bản ghi công nợ gốc.')` | Ràng buộc loại charge & `origin_charge_id` |
| `tbu.tuition.charge` | `_student_semester_state_idx` | `models.Index('(student_id, semester_id, state, invoice_state)')` | Tối ưu lọc Portal & Batch |
| `tbu.tuition.charge` | `_enrollment_type_idx` | `models.Index('(enrollment_id, charge_type)')` | Tối ưu tìm nhanh `reg_charge` khi rút lớp |
| `tbu.tuition.billing.batch` | `_code_lower_uniq` | `models.UniqueIndex('(LOWER(code))', 'Mã đợt tính học phí đã tồn tại.')` | Mã đợt duy nhất |
| `tbu.tuition.billing.batch` | `_due_date_valid` | `models.Constraint('CHECK (due_date >= invoice_date)', 'Hạn thanh toán phải lớn hơn hoặc bằng ngày lập hóa đơn.')` | Ngày đến hạn hợp lệ |

### 5.2. Ràng buộc Python (`@api.constrains`) & Bất biến Dữ liệu

1. **Định dạng `code`:** `^[A-Za-z0-9_.-]+$` cho `fee.schedule`, `exemption`, `billing.batch`.
2. **`tbu.tuition.fee.schedule`:**
   - Khi `state != 'draft'`: cấm sửa các trường tài chính & phạm vi cốt lõi (`code`, `company_id`, `currency_id`, `unit_price_per_credit`, `retake_multiplier`, `improvement_multiplier`, `effective_from_date`, `semester_id`, `cohort_ids`, `major_ids`, `degree_level`, `training_type`) — đảm bảo sửa biểu giá cho khóa/học kỳ mới phải tạo phiên bản mới, không làm biến đổi lịch sử khóa cũ (ADR-004). Chỉ cho phép cập nhật `effective_to_date`, `note`, `journal_id`, `income_account_id` hoặc chuyển `active -> archived`.
   - Cấm `unlink()` nếu `state != 'draft'` hoặc đã có `tbu.tuition.charge` tham chiếu.
3. **`tbu.tuition.exemption`:**
   - Khi `state == 'approved'`: cấm sửa các trường cốt lõi (`code`, `student_id`, `semester_id`, `effective_from_date`, `effective_to_date`, `discount_type`, `discount_percent`, `discount_amount`, `max_discount_amount`, `currency_id`).
   - Cấm chuyển `approved -> cancelled` nếu đã có bất kỳ `tbu.tuition.charge` nào tham chiếu (trạng thái `invoiced` hoặc `adjusted` hoặc hóa đơn `posted`).
   - Cấm `unlink()` nếu `state != 'draft'` hoặc đã có `tbu.tuition.charge` tham chiếu.
4. **`tbu.tuition.charge`:**
   - Mọi tạo/sửa `charge` đều đi qua engine nội bộ của `tbu_finance` (cấm sửa trực tiếp `charge_key`, `student_id`, `semester_id`, `enrollment_id`, `credits_snapshot`, `unit_price`, `multiplier`, `gross_amount`, `discount_amount`, `net_amount` sau khi đã `invoiced`/`adjusted`/`cancelled`).
   - Cấm `unlink()` khi `state != 'draft'` hoặc `invoice_id` đã tồn tại.
5. **`tbu.tuition.billing.batch`:**
   - `semester_id.state` phải là `'open'` hoặc `'closed'` (không cho tính học phí học kỳ `'draft'`).
   - `journal_id.type == 'sale'` và `journal_id.company_id == company_id`.
   - Nếu có `income_account_id`: `income_account_id.account_type in ('income', 'income_other')` và `company_id in income_account_id.company_ids`.
   - Khi `state != 'draft'`: cấm đổi `semester_id`, `company_id`, `journal_id`.
   - Khi `state == 'done'`: cấm chạy lại `action_generate_charges_and_invoices()` và cấm `unlink()`.

### 5.3. Chuẩn Toán học `decimal.Decimal` (`models/finance_math.py`)

Toàn bộ tính toán học phí dùng module thuần `models/finance_math.py` (không dùng phép nhân/trừ `float` thô):

```python
from decimal import Decimal, ROUND_HALF_UP

def quantize_money(amount_dec: Decimal, decimal_places: int) -> Decimal:
    quant = Decimal('1') if decimal_places == 0 else Decimal('1').scaleb(-decimal_places)
    return amount_dec.quantize(quant, rounding=ROUND_HALF_UP)

def compute_tuition_amounts(
    credits_snapshot,
    unit_price,
    multiplier,
    decimal_places,
    discount_type=None,
    discount_percent=0.0,
    discount_amount=0.0,
    max_discount_amount=0.0,
    already_used_discount=0.0,
):
    gross = quantize_money(
        Decimal(str(credits_snapshot)) * Decimal(str(unit_price)) * Decimal(str(multiplier)),
        decimal_places,
    )
    used = quantize_money(Decimal(str(already_used_discount or 0)), decimal_places)
    disc = Decimal('0')
    if discount_type == 'percent' and discount_percent:
        raw_disc = quantize_money(
            gross * Decimal(str(discount_percent)) / Decimal('100'),
            decimal_places,
        )
        if max_discount_amount and Decimal(str(max_discount_amount)) > 0:
            cap = quantize_money(Decimal(str(max_discount_amount)), decimal_places)
            cap_left = max(Decimal('0'), cap - used)
            disc = min(raw_disc, cap_left, gross)
        else:
            disc = min(raw_disc, gross)
    elif discount_type == 'fixed_amount' and discount_amount:
        cap = quantize_money(Decimal(str(discount_amount)), decimal_places)
        cap_left = max(Decimal('0'), cap - used)
        disc = min(cap_left, gross)
    disc = quantize_money(min(max(disc, Decimal('0')), gross), decimal_places)
    net = quantize_money(gross - disc, decimal_places)
    return {
        'gross_amount': float(gross),
        'discount_amount': float(disc),
        'net_amount': float(net),
    }
```

> **Quy tắc chống sai số làm tròn khi đẩy lên `account.move.line`:**
> Mỗi bản ghi `tbu.tuition.charge` được ghi thành đúng **1 dòng** `invoice_line_ids` với **`quantity = 1.0`** và **`price_unit = charge.net_amount`** (và `tax_ids = [Command.clear()]`), còn chi tiết số tín chỉ, đơn giá, hệ số, miễn giảm và `charge_key` được ghi rõ trong `name` của dòng (VD: `"[IT101 / IT101-01] Lập trình căn bản — 3.00 TC x 500,000 x 1.00 (Miễn giảm: 150,000) [TUIT-S1-ST1-E1-REG]"`). Nhờ vậy `account.move.line.price_subtotal` và `account.move.amount_total` khớp **chính xác 100% đến từng đồng/cent** với `Decimal` (tránh sai số `net_amount / 3 * 3` khi chia cho tín chỉ lẻ hoặc giảm số tiền cố định).

### 5.4. Giải quyết `account.journal`, `account.account` & Tài khoản Phải thu trên Odoo 20.0 Community

Xác minh từ `server/odoo/addons/account/models/account_move_line.py` (L741–778) và `account_account.py` (L121):
1. **Tài khoản Doanh thu (`income_account_id`)** cho từng dòng hóa đơn được lấy theo thứ tự ưu tiên:
   - `charge.fee_schedule_id.income_account_id` → `batch.income_account_id` → `journal.default_account_id`.
   - Nếu cả 3 đều rỗng → `raise ValidationError(_('Chưa cấu hình tài khoản doanh thu học phí trên Biểu giá, Đợt tính học phí hoặc Sổ nhật ký.'))`.
2. **Tài khoản Phải thu (`asset_receivable`)** cho dòng công nợ của hóa đơn:
   - Trước khi tạo `account.move`, `batch` kiểm tra xem `student.partner_id.property_account_receivable_id` hoặc `company.partner_id.property_account_receivable_id` hoặc ít nhất 1 `account.account` đang `active=True` có `account_type='asset_receivable'` gắn với `company_id` (`('company_ids', 'in', [company.id])`) có tồn tại hay không.
   - Nếu hoàn toàn chưa có (DB mới chưa cài `l10n_*` và chưa cấu hình tài khoản 131) → `raise ValidationError(_('Chưa cấu hình tài khoản Công nợ phải thu (asset_receivable) cho công ty %s.', company.name))` thay vì để Odoo báo lỗi kỹ thuật khó hiểu.
   - Kiểm tra `student.partner_id` tồn tại (mọi `tbu.student` tạo bởi `tbu_people` đều tự động có `partner_id`, nhưng vẫn kiểm tra tường minh và raise `ValidationError` nếu thiếu).
3. **Sổ nhật ký (`journal_id`)**: ưu tiên `charge.fee_schedule_id.journal_id or batch.journal_id` (bắt buộc `type == 'sale'`).

### 5.5. Luồng Chi tiết `action_generate_charges_and_invoices()` (Idempotent 100% & Xử lý Rút/Đổi lớp)

Quyền gọi: chỉ `tbu_base.group_tbu_accountant` (và `env.su` nội bộ). Không dùng `.sudo()` cho truy vấn `tbu.enrollment`, `tbu.student`, `tbu.tuition.*`, `account.move` — mọi truy vấn chạy hoàn toàn dưới ACL thật của `group_tbu_accountant`!

1. **Kiểm tra tiền điều kiện:**
   - `batch.ensure_one()`, `batch.state in ('draft', 'generated')` (nếu `'done'` → `raise UserError`).
   - `batch.semester_id.state in ('open', 'closed')`.
   - Kiểm tra tồn tại tài khoản phải thu `asset_receivable` cho `batch.company_id`.
2. **Đọc danh sách đăng ký nguồn:**
   - `enrollments = env['tbu.enrollment'].search([('semester_id', '=', batch.semester_id.id), ('state', 'in', ('enrolled', 'dropped'))], order='student_id asc, id asc')`.
   - Tách `enrolled_list` (`state == 'enrolled'`) và `dropped_list` (`state == 'dropped'`).
3. **Bước A — Sinh `tbu.tuition.charge` (`charge_type='tuition'`) cho `enrolled_list`:**
   - Với mỗi `enr` trong `enrolled_list`:
     - `reg_key = f'TUIT-S{semester.id}-ST{enr.student_id.id}-E{enr.id}-REG'`.
     - Tìm `existing = env['tbu.tuition.charge'].search([('charge_key', '=', reg_key)], limit=1)`.
     - Nếu `existing` đã tồn tại → **bỏ qua** (idempotent tuyệt đối, kể cả khi chạy trên batch thứ 2 cùng học kỳ!).
     - Nếu chưa tồn tại:
       - `schedule = env['tbu.tuition.fee.schedule'].resolve_fee_schedule(enr.student_id, semester, target_date=semester.start_date)`
       - `multiplier = schedule.get_multiplier_for_enrollment_type(enr.enrollment_type)`
       - Giải quyết miễn giảm `exemption` (`approved`) và tính `gross_amount`, `discount_amount`, `net_amount` bằng `compute_tuition_amounts(...)` (tính trừ dần `already_used_discount` trong kỳ nếu `fixed_amount` hoặc `max_discount_amount > 0`).
       - Tạo `tbu.tuition.charge` ở `state='draft'`, `charge_type='tuition'`, `charge_key=reg_key`, `billing_batch_id=batch.id`.
4. **Bước B — Gom & Sinh/Cập nhật Hóa đơn Nháp `account.move` (`move_type='out_invoice'`) cho các `tuition` charge đang `draft`:**
   - Tìm tất cả `tuition` charge của `semester_id` đang ở `state == 'draft'` và `invoice_id == False` (thuộc đợt này hoặc chưa lên hóa đơn), sắp xếp `student_id asc, id asc`.
   - Nhóm theo key `(student.id, semester.id, currency.id, journal.id)`.
   - Với từng nhóm:
     - Tìm hóa đơn **nháp** sẵn có: `account.move` có `move_type='out_invoice'`, `state='draft'`, `company_id=batch.company_id.id`, `partner_id=student.partner_id.id`, `tbu_student_id=student.id`, `tbu_semester_id=semester.id`, `journal_id=journal.id`, `currency_id=currency.id`.
     - Nếu chưa có hóa đơn nháp → tạo mới `account.move` với `move_type='out_invoice'`, `partner_id=student.partner_id.id`, `journal_id=journal.id`, `currency_id=currency.id`, `invoice_date=batch.invoice_date`, `invoice_date_due=batch.due_date`, `tbu_student_id=student.id`, `tbu_semester_id=semester.id`, `tbu_billing_batch_id=batch.id`, `invoice_origin=batch.code`.
     - Với từng `charge` trong nhóm (đều chưa có `invoice_line_id`): tạo 1 `account.move.line` trên hóa đơn (`quantity=1.0`, `price_unit=charge.net_amount`, `account_id=income_account.id`, `tax_ids=[Command.clear()]`, `name=...`) rồi cập nhật `charge.write({'invoice_id': move.id, 'invoice_line_id': new_line.id, 'state': 'invoiced'})`.
5. **Bước C — Xử lý Rút / Đổi lớp cho `dropped_list` (`enrollment.state == 'dropped'`):**
   - Với mỗi `enr` trong `dropped_list`:
     - Tìm `reg_charge = env['tbu.tuition.charge'].search([('charge_key', '=', f'TUIT-S{semester.id}-ST{enr.student_id.id}-E{enr.id}-REG')], limit=1)`.
     - Nếu không có `reg_charge`, hoặc `reg_charge.state in ('cancelled', 'adjusted')`: **bỏ qua** (idempotent!).
     - Nếu `reg_charge.state == 'draft'` (chưa gắn hóa đơn): `reg_charge.write({'state': 'cancelled'})`.
     - Nếu `reg_charge.state == 'invoiced'` và có `inv = reg_charge.invoice_id`:
       - **Nhánh C1 — Hóa đơn gốc đang `'draft'`:**
         - Lưu `line = reg_charge.invoice_line_id`.
         - Gỡ liên kết và hủy dòng trên hóa đơn nháp: `reg_charge.write({'invoice_line_id': False, 'invoice_id': False, 'state': 'cancelled'})`; nếu `line`: `inv.write({'invoice_line_ids': [Command.unlink(line.id)]})`.
         - Nếu sau khi gỡ dòng, `inv.invoice_line_ids` trống rỗng: gọi `inv.button_cancel()` để đóng sạch hóa đơn nháp rỗng (không để hóa đơn 0 dòng treo trong hệ thống).
       - **Nhánh C2 — Hóa đơn gốc đã `'posted'`:**
         - **TUYỆT ĐỐI KHÔNG** sửa, hủy hay reset draft hóa đơn `inv` đã vào sổ!
         - Sinh khóa điều chỉnh: `drop_key = f'TUIT-S{semester.id}-ST{enr.student_id.id}-E{enr.id}-DROP'`.
         - Tìm hoặc tạo `drop_charge` theo `drop_key` (`charge_type='drop_adjustment'`, `origin_charge_id=reg_charge.id`, sao chép chính xác `student_id`, `semester_id`, `enrollment_id`, `fee_schedule_id`, `exemption_id`, `enrollment_type_snapshot`, `credits_snapshot`, `unit_price`, `multiplier`, `gross_amount`, `discount_amount`, `net_amount`, `currency_id`, `billing_batch_id=batch.id`, `state='draft'`).
         - Nếu `drop_charge.invoice_id` chưa có:
           - Tìm phiếu ghi có **nháp** sẵn có (`move_type='out_refund'`, `state='draft'`, `partner_id=student.partner_id.id`, `tbu_student_id=student.id`, `tbu_semester_id=semester.id`, `journal_id=inv.journal_id.id`, `currency_id=inv.currency_id.id`, `reversed_entry_id=inv.id`), nếu chưa có thì tạo mới `account.move` (`move_type='out_refund'`, `reversed_entry_id=inv.id`, `invoice_date=batch.invoice_date`, `invoice_date_due=batch.due_date`, `tbu_student_id=student.id`, `tbu_semester_id=semester.id`, `tbu_billing_batch_id=batch.id`, `ref=f'Điều chỉnh rút học phần - {inv.name}'`, `invoice_origin=inv.name`).
           - Thêm đúng 1 dòng ghi có (`quantity=1.0`, `price_unit=drop_charge.net_amount` dương, `account_id=origin_income_account.id`, `tax_ids=[Command.clear()]`, `name=f'Hoàn/Điều chỉnh rút học phần [{drop_charge.course_code}] ... [{drop_key}]'`).
           - Cập nhật `drop_charge.write({'invoice_id': refund_move.id, 'invoice_line_id': refund_line.id, 'state': 'invoiced'})`.
         - Cập nhật `reg_charge.write({'state': 'adjusted'})`.
       - **Nhánh C3 — Hóa đơn gốc đã `'cancel'`:**
         - `reg_charge.write({'state': 'cancelled'})` (không tạo phiếu ghi có vì hóa đơn gốc đã bị hủy).
6. **Chốt trạng thái đợt:**
   - Cập nhật `batch.write({'state': 'generated', 'generated_at': fields.Datetime.now(), 'generated_by_id': self.env.user.id})`.
   - Lưu ý khi SV **đổi lớp (`swap_section`)**: `tbu_enrollment` chuyển lớp cũ sang `dropped` (`E_old`) và tạo lớp mới ở `enrolled` (`E_new`). Chạy lại `action_generate_charges_and_invoices()` sẽ tự động:
     - Bước A + B: tạo công nợ `...-E{new}-REG` và lên hóa đơn nháp cho lớp mới.
     - Bước C: gỡ dòng lớp cũ (nếu hóa đơn gốc `draft`) hoặc sinh phiếu ghi có `out_refund` bù trừ lớp cũ (nếu hóa đơn gốc `posted`)!

---

## 6. State Machines (Vòng đời Trạng thái)

### 6.1. Biểu giá tín chỉ (`tbu.tuition.fee.schedule`)

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> active : action_activate() [Kế toán]
    active --> archived : action_archive_schedule() [Kế toán]
    archived --> [*]
```

- `draft → active`: kiểm tra đầy đủ ràng buộc đơn giá/hệ số/ngày hiệu lực.
- `active → archived`: ngừng áp dụng cho các đợt tính mới; giữ nguyên dữ liệu cho các `charge` lịch sử. Không cho quay lại `draft`.

### 6.2. Miễn giảm học phí (`tbu.tuition.exemption`)

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> approved : action_approve() [Kế toán]
    draft --> cancelled : action_cancel() [Kế toán]
    approved --> cancelled : action_cancel() [Kế toán, chỉ khi chưa áp vào công nợ]
    cancelled --> [*]
```

- `draft → approved`: ghi `approved_by_id = env.user`, `approved_at = now`.
- `approved → cancelled`: bị chặn (`UserError`) nếu đã có `tbu.tuition.charge` tham chiếu `exemption_id` (đang `invoiced`/`adjusted` hoặc có hóa đơn `posted`).

### 6.3. Công nợ học phí (`tbu.tuition.charge`)

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> invoiced : Đợt tính học phí gắn account.move [Kế toán]
    draft --> cancelled : SV rút lớp trước khi lên hóa đơn [Kế toán]
    invoiced --> cancelled : SV rút lớp khi hóa đơn gốc đang draft hoặc cancel [Kế toán]
    invoiced --> adjusted : SV rút lớp khi hóa đơn gốc đã posted -> sinh drop_adjustment + out_refund [Kế toán]
    cancelled --> [*]
    adjusted --> [*]
```

### 6.4. Đợt tính học phí (`tbu.tuition.billing.batch`)

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> generated : action_generate_charges_and_invoices() [Kế toán]
    generated --> generated : action_generate_charges_and_invoices() [Idempotent đồng bộ thêm ĐK/rút lớp]
    generated --> done : action_done() [Kế toán]
    done --> [*]
```

---

## 7. Portal Công nợ & Hóa đơn Sinh viên (`TbuFinancePortalController`)

- **File controller:** `custom_addons/tbu_finance/controllers/portal.py`
- **Kế thừa:** `class TbuFinancePortalController(TbuPortalController)` (từ `odoo.addons.tbu_portal.controllers.portal`)
- **Nguyên tắc bất di bất dịch:** **0 `.sudo()`** trong toàn bộ controller; mọi truy vấn đi qua `request.env['account.move']` (ACL `base.group_portal` có sẵn của lõi `account`) và `request.env['tbu.tuition.charge']` (ACL `group_tbu_student` của `tbu_finance`).

### 7.1. Override `_prepare_tbu_student_portal_values()`
Bơm các chỉ số tổng quan cho thẻ tài chính trên Dashboard `/my/tbu/student`:
- Đọc `posted_moves = request.env['account.move'].search([('tbu_student_id', '=', student.id), ('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '=', 'posted')])`.
- Tính bằng `Decimal`:
  - `finance_invoice_count`: số chứng từ đã `posted`.
  - `finance_total_net`: tổng `amount_total` (`out_invoice`) trừ tổng `amount_total` (`out_refund`).
  - `finance_total_due`: tổng `amount_residual` (`out_invoice`) trừ tổng `amount_residual` (`out_refund`).
  - `finance_currency`: `posted_moves[:1].currency_id or request.env.company.currency_id`.

### 7.2. Danh sách Route HTTP

| Route | Method | `auth` / `readonly` | Quyền & Cơ chế Chống IDOR | Nội dung trả về |
|---|---|---|---|---|
| `/my/tbu/student/finance` | `GET` | `auth='user'`, `website=True`, `readonly=True` | `student = self._require_tbu_student()` (từ chối `403` cho GV, Internal user, Portal thường, SV chưa gắn hồ sơ). | Trang tổng hợp Công nợ & Hóa đơn đã `posted` của chính SV: thẻ tổng học phí, tổng ghi có điều chỉnh, đã thanh toán, còn nợ (`amount_residual`), bộ lọc `semester_code`, bảng danh sách hóa đơn/phiếu ghi có đã phát hành (có link sang chi tiết), bảng chi tiết công nợ học phần đã `posted`. **Tuyệt đối ẩn** hóa đơn `draft`/`cancel` và dữ liệu SV khác. |
| `/my/tbu/student/finance/invoice/<int:move_id>` | `GET` | `auth='user'`, `website=True`, `readonly=True` | `student = self._require_tbu_student()`. Truy vấn `request.env['account.move'].search([('id', '=', move_id), ('tbu_student_id', '=', student.id), ('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '=', 'posted')], limit=1)`. Nếu rỗng (không tồn tại, thuộc SV khác, hay đang `draft`/`cancel`) → **`raise Forbidden()` (`403`)**. | Trang chi tiết hóa đơn/phiếu ghi có: số chứng từ, loại (`Hóa đơn học phí` / `Phiếu ghi có điều chỉnh`), ngày lập, hạn thanh toán, học kỳ (`tbu_semester_code` / `tbu_semester_name`), trạng thái thanh toán, bảng dòng chi tiết `move.invoice_line_ids` và bảng `tbu.tuition.charge` tương ứng, tổng tiền, đã thanh toán, còn nợ. |

### 7.3. Tích hợp XPath Hooks vào `tbu_portal` (`views/tbu_finance_portal_templates.xml`)

1. **`portal.portal_breadcrumbs` (`inherit_id="portal.portal_breadcrumbs"`):**
   - `page_name == 'tbu_student_finance'`: `Cổng Sinh viên` → `Học phí & Công nợ`.
   - `page_name == 'tbu_student_finance_invoice'`: `Cổng Sinh viên` → `Học phí & Công nợ` (`/my/tbu/student/finance`) → `Chi tiết hóa đơn`.
2. **`tbu_portal.portal_tbu_shell` (`inherit_id="tbu_portal.portal_tbu_shell"`):**
   - XPath `//li[@id='tbu_portal_student_sidebar_links']` với `position="inside"`: chèn trực tiếp thẻ `<a t-attf-class="nav-link #{'active' if tbu_portal_active_nav == 'finance' else ''}" href="/my/tbu/student/finance">Học phí &amp; Công nợ</a>` (cùng cấu trúc với `tbu_enrollment` và `tbu_grading`, không lồng `<li>` trong `<li>`).
3. **`tbu_portal.portal_tbu_student_dashboard` (`inherit_id="tbu_portal.portal_tbu_student_dashboard"`):**
   - XPath `//div[@id='tbu_portal_student_cards']` với `position="inside"`: chèn thẻ `#tbu_portal_student_card_finance` hiển thị tổng còn nợ & số hóa đơn đã phát hành, trỏ về `/my/tbu/student/finance`.

---

## 8. Ma trận Phân quyền 6 Vai trò (`security/ir.access.csv` — Odoo 20.0)

### 8.1. Bảng Ma trận Phân quyền (Default-Deny)

| Model | Admin kỹ thuật (`sys_admin`) | Phòng Đào tạo (`academic_office`) | Lãnh đạo Khoa (`faculty_leader`) | Kế toán (`accountant`) | Giảng viên (`lecturer`) | Sinh viên (`student`) | `base.group_user` / `base.group_portal` thuần |
|---|---|---|---|---|---|---|---|
| `tbu.tuition.fee.schedule` | `r` | `0` | `0` | `crud` | `0` | `0` | `0` |
| `tbu.tuition.exemption` | `r` | `0` | `0` | `crud` | `0` | `0` | `0` |
| `tbu.tuition.charge` | `r` | `0` | `0` | `crud` | `0` | `r` (domain `self` & `invoice_state = 'posted'`) | `0` |
| `tbu.tuition.billing.batch` | `r` | `0` | `0` | `crud` | `0` | `0` | `0` |
| `account.move` *(kế thừa lõi `account`)* | `0` *(trừ `user_admin`/`user_root` có sẵn `group_account_manager`)* | `0` | `0` | `crud` *(qua `account.group_account_invoice`)* | `0` *(chỉ của chính mình nếu có)* | `r` *(chỉ `posted` của `commercial_partner_id` qua `base.group_portal`)* | `0` (Internal) / `r` self posted (Portal) |

### 8.2. Nội dung Chuẩn `security/ir.access.csv` (6 cột Odoo 20.0)

```csv
id,name,model_id,group_id/id,operation,domain
access_tbu_tuition_fee_schedule_accountant,tbu.tuition.fee.schedule accountant,tbu.tuition.fee.schedule,tbu_base.group_tbu_accountant,crud,
access_tbu_tuition_fee_schedule_sys_admin,tbu.tuition.fee.schedule sys_admin read,tbu.tuition.fee.schedule,tbu_base.group_tbu_sys_admin,r,
access_tbu_tuition_exemption_accountant,tbu.tuition.exemption accountant,tbu.tuition.exemption,tbu_base.group_tbu_accountant,crud,
access_tbu_tuition_exemption_sys_admin,tbu.tuition.exemption sys_admin read,tbu.tuition.exemption,tbu_base.group_tbu_sys_admin,r,
access_tbu_tuition_charge_accountant,tbu.tuition.charge accountant,tbu.tuition.charge,tbu_base.group_tbu_accountant,crud,
access_tbu_tuition_charge_sys_admin,tbu.tuition.charge sys_admin read,tbu.tuition.charge,tbu_base.group_tbu_sys_admin,r,
access_tbu_tuition_charge_student,tbu.tuition.charge student read posted self,tbu.tuition.charge,tbu_base.group_tbu_student,r,"[('student_id.user_id', '=', user.id), ('invoice_state', '=', 'posted')]"
access_tbu_tuition_billing_batch_accountant,tbu.tuition.billing.batch accountant,tbu.tuition.billing.batch,tbu_base.group_tbu_accountant,crud,
access_tbu_tuition_billing_batch_sys_admin,tbu.tuition.billing.batch sys_admin read,tbu.tuition.billing.batch,tbu_base.group_tbu_sys_admin,r,
```

> **Khẳng định bảo toàn ACL các module trước:** Không sửa đổi, không nới lỏng bất kỳ dòng nào trong `ir.access.csv` của `P01 (tbu_base)` đến `P08 (tbu_grading)`.

---

## 9. Danh sách Views, Actions & Menus Dự kiến (Chuẩn XML Odoo 20.0)

Tuân thủ tuyệt đối chuẩn Odoo 20.0: dùng `<list>` (cấm `<tree>`), dùng biểu thức Python trực tiếp cho `invisible`/`readonly`/`required` (cấm `attrs`/`states`).

| File XML (`views/`) | Nội dung chi tiết |
|---|---|
| `views/tbu_tuition_fee_schedule_views.xml` | `<list>`, `<form>` (nút header `action_activate` `invisible="state != 'draft'"`, `action_archive_schedule` `invisible="state != 'active'"`, statusbar `draft,active,archived`, các trường cốt lõi `readonly="state != 'draft'"`), `<search>` (lọc `state`, `training_type`, `degree_level`, `semester_id`), `action_tbu_tuition_fee_schedule`. |
| `views/tbu_tuition_exemption_views.xml` | `<list>`, `<form>` (nút header `action_approve` `invisible="state != 'draft'"`, `action_cancel` `invisible="state == 'cancelled'"`, `discount_percent` `invisible="discount_type != 'percent'"`, `max_discount_amount` `invisible="discount_type != 'percent'"`, `discount_amount` `invisible="discount_type != 'fixed_amount'"`), `<search>`, `action_tbu_tuition_exemption`. |
| `views/tbu_tuition_charge_views.xml` | `<list>` (decoration cho `draft`/`invoiced`/`adjusted`/`cancelled` và `charge_type='drop_adjustment'`, hiển thị `charge_key`, `student_code`, `student_name`, `semester_code`, `course_code`, `credits_snapshot`, `gross_amount`, `discount_amount`, `net_amount`, `signed_net_amount`, `invoice_number`, `invoice_state`, `payment_state`, `state`), `<form>` (chỉ đọc đối soát, nút mở hóa đơn liên kết `invoice_id`), `<search>` (lọc theo học kỳ, SV, `charge_type`, `state`, `invoice_state`, `payment_state`), `action_tbu_tuition_charge`. |
| `views/tbu_tuition_billing_batch_views.xml` | `<list>`, `<form>` (nút header `action_generate_charges_and_invoices` `invisible="state == 'done'"`, `action_done` `invisible="state != 'generated'"`, stat buttons xem `charge_ids`, hóa đơn `out_invoice`, phiếu ghi có `out_refund`, notebook gồm tab `Công nợ học phí` và `Hóa đơn & Phiếu ghi có`), `<search>`, `action_tbu_tuition_billing_batch`. |
| `views/account_move_views.xml` | Kế thừa `account.view_move_form` để hiển thị nhóm thông tin truy vết `TBU-UIS` (`tbu_student_id`, `tbu_semester_id`, `tbu_billing_batch_id`) khi `tbu_student_id` có giá trị (`invisible="not tbu_student_id"`), kèm 2 window action lọc riêng cho Kế toán TBU: `action_tbu_finance_invoices` (`move_type='out_invoice'`, `tbu_student_id != False`) và `action_tbu_finance_credit_notes` (`move_type='out_refund'`, `tbu_student_id != False`). |
| `views/tbu_finance_menus.xml` | Menu gốc `menu_tbu_finance_root` (`parent="tbu_base.menu_tbu_root"`, `sequence="85"`, `groups="tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_accountant"`) và 6 menu con: `Đợt tính học phí` (`10`), `Công nợ học phí` (`20`), `Hóa đơn học phí` (`30`, chỉ Kế toán), `Phiếu ghi có điều chỉnh` (`35`, chỉ Kế toán), `Miễn giảm học phí` (`40`), `Biểu giá tín chỉ` (`50`). |
| `views/tbu_finance_portal_templates.xml` | Kế thừa `portal.portal_breadcrumbs`, `tbu_portal.portal_tbu_shell`, `tbu_portal.portal_tbu_student_dashboard`; định nghĩa `portal_tbu_student_finance` và `portal_tbu_student_finance_invoice_detail`. |

---

## 10. Bộ Kiểm thử Bắt buộc & Test Oracle Gate R3 (`TC-FIN-01` .. `TC-FIN-12`)

### 10.1. Quy chuẩn Dựng Fixture Kế toán Sạch trên Odoo 20.0 Community (Không cần `l10n_*`)

Trong `tests/common.py` (dựng bằng `env.su` / `admin` vì tạo `account.account` và `account.journal` thuộc `account.group_account_manager`, sau đó mọi nghiệp vụ chạy qua `.with_user(cls.user_accountant)`):
1. Tạo 1 tài khoản doanh thu `account.account`: `{'name': 'Doanh thu học phí TBU', 'code': '511300', 'account_type': 'income', 'company_ids': [Command.set([company.id])]}`.
2. Tạo 1 tài khoản phải thu `account.account`: `{'name': 'Phải thu học phí SV TBU', 'code': '131100', 'account_type': 'asset_receivable', 'reconcile': True, 'company_ids': [Command.set([company.id])]}`.
3. Tạo 1 sổ nhật ký bán hàng `account.journal`: `{'name': 'Sổ học phí TBU', 'code': 'TUIT', 'type': 'sale', 'default_account_id': income_account.id, 'company_id': company.id}`.
4. *(Cho ca test thanh toán một phần/toàn phần trên Portal)* Tạo thêm 1 tài khoản tiền mặt/ngân hàng (`account_type='asset_cash'`, `code='111100'`) và 1 sổ nhật ký thanh toán (`type='cash'` hoặc `'bank'`, `default_account_id=cash_account.id`), thanh toán hóa đơn `posted` bằng `account.payment.register` với user `user_accountant`!

### 10.2. Bảng 12 Nhóm Ca Kiểm thử Bắt buộc (`TC-FIN-01` .. `TC-FIN-12`)

| Mã TC | Nhóm kiểm thử | Kịch bản & Test Oracle kỳ vọng |
|---|---|---|
| **`TC-FIN-01`** | **Biểu giá phiên bản hóa & Ưu tiên độ khớp (`resolve_fee_schedule`)** | Tạo 5 biểu giá `active` với cùng ngày hiệu lực: Mặc định (`400,000`), theo Hình thức/Trình độ (`420,000`), theo Khóa K20 (`450,000`), theo Ngành CNTT (`500,000`), theo Khóa K20 + Ngành CNTT (`550,000`). Kiểm chứng `resolve_fee_schedule`: SV K20-CNTT nhận `550,000` (`Khóa+Ngành`), SV K21-CNTT nhận `500,000` (`Ngành`), SV K20-KT nhận `450,000` (`Khóa`), SV K21-KT (Chính quy) nhận `420,000`, SV khác nhận `400,000` (`Mặc định`). Kiểm chứng biểu giá `draft`/`archived` hoặc hết hạn không được chọn; không có biểu giá khớp -> `ValidationError` (0 hard-code). |
| **`TC-FIN-02`** | **Ràng buộc DB & Bất biến Biểu giá / Miễn giảm** | Kiểm chứng `UniqueIndex` mã không phân biệt hoa/thường (`FEE-01` vs `fee-01`), chặn `unit_price <= 0`, `retake_multiplier <= 0`, `effective_to < effective_from`, `discount_percent <= 0` hoặc `> 100`, `fixed_amount <= 0`. Khi biểu giá đã `active` hoặc miễn giảm đã `approved`: cấm sửa đơn giá/tỷ lệ/số tiền cốt lõi; cấm hủy miễn giảm đã áp vào công nợ `invoiced`; cấm `unlink()` bản ghi đã kích hoạt/duyệt. |
| **`TC-FIN-03`** | **Đối chiếu Toán học `Decimal` (`ROUND_HALF_UP`) — Học lần đầu, Học lại, Cải thiện & Miễn giảm** | Kiểm chứng chính xác đến từng đơn vị tiền tệ (cả `VND` 0 chữ số thập phân lẫn `USD` 2 chữ số thập phân): (a) Đăng ký mới `3.0 TC * 500,000 * 1.0 = 1,500,000`; (b) Học lại `retake_multiplier=1.25`: `3.0 * 500,000 * 1.25 = 1,875,000`; (c) Học cải thiện `improvement_multiplier=1.15`, `2.5 TC * 333,333 * 1.15 = 958,332.375 -> 958,332` (`ROUND_HALF_UP`); (d) Miễn giảm `33.33%` với trần `max_discount_amount`; (e) Miễn giảm `fixed_amount = 500,000` trên SV học 2 môn (`300,000` và `1,000,000`) -> môn 1 giảm `300,000` (net `0`), môn 2 giảm `200,000` (net `800,000`), tổng giảm đúng `500,000`; (f) Kiểm chứng `account.move.amount_total == sum(charge.net_amount)` chính xác tuyệt đối 0 lệch làm tròn. |
| **`TC-FIN-04`** | **Sinh hóa đơn hàng loạt & Idempotency `charge_key` (Chống trùng tuyệt đối)** | SV đăng ký 2 học phần trong HK1. Kế toán chạy `batch.action_generate_charges_and_invoices()` lần 1 -> sinh đúng 2 `tbu.tuition.charge` (`...-REG`) và 1 hóa đơn nháp `account.move` (`out_invoice`, 2 dòng). Chạy lại lần 2 và lần 3 trên cùng batch **VÀ** tạo thêm `batch_2` cho cùng `semester_id` rồi chạy -> khẳng định **0 tạo thêm `charge`, 0 tạo thêm `account.move`, 0 tạo thêm `account.move.line`**, tổng tiền giữ nguyên 100%. Kiểm chứng DB `UniqueIndex` chặn tạo tay `charge_key` trùng (`IntegrityError`). |
| **`TC-FIN-05`** | **Điều chỉnh Rút học phần khi Hóa đơn đang `draft`** | Sau `TC-FIN-04` (hóa đơn đang `draft`, gồm M1 `1,500,000` và M2 `1,000,000`), SV rút M2 (`enrollment.drop_enrollment()`). Kế toán chạy lại `action_generate_charges_and_invoices()` -> `charge(M2)` chuyển `cancelled` (`invoice_id=False`), dòng M2 bị gỡ khỏi hóa đơn nháp, `invoice.amount_total` giảm còn đúng `1,500,000`, **0 sinh `out_refund`**. Khi SV rút tiếp M1 (môn cuối cùng) và chạy lại -> hóa đơn nháp rỗng được tự động chuyển `cancel`. Chạy lại lần nữa -> idempotent 100%. |
| **`TC-FIN-06`** | **Điều chỉnh Rút học phần khi Hóa đơn đã `posted` -> Phiếu ghi có `out_refund`** | Kế toán `action_post()` hóa đơn gốc (`out_invoice`, M1 `1,500,000` + M2 `1,000,000` = `2,500,000`). Sau đó SV rút M2. Kế toán chạy lại batch -> khẳng định: (1) Hóa đơn gốc giữ nguyên bất biến (`state='posted'`, `amount_total=2,500,000`); (2) `charge(M2-REG)` chuyển `state='adjusted'`; (3) Sinh đúng 1 `charge(M2-DROP)` (`charge_type='drop_adjustment'`, `origin_charge_id=M2-REG`, `net_amount=1,000,000`, `signed_net_amount=-1,000,000`); (4) Sinh đúng 1 phiếu ghi có nháp `account.move` (`move_type='out_refund'`, `state='draft'`, `reversed_entry_id=inv_goc`, `amount_total=1,000,000`). Chạy lại batch lần 2/3 -> **0 sinh trùng `M2-DROP`, 0 sinh trùng `out_refund`**. Kế toán `action_post()` phiếu ghi có -> `drop_charge.invoice_state == 'posted'`. |
| **`TC-FIN-07`** | **Điều chỉnh Đổi lớp (`swap_section`) ở cả `draft` lẫn `posted`** | Kịch bản SV đổi từ lớp M1 (`3 TC`) sang lớp M3 (`4 TC`) sau khi hóa đơn gốc đã `posted`: chạy lại batch phải sinh đồng thời 1 `drop_adjustment` + `out_refund` bù trừ đúng `3 TC` lớp cũ (`E_old`) VÀ 1 `tuition` charge (`E_new`) + hóa đơn nháp `out_invoice` mới cho `4 TC` lớp mới; tổng ròng `sum(signed_net_amount)` đúng bằng học phí của `4 TC`. |
| **`TC-FIN-08`** | **Ma trận Phân quyền 8 Profile (`tbu_finance` & `account.move`)** | Kiểm thử `.with_user()` cho đầy đủ 8 profile (`sys_admin`, `academic_office`, `faculty_leader`, `accountant`, `lecturer`, `student_a`, `base_internal`, `base_portal`): Kế toán `crud` toàn bộ `tbu_finance` & `account.move`; `sys_admin` chỉ `r` trên 4 model `tbu_finance` (bị `AccessError` khi C/U/D); `academic_office`, `faculty_leader`, `lecturer`, `base_internal`, `base_portal` bị `AccessError` toàn bộ 4 model `tbu_finance` **và** bị chặn tạo/sửa `account.move`; `student_a` chỉ đọc được `tbu.tuition.charge` của chính mình có `invoice_state='posted'` (bị chặn với `draft`, `cancel`, và charge của `student_b`). |
| **`TC-FIN-09`** | **Kiểm chứng Cô lập Chéo Gate R3 (Kế toán không sửa/đọc điểm, Đào tạo không sửa tài chính)** | Kiểm thử tường minh bằng `user_accountant`: bị `AccessError` khi đọc/ghi `tbu.academic.record`, `tbu.course`, `tbu.curriculum`, `tbu.class.section` (và nếu `tbu_grading` được cài trong regression: bị `AccessError` trên `tbu.grade.sheet`, `tbu.grade.line`, `tbu.student.term.summary`). Kiểm thử bằng `user_academic_office`: bị `AccessError` trên toàn bộ `tbu_finance` và `account.move`. Kiểm thử mở rộng `group_tbu_accountant` vẫn giữ `base.group_user` trong `implied_ids` và `share=False`. |
| **`TC-FIN-10`** | **Portal Công nợ Sinh viên (`HttpCase` — Hiển thị chính xác & Ẩn hóa đơn `draft`/`cancel`)** | SV A có 1 hóa đơn `posted` (`1,500,000`, đã thanh toán 1 phần `500,000` -> `amount_residual=1,000,000`), 1 phiếu ghi có `posted` (`300,000`), 1 hóa đơn `draft` (`999,000`) và 1 hóa đơn `cancel` (`888,000`). Đăng nhập SV A truy cập `GET /my/tbu/student`, `GET /my/tbu/student/finance`, và `GET /my/tbu/student/finance/invoice/<posted_id>` -> HTTP `200`, hiển thị đúng số liệu hóa đơn `posted` & thanh toán, **tuyệt đối không xuất hiện** mã hay số tiền của hóa đơn `draft`/`cancel`. |
| **`TC-FIN-11`** | **Portal Chống IDOR & Sai Vai trò (`HttpCase`)** | (a) SV A truy cập `GET /my/tbu/student/finance/invoice/<move_of_student_B>` -> HTTP **`403`**; (b) SV A truy cập `GET /my/tbu/student/finance/invoice/<draft_move_of_student_A>` -> HTTP **`403`**; (c) SV A truy cập `GET /my/tbu/student/finance/invoice/<cancel_move_of_student_A>` hoặc `<999999>` -> HTTP **`403`**; (d) Giảng viên, Phòng Đào tạo, Kế toán, Portal thường truy cập `GET /my/tbu/student/finance` -> HTTP **`403`**; (e) Chưa đăng nhập -> redirect login (`302`/`303`). |
| **`TC-FIN-12`** | **Cài đặt sạch, Nâng cấp & Tích hợp Đa Module (`install` + `upgrade`)** | Chạy `scripts/run_test.ps1 -Module tbu_finance -Mode install -DbName tbu_test_db` và `-Mode upgrade` (0 failed, 0 error, `test count > 0`), xác minh cài đồng thời cả 10 module (`tbu_base`..`tbu_finance`, bao gồm `tbu_grading` + `tbu_finance` cùng tồn tại trên cùng DB mà không xung đột menu, XPath Portal hooks, hay ACL). |

---

## 11. Cấu trúc Thư mục Dự kiến cho Nhịp 2 & 3 (Codex)

```text
custom_addons/tbu_finance/
├── __init__.py
├── __manifest__.py
├── security/
│   ├── tbu_finance_security.xml
│   └── ir.access.csv
├── models/
│   ├── __init__.py
│   ├── finance_math.py
│   ├── tbu_tuition_fee_schedule.py
│   ├── tbu_tuition_exemption.py
│   ├── tbu_tuition_charge.py
│   ├── tbu_tuition_billing_batch.py
│   └── account_move.py
├── controllers/
│   ├── __init__.py
│   └── portal.py
├── views/
│   ├── tbu_tuition_fee_schedule_views.xml
│   ├── tbu_tuition_exemption_views.xml
│   ├── tbu_tuition_charge_views.xml
│   ├── tbu_tuition_billing_batch_views.xml
│   ├── account_move_views.xml
│   ├── tbu_finance_menus.xml
│   └── tbu_finance_portal_templates.xml
└── tests/
    ├── __init__.py
    ├── common.py
    ├── test_tbu_finance_schedule_exemption.py
    ├── test_tbu_finance_billing_idempotency.py
    ├── test_tbu_finance_drop_swap_adjustment.py
    ├── test_tbu_finance_security.py
    └── test_tbu_finance_portal.py
```

### Thứ tự nạp `data` trong `__manifest__.py`
```python
'data': [
    'security/tbu_finance_security.xml',
    'security/ir.access.csv',
    'views/tbu_tuition_fee_schedule_views.xml',
    'views/tbu_tuition_exemption_views.xml',
    'views/tbu_tuition_charge_views.xml',
    'views/tbu_tuition_billing_batch_views.xml',
    'views/account_move_views.xml',
    'views/tbu_finance_menus.xml',
    'views/tbu_finance_portal_templates.xml',
],
```
