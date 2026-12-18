import re
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


CODE_PATTERN = re.compile(r'^[A-Za-z0-9_.-]+$')
NATIONAL_ID_PATTERN = re.compile(r'^\d{9}(\d{3})?$')
MIN_BIRTH_DATE = date(1900, 1, 1)

ACADEMIC_OFFICE = 'tbu_base.group_tbu_academic_office'
EMPLOYEE_GROUPS = (
    'hr.group_hr_user,'
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office'
)
USER_GROUPS = (
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office,'
    'tbu_base.group_tbu_faculty_leader,'
    'tbu_base.group_tbu_lecturer'
)
ORG_GROUPS = (
    'tbu_base.group_tbu_sys_admin,'
    'tbu_base.group_tbu_academic_office,'
    'tbu_base.group_tbu_faculty_leader'
)
PII_GROUPS = 'tbu_base.group_tbu_academic_office,tbu_base.group_tbu_lecturer'

VALID_LECTURER_TRANSITIONS = {
    'active': {'on_leave', 'retired', 'resigned'},
    'on_leave': {'active', 'retired', 'resigned'},
    'retired': set(),
    'resigned': set(),
}


class TbuLecturer(models.Model):
    _name = 'tbu.lecturer'
    _description = 'Hồ sơ Giảng viên'
    _rec_name = 'name'
    _rec_names_search = ['lecturer_code', 'name']
    _order = 'lecturer_code asc, id asc'

    lecturer_code = fields.Char('Mã giảng viên', required=True, index=True, trim=True)
    name = fields.Char('Họ và tên', required=True, index=True, trim=True)

    employee_id = fields.Many2one(
        'hr.employee', string='Hồ sơ nhân sự (HR)', index=True, ondelete='restrict',
        default=False, copy=False, groups=EMPLOYEE_GROUPS,
    )
    user_id = fields.Many2one(
        'res.users', string='Tài khoản Portal', index=True, ondelete='restrict',
        default=False, copy=False, groups=USER_GROUPS,
    )
    faculty_id = fields.Many2one(
        'tbu.faculty', string='Khoa chủ quản', required=True, index=True, ondelete='restrict',
        groups=ORG_GROUPS,
    )
    department_id = fields.Many2one(
        'tbu.department', string='Bộ môn', index=True, ondelete='restrict', default=False,
        domain="[('faculty_id', '=', faculty_id)]", groups=ORG_GROUPS,
    )

    faculty_name = fields.Char('Khoa', compute='_compute_org_labels', compute_sudo=True)
    department_name = fields.Char('Bộ môn', compute='_compute_org_labels', compute_sudo=True)

    academic_title = fields.Selection([
        ('none', 'Không'),
        ('assoc_prof', 'Phó Giáo sư'),
        ('prof', 'Giáo sư'),
    ], string='Học hàm', default='none')
    degree = fields.Selection([
        ('bachelor', 'Cử nhân / Kỹ sư'),
        ('master', 'Thạc sĩ'),
        ('doctor', 'Tiến sĩ'),
        ('doctor_sc', 'Tiến sĩ khoa học'),
    ], string='Học vị', required=True, default='master')
    lecturer_type = fields.Selection([
        ('full_time', 'Cơ hữu'),
        ('visiting', 'Thỉnh giảng'),
    ], string='Loại giảng viên', required=True, index=True, default='full_time')
    employment_status = fields.Selection([
        ('active', 'Đang công tác'),
        ('on_leave', 'Tạm nghỉ / Đi học'),
        ('retired', 'Nghỉ hưu'),
        ('resigned', 'Nghỉ việc'),
    ], string='Trạng thái công tác', required=True, index=True, default='active', copy=False)

    work_email = fields.Char('Email công tác', index=True, trim=True)
    work_phone = fields.Char('Điện thoại công tác', trim=True)
    office_room = fields.Char('Phòng làm việc', trim=True)
    active = fields.Boolean('Đang sử dụng', default=True, index=True)

    # PII fields protected at ORM field-access level.
    national_id = fields.Char('Số CCCD/CMND', trim=True, groups=PII_GROUPS)
    date_of_birth = fields.Date('Ngày sinh', default=False, groups=PII_GROUPS)
    gender = fields.Selection([
        ('male', 'Nam'),
        ('female', 'Nữ'),
        ('other', 'Khác'),
    ], string='Giới tính', default=False, groups=PII_GROUPS)
    personal_phone = fields.Char('Số điện thoại cá nhân', trim=True, groups=PII_GROUPS)
    personal_email = fields.Char('Email cá nhân', trim=True, groups=PII_GROUPS)
    address = fields.Char('Địa chỉ cư trú cá nhân', trim=True, groups=PII_GROUPS)
    note = fields.Text('Ghi chú nội bộ', groups=ACADEMIC_OFFICE)

    _lecturer_code_lower_uniq = models.UniqueIndex(
        '(LOWER(lecturer_code))',
        'Mã giảng viên đã tồn tại (không phân biệt chữ hoa/thường).',
    )
    _employee_uniq = models.UniqueIndex(
        '(employee_id) WHERE employee_id IS NOT NULL',
        'Mỗi hồ sơ nhân sự (hr.employee) chỉ được gắn tối đa một giảng viên.',
    )
    _user_uniq = models.UniqueIndex(
        '(user_id) WHERE user_id IS NOT NULL',
        'Mỗi tài khoản người dùng chỉ được gắn tối đa một hồ sơ giảng viên.',
    )
    _national_id_uniq = models.UniqueIndex(
        "(LOWER(TRIM(national_id))) WHERE national_id IS NOT NULL AND TRIM(national_id) <> ''",
        'Số CCCD/CMND đã tồn tại trên một hồ sơ giảng viên khác.',
    )
    _faculty_dept_status_idx = models.Index(
        '(faculty_id, department_id, employment_status)',
    )

    @api.depends('lecturer_code', 'name')
    def _compute_display_name(self):
        for lecturer in self:
            lecturer.display_name = f'[{lecturer.lecturer_code}] {lecturer.name}'

    @api.depends('faculty_id.name', 'department_id.name')
    def _compute_org_labels(self):
        for lecturer in self:
            lecturer.faculty_name = lecturer.faculty_id.name or False
            lecturer.department_name = lecturer.department_id.name or False

    @api.constrains('lecturer_code')
    def _check_lecturer_code(self):
        for lecturer in self:
            code = (lecturer.lecturer_code or '').strip()
            if not code or not CODE_PATTERN.fullmatch(code):
                raise ValidationError(_('Mã giảng viên chỉ được chứa chữ cái Latin, chữ số và các dấu _, - hoặc .'))

    @api.constrains('national_id')
    def _check_national_id(self):
        for lecturer in self:
            nid = (lecturer.national_id or '').strip()
            if nid and not NATIONAL_ID_PATTERN.fullmatch(nid):
                raise ValidationError(_('Số CCCD/CMND phải gồm đúng 9 hoặc 12 chữ số.'))

    @api.constrains('date_of_birth')
    def _check_date_of_birth(self):
        today = fields.Date.context_today(self)
        for lecturer in self:
            if lecturer.date_of_birth and (
                lecturer.date_of_birth < MIN_BIRTH_DATE or lecturer.date_of_birth >= today
            ):
                raise ValidationError(_('Ngày sinh phải từ 01/01/1900 đến trước ngày hiện tại.'))

    @api.constrains('faculty_id', 'department_id')
    def _check_department_faculty(self):
        for lecturer in self:
            if lecturer.department_id and lecturer.department_id.faculty_id != lecturer.faculty_id:
                raise ValidationError(_('Bộ môn của giảng viên phải trực thuộc cùng Khoa chủ quản.'))

    @api.constrains('user_id', 'employee_id')
    def _check_user_and_employee(self):
        student_group = self.env.ref('tbu_base.group_tbu_student', raise_if_not_found=False)
        lecturer_group = self.env.ref('tbu_base.group_tbu_lecturer', raise_if_not_found=False)
        Student = self.env['tbu.student'].with_context(active_test=False).sudo()
        for lecturer in self:
            if lecturer.user_id:
                user_sudo = lecturer.user_id.sudo()
                if not user_sudo.share or not user_sudo._is_portal():
                    raise ValidationError(_('Tài khoản gắn cho giảng viên bắt buộc phải là tài khoản Portal.'))
                if lecturer_group and not user_sudo.has_group('tbu_base.group_tbu_lecturer'):
                    raise ValidationError(_('Tài khoản Portal của giảng viên phải thuộc nhóm Giảng viên.'))
                if student_group and user_sudo.has_group('tbu_base.group_tbu_student'):
                    raise ValidationError(_('Không thể gắn tài khoản thuộc nhóm Sinh viên cho Giảng viên.'))
                if Student.search_count([('user_id', '=', user_sudo.id)], limit=1):
                    raise ValidationError(_('Tài khoản này đã được gắn với một hồ sơ Sinh viên.'))

            if lecturer.employee_id:
                emp_user_sudo = lecturer.employee_id.sudo().user_id
                if emp_user_sudo:
                    if emp_user_sudo.share:
                        raise ValidationError(_(
                            'Tài khoản gắn trên hồ sơ nhân sự (hr.employee.user_id) phải là tài khoản nội bộ (Internal).'
                        ))
                    if lecturer.user_id and emp_user_sudo == lecturer.user_id:
                        raise ValidationError(_(
                            'Tài khoản Portal giảng viên không được trùng với hr.employee.user_id.'
                        ))

    def _check_lifecycle_access(self):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(ACADEMIC_OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được phép thay đổi trạng thái công tác giảng viên.'))

    def write(self, vals):
        self.check_access('write')
        if 'employment_status' in vals:
            self._check_lifecycle_access()
            new_state = vals['employment_status']
            for lecturer in self:
                if (
                    new_state != lecturer.employment_status
                    and new_state not in VALID_LECTURER_TRANSITIONS.get(lecturer.employment_status, set())
                ):
                    raise UserError(_(
                        'Không thể chuyển trạng thái công tác từ %(old)s sang %(new)s.',
                        old=lecturer.employment_status,
                        new=new_state,
                    ))
        return super().write(vals)

    def _transition_employment_status(self, allowed_sources, target_status, error_message):
        self._check_lifecycle_access()
        if any(lecturer.employment_status not in allowed_sources for lecturer in self):
            raise UserError(error_message)
        return self.write({'employment_status': target_status})

    def action_set_on_leave(self):
        return self._transition_employment_status(
            {'active'}, 'on_leave', _('Chỉ giảng viên đang công tác mới có thể chuyển sang Tạm nghỉ.'),
        )

    def action_activate(self):
        return self._transition_employment_status(
            {'on_leave'}, 'active', _('Chỉ giảng viên đang Tạm nghỉ mới có thể quay lại Đang công tác.'),
        )

    def action_retire(self):
        return self._transition_employment_status(
            {'active', 'on_leave'}, 'retired',
            _('Không thể chuyển sang Nghỉ hưu từ trạng thái kết thúc.'),
        )

    def action_resign(self):
        return self._transition_employment_status(
            {'active', 'on_leave'}, 'resigned',
            _('Không thể chuyển sang Nghỉ việc từ trạng thái kết thúc.'),
        )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_linked(self):
        AdminClass = self.env['tbu.admin.class'].with_context(active_test=False).sudo()
        for lecturer in self.with_context(active_test=False):
            if lecturer.user_id or lecturer.employee_id or AdminClass.search_count(
                [('advisor_id', '=', lecturer.id)], limit=1,
            ):
                raise UserError(_(
                    'Không thể xóa hồ sơ giảng viên đã gắn tài khoản Portal, hồ sơ HR hoặc đang làm cố vấn học tập. '
                    'Hãy sử dụng chức năng Lưu trữ.'
                ))
