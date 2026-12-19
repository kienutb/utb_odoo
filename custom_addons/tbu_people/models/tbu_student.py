import re
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


CODE_PATTERN = re.compile(r'^[A-Za-z0-9_.-]+$')
NATIONAL_ID_PATTERN = re.compile(r'^\d{9}(\d{3})?$')
MIN_BIRTH_DATE = date(1900, 1, 1)

ACADEMIC_OFFICE = 'tbu_base.group_tbu_academic_office'
ORG_READ_GROUPS = (
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office,'
    'tbu_base.group_tbu_faculty_leader,'
    'tbu_base.group_tbu_accountant'
)
CLASS_READ_GROUPS = (
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office,'
    'tbu_base.group_tbu_faculty_leader'
)
PARTNER_USER_GROUPS = (
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office,'
    'tbu_base.group_tbu_faculty_leader,'
    'tbu_base.group_tbu_accountant,'
    'tbu_base.group_tbu_student'
)
CLASS_NAME_GROUPS = (
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office,'
    'tbu_base.group_tbu_faculty_leader,'
    'tbu_base.group_tbu_student'
)
SCHOOL_PROFILE_GROUPS = (
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office,'
    'tbu_base.group_tbu_faculty_leader,'
    'tbu_base.group_tbu_student'
)
PII_GROUPS = 'tbu_base.group_tbu_academic_office,tbu_base.group_tbu_student'

VALID_STUDENT_TRANSITIONS = {
    'studying': {'reserved', 'suspended', 'graduated', 'dropped'},
    'reserved': {'studying', 'dropped'},
    'suspended': {'studying', 'dropped'},
    'graduated': set(),
    'dropped': set(),
}


