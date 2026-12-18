from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResUsers(models.Model):
    _inherit = 'res.users'

    tbu_student_ids = fields.One2many(
        'tbu.student', 'user_id', string='Hồ sơ Sinh viên',
        groups='tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office,tbu_base.group_tbu_student',
    )
    tbu_lecturer_ids = fields.One2many(
        'tbu.lecturer', 'user_id', string='Hồ sơ Giảng viên',
        groups=(
            'tbu_base.group_tbu_sys_admin,'
            'tbu_base.group_tbu_academic_office,'
            'tbu_base.group_tbu_faculty_leader,'
            'tbu_base.group_tbu_lecturer'
        ),
    )
    tbu_student_id = fields.Many2one(
        'tbu.student', string='Hồ sơ Sinh viên hiện hành',
        compute='_compute_tbu_profiles', compute_sudo=False,
    )
    tbu_lecturer_id = fields.Many2one(
        'tbu.lecturer', string='Hồ sơ Giảng viên hiện hành',
        compute='_compute_tbu_profiles', compute_sudo=False,
    )

    @api.depends('tbu_student_ids.active', 'tbu_lecturer_ids.active')
    def _compute_tbu_profiles(self):
        Student = self.env['tbu.student']
        Lecturer = self.env['tbu.lecturer']
        can_read_student = (
            Student.has_access('read')
            and Student.has_field_access(Student._fields['user_id'], 'read')
            and self.has_field_access(self._fields['tbu_student_ids'], 'read')
        )
        can_read_lecturer = (
            Lecturer.has_access('read')
            and Lecturer.has_field_access(Lecturer._fields['user_id'], 'read')
            and self.has_field_access(self._fields['tbu_lecturer_ids'], 'read')
        )

        student_by_user = {}
        if can_read_student and self.ids:
            for student in Student.search([('user_id', 'in', self.ids), ('active', '=', True)]):
                student_by_user.setdefault(student.user_id.id, student)

        lecturer_by_user = {}
        if can_read_lecturer and self.ids:
            for lecturer in Lecturer.search([('user_id', 'in', self.ids), ('active', '=', True)]):
                lecturer_by_user.setdefault(lecturer.user_id.id, lecturer)

        for user in self:
            user.tbu_student_id = student_by_user.get(user.id, False)
            user.tbu_lecturer_id = lecturer_by_user.get(user.id, False)

    def _get_tbu_student(self):
        self.ensure_one()
        Student = self.env['tbu.student']
        if not (
            Student.has_access('read')
            and Student.has_field_access(Student._fields['user_id'], 'read')
            and self.has_field_access(self._fields['tbu_student_ids'], 'read')
        ):
            return Student
        return Student.search([('user_id', '=', self.id), ('active', '=', True)], limit=1)

    def _get_tbu_lecturer(self):
        self.ensure_one()
        Lecturer = self.env['tbu.lecturer']
        if not (
            Lecturer.has_access('read')
            and Lecturer.has_field_access(Lecturer._fields['user_id'], 'read')
            and self.has_field_access(self._fields['tbu_lecturer_ids'], 'read')
        ):
            return Lecturer
        return Lecturer.search([('user_id', '=', self.id), ('active', '=', True)], limit=1)

    @api.constrains('group_ids')
    def _check_tbu_portal_disjoint_roles(self):
        student_group = self.env.ref('tbu_base.group_tbu_student', raise_if_not_found=False)
        lecturer_group = self.env.ref('tbu_base.group_tbu_lecturer', raise_if_not_found=False)
        if not student_group or not lecturer_group:
            return
        for user in self:
            if student_group in user.all_group_ids and lecturer_group in user.all_group_ids:
                raise ValidationError(_(
                    'Một tài khoản người dùng không thể đồng thời thuộc nhóm Sinh viên và Giảng viên.'
                ))
