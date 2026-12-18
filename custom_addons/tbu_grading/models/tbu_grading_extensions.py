from odoo import _, api, fields, models
from odoo.exceptions import UserError


OFFICE = 'tbu_base.group_tbu_academic_office'
OFFICE_ADMIN = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office'
ACADEMIC_INTERNAL = OFFICE_ADMIN + ',tbu_base.group_tbu_faculty_leader'
LECTURER_AND_OFFICE = OFFICE_ADMIN + ',tbu_base.group_tbu_lecturer'
SECTION_ACCESS_GROUPS = ACADEMIC_INTERNAL + ',tbu_base.group_tbu_lecturer'
STUDENT_READ_GROUPS = ACADEMIC_INTERNAL + ',tbu_base.group_tbu_student'


class TbuCourse(models.Model):
    _inherit = 'tbu.course'

    exclude_from_gpa = fields.Boolean(
        string='Không tính vào GPA/CPA',
        default=False,
        index=True,
        help='Đánh dấu học phần điều kiện như GDTC, GDQP không tính vào mẫu số GPA/CPA.',
    )


class TbuAcademicRecord(models.Model):
    _inherit = 'tbu.academic.record'

    exclude_from_gpa = fields.Boolean(
        string='Không tính vào GPA/CPA',
        default=False,
        index=True,
    )
    is_exempt = fields.Boolean(
        string='Miễn / Chuyển đổi',
        default=False,
    )
    grade_line_id = fields.Many2one(
        'tbu.grade.line',
        string='Dòng phiếu điểm nguồn',
        ondelete='set null',
        readonly=True,
        copy=False,
        groups=OFFICE_ADMIN,
    )

    def write(self, vals):
        if not self.env.su and 'grade_line_id' in vals:
            raise UserError(_('Không được chỉnh sửa liên kết dòng phiếu điểm nguồn.'))
        return super().write(vals)

    @api.model
    def _prepare_record(self, vals):
        vals = super()._prepare_record(vals)
        if 'exclude_from_gpa' not in vals and vals.get('course_id'):
            course = self.env['tbu.course'].browse(vals['course_id'])
            if course.exists():
                vals['exclude_from_gpa'] = bool(course.exclude_from_gpa)
        if 'exclude_from_gpa' in vals:
            vals['exclude_from_gpa'] = bool(vals['exclude_from_gpa'])
        if 'is_exempt' in vals:
            vals['is_exempt'] = bool(vals['is_exempt'])
        return vals