class TbuStudent(models.Model):
    _name = 'tbu.student'
    _description = 'Hồ sơ Sinh viên'
    _rec_name = 'name'
    _rec_names_search = ['student_code', 'name']
    _order = 'student_code asc, id asc'

    student_code = fields.Char('Mã sinh viên', required=True, index=True, trim=True)
    name = fields.Char('Họ và tên', required=True, index=True, trim=True)

    cohort_id = fields.Many2one(
        'tbu.cohort', string='Khóa tuyển sinh', required=True, index=True, ondelete='restrict',
        groups=ORG_READ_GROUPS,
    )
    major_id = fields.Many2one(
        'tbu.major', string='Ngành đào tạo', required=True, index=True, ondelete='restrict',
        groups=ORG_READ_GROUPS,
    )
    faculty_id = fields.Many2one(
        'tbu.faculty', string='Khoa', related='major_id.faculty_id',
        store=True, readonly=True, index=True, ondelete='restrict',
        groups=ORG_READ_GROUPS,
    )
    admin_class_id = fields.Many2one(
        'tbu.admin.class', string='Lớp hành chính', index=True, ondelete='restrict', default=False,
        domain="[('cohort_id', '=', cohort_id), ('major_id', '=', major_id)]",
        groups=CLASS_READ_GROUPS,
    )

    cohort_name = fields.Char('Khóa tuyển sinh', compute='_compute_academic_labels', compute_sudo=True)
    major_name = fields.Char('Ngành đào tạo', compute='_compute_academic_labels', compute_sudo=True)
    faculty_name = fields.Char('Khoa', compute='_compute_academic_labels', compute_sudo=True)
    admin_class_name = fields.Char(
        'Lớp hành chính', compute='_compute_academic_labels', compute_sudo=True,
        groups=CLASS_NAME_GROUPS,
    )

    partner_id = fields.Many2one(
        'res.partner', string='Đối tác liên kết', index=True, ondelete='restrict',
        default=False, copy=False, groups=PARTNER_USER_GROUPS,
    )
    user_id = fields.Many2one(
        'res.users', string='Tài khoản Portal', index=True, ondelete='restrict',
        default=False, copy=False, groups=PARTNER_USER_GROUPS,
    )

    admission_date = fields.Date('Ngày nhập học', default=False, groups=SCHOOL_PROFILE_GROUPS)
    academic_status = fields.Selection([
        ('studying', 'Đang học'),
        ('reserved', 'Bảo lưu'),
        ('suspended', 'Đình chỉ'),
        ('graduated', 'Đã tốt nghiệp'),
        ('dropped', 'Thôi học'),
    ], string='Trạng thái học vụ', required=True, index=True, default='studying', copy=False)
    school_email = fields.Char('Email trường cấp', index=True, trim=True, groups=SCHOOL_PROFILE_GROUPS)
    active = fields.Boolean('Đang sử dụng', default=True, index=True)

    # PII fields protected at ORM field-access level.
    national_id = fields.Char('Số CCCD/CMND', trim=True, groups=PII_GROUPS)
    national_id_issue_date = fields.Date('Ngày cấp CCCD/CMND', default=False, groups=PII_GROUPS)
    national_id_issue_place = fields.Char('Nơi cấp CCCD/CMND', trim=True, groups=PII_GROUPS)
    date_of_birth = fields.Date('Ngày sinh', default=False, groups=PII_GROUPS)
    gender = fields.Selection([
        ('male', 'Nam'),
        ('female', 'Nữ'),
        ('other', 'Khác'),
    ], string='Giới tính', default=False, groups=PII_GROUPS)
    place_of_birth = fields.Char('Nơi sinh', trim=True, groups=PII_GROUPS)
    ethnicity = fields.Char('Dân tộc', trim=True, groups=PII_GROUPS)
    personal_phone = fields.Char('Số điện thoại cá nhân', trim=True, groups=PII_GROUPS)
    personal_email = fields.Char('Email cá nhân', trim=True, groups=PII_GROUPS)
    permanent_address = fields.Char('Địa chỉ thường trú', trim=True, groups=PII_GROUPS)
    current_address = fields.Char('Địa chỉ tạm trú / liên hệ', trim=True, groups=PII_GROUPS)
    guardian_name = fields.Char('Họ tên người giám hộ', trim=True, groups=PII_GROUPS)
    guardian_phone = fields.Char('Số điện thoại người giám hộ', trim=True, groups=PII_GROUPS)
    note = fields.Text('Ghi chú nội bộ', groups=ACADEMIC_OFFICE)

    _student_code_lower_uniq = models.UniqueIndex(
        '(LOWER(student_code))',
        'Mã sinh viên đã tồn tại (không phân biệt chữ hoa/thường).',
    )
    _partner_uniq = models.UniqueIndex(
        '(partner_id) WHERE partner_id IS NOT NULL',
        'Mỗi đối tác (res.partner) chỉ được liên kết tối đa một hồ sơ sinh viên.',
    )
    _user_uniq = models.UniqueIndex(
        '(user_id) WHERE user_id IS NOT NULL',
        'Mỗi tài khoản người dùng chỉ được gắn tối đa một hồ sơ sinh viên.',
    )
    _national_id_uniq = models.UniqueIndex(
        "(LOWER(TRIM(national_id))) WHERE national_id IS NOT NULL AND TRIM(national_id) <> ''",
        'Số CCCD/CMND đã tồn tại trên một hồ sơ sinh viên khác.',
    )
    _faculty_major_lookup_idx = models.Index(
        '(faculty_id, major_id, cohort_id, academic_status)',
    )

    @api.depends('student_code', 'name')
    def _compute_display_name(self):
        for student in self:
            student.display_name = f'[{student.student_code}] {student.name}'

    @api.depends('cohort_id.name', 'major_id.name', 'faculty_id.name', 'admin_class_id.name')
    def _compute_academic_labels(self):
        for student in self:
            student.cohort_name = student.cohort_id.name or False
            student.major_name = student.major_id.name or False
            student.faculty_name = student.faculty_id.name or False
            student.admin_class_name = student.admin_class_id.name or False

    def _has_field_access(self, field, operation):
        if field.name == 'faculty_id' and operation == 'write':
            return False
        return super()._has_field_access(field, operation)

    @api.constrains('student_code')
    def _check_student_code(self):
        for student in self:
            code = (student.student_code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_('Mã sinh viên chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'))

    @api.constrains('national_id')
    def _check_national_id(self):
        for student in self:
            nid = (student.national_id or '').strip()
            if nid and not NATIONAL_ID_PATTERN.fullmatch(nid):
                raise ValidationError(_('Số CCCD/CMND phải gồm đúng 9 hoặc 12 chữ số.'))

    @api.constrains('date_of_birth', 'admission_date')
    def _check_dates(self):
        today = fields.Date.context_today(self)
        for student in self:
            if student.date_of_birth:
                if student.date_of_birth < MIN_BIRTH_DATE or student.date_of_birth >= today:
                    raise ValidationError(_('Ngày sinh phải từ 01/01/1900 đến trước ngày hiện tại.'))
                if student.admission_date and student.admission_date <= student.date_of_birth:
                    raise ValidationError(_('Ngày nhập học phải lớn hơn ngày sinh.'))

    @api.constrains('admin_class_id', 'major_id', 'cohort_id')
    def _check_admin_class_consistency(self):
        for student in self:
            if student.admin_class_id:
                if (
                    student.admin_class_id.major_id != student.major_id
                    or student.admin_class_id.cohort_id != student.cohort_id
                ):
                    raise ValidationError(_(
                        'Lớp hành chính của sinh viên phải khớp Khóa tuyển sinh và Ngành đào tạo.'
                    ))

    @api.constrains('user_id', 'partner_id')
    def _check_user_and_partner(self):
        student_group = self.env.ref('tbu_base.group_tbu_student', raise_if_not_found=False)
        lecturer_group = self.env.ref('tbu_base.group_tbu_lecturer', raise_if_not_found=False)
        Lecturer = self.env['tbu.lecturer'].with_context(active_test=False).sudo()
        for student in self:
            if student.partner_id:
                partner_sudo = student.partner_id.sudo()
                if partner_sudo.is_company:
                    raise ValidationError(_('Đối tác liên kết của sinh viên không được là công ty.'))
                if any(not u.share for u in partner_sudo.with_context(active_test=False).user_ids):
                    raise ValidationError(_('Đối tác của sinh viên không được gắn tài khoản nội bộ (Internal).'))
                if Lecturer.search_count([('user_id.partner_id', '=', partner_sudo.id)], limit=1):
                    raise ValidationError(_('Đối tác này đã được liên kết với hồ sơ Giảng viên.'))

            if student.user_id:
                user_sudo = student.user_id.sudo()
                if not user_sudo.share or not user_sudo._is_portal():
                    raise ValidationError(_('Tài khoản gắn cho sinh viên bắt buộc phải là tài khoản Portal.'))
                if student_group and not user_sudo.has_group('tbu_base.group_tbu_student'):
                    raise ValidationError(_('Tài khoản Portal của sinh viên phải thuộc nhóm Sinh viên.'))
                if lecturer_group and user_sudo.has_group('tbu_base.group_tbu_lecturer'):
                    raise ValidationError(_('Không thể gắn tài khoản thuộc nhóm Giảng viên cho Sinh viên.'))
                if not student.partner_id or user_sudo.partner_id != student.partner_id:
                    raise ValidationError(_('Đối tác của tài khoản Portal phải trùng với đối tác của hồ sơ sinh viên.'))
                if Lecturer.search_count([('user_id', '=', user_sudo.id)], limit=1):
                    raise ValidationError(_('Tài khoản này đã được gắn với một hồ sơ Giảng viên.'))

    def _check_lifecycle_access(self):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(ACADEMIC_OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được phép thay đổi trạng thái học vụ sinh viên.'))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        Partner = self.env['res.partner'].sudo()
        prepared_vals = []
        for vals in vals_list:
            item = dict(vals)
            if not item.get('partner_id') and item.get('name') and item.get('student_code'):
                # Create minimal administrative partner without any PII fields.
                partner = Partner.create({
                    'name': item['name'].strip(),
                    'ref': item['student_code'].strip(),
                    'is_company': False,
                    'active': item.get('active', True),
                })
                item['partner_id'] = partner.id
            prepared_vals.append(item)
        return super().create(prepared_vals)

    def write(self, vals):
        self.check_access('write')
        if 'partner_id' in vals and not vals['partner_id']:
            raise ValidationError(_('Không thể xóa trắng đối tác liên kết của sinh viên.'))
        if 'academic_status' in vals:
            self._check_lifecycle_access()
            new_state = vals['academic_status']
            for student in self:
                if (
                    new_state != student.academic_status
                    and new_state not in VALID_STUDENT_TRANSITIONS.get(student.academic_status, set())
                ):
                    raise UserError(_(
                        'Không thể chuyển trạng thái học vụ từ %(old)s sang %(new)s.',
                        old=student.academic_status,
                        new=new_state,
                    ))

        result = super().write(vals)

        if {'name', 'student_code', 'active'} & vals.keys():
            for student in self:
                if student.partner_id:
                    partner = student.partner_id.sudo()
                    partner_vals = {}
                    if 'name' in vals:
                        partner_vals['name'] = student.name
                    if 'student_code' in vals:
                        partner_vals['ref'] = student.student_code
                    if 'active' in vals:
                        # Odoo requires the contact of an active account to remain active.
                        if student.active or not partner.user_ids.filtered('active'):
                            partner_vals['active'] = student.active
                    if partner_vals:
                        partner.write(partner_vals)
        return result

    def _transition_academic_status(self, allowed_sources, target_status, error_message):
        self._check_lifecycle_access()
        if any(student.academic_status not in allowed_sources for student in self):
            raise UserError(error_message)
        return self.write({'academic_status': target_status})

    def action_reserve(self):
        return self._transition_academic_status(
            {'studying'}, 'reserved', _('Chỉ sinh viên đang học mới có thể chuyển sang Bảo lưu.'),
        )

    def action_suspend(self):
        return self._transition_academic_status(
            {'studying'}, 'suspended', _('Chỉ sinh viên đang học mới có thể chuyển sang Đình chỉ.'),
        )

    def action_resume(self):
        return self._transition_academic_status(
            {'reserved', 'suspended'}, 'studying',
            _('Chỉ sinh viên đang Bảo lưu hoặc Đình chỉ mới có thể quay lại Đang học.'),
        )

    def action_graduate(self):
        return self._transition_academic_status(
            {'studying'}, 'graduated', _('Chỉ sinh viên đang học mới có thể xét Tốt nghiệp.'),
        )

    def action_drop_out(self):
        return self._transition_academic_status(
            {'studying', 'reserved', 'suspended'}, 'dropped',
            _('Không thể chuyển sang Thôi học từ trạng thái kết thúc.'),
        )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_linked_or_non_studying(self):
        for student in self.with_context(active_test=False):
            if student.user_id or student.academic_status != 'studying':
                raise UserError(_(
                    'Không thể xóa hồ sơ sinh viên đã gắn tài khoản Portal hoặc không ở trạng thái Đang học. '
                    'Hãy sử dụng chức năng Lưu trữ.'
                ))
