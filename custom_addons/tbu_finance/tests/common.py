from datetime import timedelta
from types import SimpleNamespace

from odoo import Command, fields
from odoo.tests import TransactionCase, new_test_user

from odoo.addons.tbu_enrollment.tests.common import create_enrollment_fixtures


DEFAULT_PASSWORD = 'tbu-finance-test'


def setup_accounting_fixtures(env):
    """Dựng fixture kế toán sạch trên Odoo 20.0 Community (không phụ thuộc l10n_*)."""
    su_env = env(su=True)
    company = su_env.company

    vnd = su_env.ref('base.VND')
    usd = su_env.ref('base.USD')
    if not vnd.active:
        vnd.active = True
    if not usd.active:
        usd.active = True

    Account = su_env['account.account']
    Journal = su_env['account.journal']

    def _get_or_create_account(code, name, account_type, reconcile=False):
        acc = Account.with_context(active_test=False).search([
            ('code', '=', code),
            ('company_ids', 'in', [company.id]),
        ], limit=1)
        if not acc:
            acc = Account.create({
                'name': name,
                'code': code,
                'account_type': account_type,
                'reconcile': reconcile,
                'company_ids': [Command.set([company.id])],
            })
        elif not acc.active:
            acc.active = True
        return acc

    income_account = _get_or_create_account(
        '511300', 'Doanh thu học phí TBU', 'income', reconcile=False,
    )
    receivable_account = _get_or_create_account(
        '131100', 'Phải thu học phí SV TBU', 'asset_receivable', reconcile=True,
    )
    cash_account = _get_or_create_account(
        '111100', 'Tiền mặt học phí TBU', 'asset_cash', reconcile=False,
    )

    company.partner_id.with_company(company).property_account_receivable_id = receivable_account

    sale_journal = Journal.with_context(active_test=False).search([
        ('code', '=', 'TUIT'),
        ('company_id', '=', company.id),
    ], limit=1)
    if not sale_journal:
        sale_journal = Journal.create({
            'name': 'Sổ học phí TBU',
            'code': 'TUIT',
            'type': 'sale',
            'default_account_id': income_account.id,
            'company_id': company.id,
        })
    else:
        sale_journal.write({
            'active': True,
            'default_account_id': income_account.id,
        })

    cash_journal = Journal.with_context(active_test=False).search([
        ('code', '=', 'TCASH'),
        ('company_id', '=', company.id),
    ], limit=1)
    if not cash_journal:
        cash_journal = Journal.create({
            'name': 'Sổ thu tiền mặt TBU',
            'code': 'TCASH',
            'type': 'cash',
            'default_account_id': cash_account.id,
            'company_id': company.id,
        })
    else:
        cash_journal.write({
            'active': True,
            'default_account_id': cash_account.id,
        })

    for line in cash_journal.inbound_payment_method_line_ids | cash_journal.outbound_payment_method_line_ids:
        if not line.payment_account_id:
            line.payment_account_id = cash_account.id

    return SimpleNamespace(
        company=company,
        vnd=vnd,
        usd=usd,
        income_account=income_account,
        receivable_account=receivable_account,
        cash_account=cash_account,
        sale_journal=sale_journal,
        cash_journal=cash_journal,
    )


def create_finance_fixtures(
    env,
    prefix='FIN',
    year=2055,
    password=DEFAULT_PASSWORD,
):
    """Dựng đầy đủ fixture học vụ + kế toán sạch cho bộ test tbu_finance."""
    fx = create_enrollment_fixtures(
        env,
        prefix=prefix,
        year=year,
        with_curriculum=True,
        with_portal_users=True,
        password=password,
    )
    acc_fx = setup_accounting_fixtures(env)
    for key, value in vars(acc_fx).items():
        setattr(fx, key, value)

    now = fields.Datetime.now()
    school = env(user=fx.office)
    fx.period = school['tbu.enrollment.period'].create({
        'code': f'{prefix}-PER-1',
        'name': f'Đợt ĐKTC ({prefix})',
        'semester_id': fx.semester.id,
        'start_datetime': now - timedelta(days=2),
        'end_datetime': now + timedelta(days=14),
        'min_credits': 0.0,
        'max_credits': 100.0,
        'enforce_prerequisites': False,
        'allow_retake': True,
        'allow_cross_curriculum': True,
    })
    fx.period.action_open()
    return fx


class FinanceCase(TransactionCase):
    """Lớp nền cung cấp fixture chuẩn cho toàn bộ TransactionCase của tbu_finance."""

    prefix = 'FIN-QA'
    year = 2055

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        fx = create_finance_fixtures(cls.env, prefix=cls.prefix, year=cls.year)
        for key, value in vars(fx).items():
            setattr(cls, key, value)
        cls.school = cls.env(user=cls.office)
        cls.fin = cls.env(user=cls.accountant)
        cls.schedules_model = cls.fin['tbu.tuition.fee.schedule']
        cls.exemptions_model = cls.fin['tbu.tuition.exemption']
        cls.charges_model = cls.fin['tbu.tuition.charge']
        cls.batches_model = cls.fin['tbu.tuition.billing.batch']
        cls._section_seq = 0
        cls._schedule_seq = 0
        cls._exemption_seq = 0
        cls._batch_seq = 0

    def make_course(self, code, credits=3.0, faculty=None, is_shared=False):
        return self.school['tbu.course'].create({
            'code': code,
            'name': f'Học phần {code}',
            'credits': credits,
            'faculty_id': (faculty or self.faculty_a).id,
            'is_shared': is_shared,
        })

    def make_section(self, code, course=None, semester=None, lecturer=None, open_section=True):
        self.__class__._section_seq += 1
        seq = self.__class__._section_seq
        sem = semester or self.semester
        days = ('1', '2', '3', '4', '5', '6', '7')
        slots = (self.slot_1, self.slot_2, self.slot_3)
        rooms = (self.room_1, self.room_2)
        span_days = max(1, (sem.end_date - sem.start_date).days + 1)
        sched_date = sem.start_date + timedelta(days=(seq - 1) % span_days)
        chosen_slot = slots[((seq - 1) // len(days)) % len(slots)]
        sec = self.school['tbu.class.section'].create({
            'code': code,
            'name': f'Lớp {code}',
            'semester_id': sem.id,
            'course_id': (course or self.course_normal).id,
            'max_capacity': 60,
            'lecturer_id': (lecturer or self.lecturer_a).id,
        })
        self.school['tbu.class.schedule'].create({
            'section_id': sec.id,
            'room_id': rooms[seq % len(rooms)].id,
            'day_of_week': days[(seq - 1) % len(days)],
            'start_slot_id': chosen_slot.id,
            'end_slot_id': chosen_slot.id,
            'start_date': sched_date,
            'end_date': sched_date,
        })
        if open_section:
            sec.action_open()
        return sec

    def get_period_for_semester(self, semester):
        if semester == self.semester:
            return self.period
        existing = self.school['tbu.enrollment.period'].search([('semester_id', '=', semester.id)], limit=1)
        if existing:
            return existing
        now = fields.Datetime.now()
        p = self.school['tbu.enrollment.period'].create({
            'code': f'{self.prefix}-P-{semester.code}',
            'name': f'Đợt ĐKTC {semester.code}',
            'semester_id': semester.id,
            'start_datetime': now - timedelta(days=2),
            'end_datetime': now + timedelta(days=14),
            'min_credits': 0.0,
            'max_credits': 100.0,
            'enforce_prerequisites': False,
            'allow_retake': True,
            'allow_cross_curriculum': True,
        })
        p.action_open()
        return p

    def enroll_student(self, student, section, allow_override=False):
        period = self.get_period_for_semester(section.semester_id)
        return self.school['tbu.enrollment'].register_enrollment(
            student,
            section,
            period=period,
            allow_override=allow_override,
        )

    def publish_record(self, student, course, is_passed=True, semester=None):
        sem = semester or self.past_semester
        record = self.school['tbu.academic.record'].create({
            'student_id': student.id,
            'course_id': course.id,
            'semester_id': sem.id,
            'credits_snapshot': course.credits,
            'is_passed': is_passed,
            'score_10': 8.0 if is_passed else 3.0,
            'score_4': 3.5 if is_passed else 0.0,
            'letter_grade': 'A' if is_passed else 'F',
        })
        record.action_publish()
        return record

    def make_extra_student(self, code, major=None, cohort=None, admin_class=None, with_user=False):
        target_major = major or self.major_a
        target_cohort = cohort or self.cohort_k20
        if admin_class is not None:
            target_class = admin_class
        elif target_major == self.major_a and target_cohort == self.cohort_k20:
            target_class = self.admin_class_a
        elif target_major == self.major_b and target_cohort == self.cohort_k21:
            target_class = self.admin_class_b
        else:
            target_class = False
        vals = {
            'student_code': code,
            'name': f'Sinh viên {code}',
            'major_id': target_major.id,
            'cohort_id': target_cohort.id,
            'admin_class_id': target_class.id if target_class else False,
            'school_email': f'{code.lower()}@sv.tbu.edu.vn',
        }
        if with_user:
            user = new_test_user(
                self.env,
                login=f'usr_{code.lower()}',
                password=self.password,
                groups='tbu_base.group_tbu_student',
                context={'no_reset_password': True, 'mail_create_nosubscribe': True, 'mail_notrack': True},
            )
            vals.update({'user_id': user.id, 'partner_id': user.partner_id.id})
        return self.school['tbu.student'].create(vals)

    def make_fee_schedule(self, code=None, activate=True, **vals):
        self.__class__._schedule_seq += 1
        seq = self.__class__._schedule_seq
        defaults = {
            'code': code or f'{self.prefix}-FEE-{seq:03d}',
            'name': f'Biểu giá {code or seq}',
            'company_id': self.company.id,
            'currency_id': self.vnd.id,
            'effective_from_date': self.semester.start_date,
            'unit_price_per_credit': 500000.0,
            'retake_multiplier': 1.25,
            'improvement_multiplier': 1.15,
            'journal_id': self.sale_journal.id,
            'income_account_id': self.income_account.id,
        }
        defaults.update(vals)
        schedule = self.schedules_model.create(defaults)
        if activate:
            schedule.action_activate()
        return schedule

    def make_exemption(self, student, code=None, approve=True, **vals):
        self.__class__._exemption_seq += 1
        seq = self.__class__._exemption_seq
        defaults = {
            'code': code or f'{self.prefix}-EX-{seq:03d}',
            'name': f'Miễn giảm {code or seq}',
            'company_id': self.company.id,
            'currency_id': self.vnd.id,
            'student_id': student.id,
            'semester_id': self.semester.id,
            'effective_from_date': self.semester.start_date,
            'discount_type': 'percent',
            'discount_percent': 50.0,
            'reason': 'Quyết định miễn giảm kiểm thử',
        }
        defaults.update(vals)
        exemption = self.exemptions_model.create(defaults)
        if approve:
            exemption.action_approve()
        return exemption

    def make_billing_batch(self, code=None, semester=None, **vals):
        self.__class__._batch_seq += 1
        seq = self.__class__._batch_seq
        sem = semester or self.semester
        defaults = {
            'code': code or f'{self.prefix}-BILL-{seq:03d}',
            'name': f'Đợt tính học phí {code or seq}',
            'company_id': self.company.id,
            'semester_id': sem.id,
            'journal_id': self.sale_journal.id,
            'income_account_id': self.income_account.id,
            'invoice_date': sem.start_date,
            'due_date': sem.start_date + timedelta(days=30),
        }
        defaults.update(vals)
        return self.batches_model.create(defaults)
