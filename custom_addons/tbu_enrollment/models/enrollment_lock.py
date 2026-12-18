from contextlib import contextmanager

from odoo import fields, models
from odoo.tools import SQL


OFFICE = 'tbu_base.group_tbu_academic_office'
OFFICE_ADMIN = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office'
ACADEMIC_INTERNAL = OFFICE_ADMIN + ',tbu_base.group_tbu_faculty_leader'
ACADEMIC_FINANCE = ACADEMIC_INTERNAL + ',tbu_base.group_tbu_accountant'
STUDENT_READ_GROUPS = ACADEMIC_FINANCE + ',tbu_base.group_tbu_student'
SECTION_READ_GROUPS = OFFICE_ADMIN + ',tbu_base.group_tbu_lecturer'


class TbuEnrollmentLockResource(models.AbstractModel):
    """Mixin cung cấp cột phiên bản khóa MVCC cho giao dịch đăng ký tín chỉ."""

    _name = 'tbu.enrollment.lock.resource'
    _description = 'Khóa tài nguyên đăng ký tín chỉ'

    enrollment_lock_version = fields.Integer(
        string='Phiên bản khóa đăng ký',
        default=0,
        copy=False,
        readonly=True,
        groups=OFFICE_ADMIN,
    )

    def _has_field_access(self, field, operation):
        if operation == 'write' and not self.env.su and field.name == 'enrollment_lock_version':
            return False
        return super()._has_field_access(field, operation)


class TbuStudent(models.Model):
    _name = 'tbu.student'
    _inherit = ['tbu.student', 'tbu.enrollment.lock.resource']


class TbuClassSection(models.Model):
    _name = 'tbu.class.section'
    _inherit = ['tbu.class.section', 'tbu.enrollment.lock.resource']


@contextmanager
def lock_enrollment_resources(env, student, sections):
    """Khóa tuần tự toàn cục (tbu.student -> tbu.class.section ORDER BY id ASC).

    Trả về dict `section_deltas` (`{section_id: delta}`). Khi khối thân hoàn tất
    với `section_deltas` khác rỗng, flush toàn bộ ghi nhận ORM rồi cập nhật nguyên tử
    `enrolled_count` và `enrollment_lock_version` qua SQL, chỉ invalidate các cột đó
    (tuyệt đối không chạm `write_date`).
    """
    student_model = env['tbu.student']
    section_model = env['tbu.class.section']
    student_id = student.id if student else None
    section_ids = tuple(sorted({sec.id for sec in sections if sec.id})) if sections else ()

    with env.cr.savepoint():
        if student_id:
            env.cr.execute(SQL(
                'SELECT id FROM %s WHERE id = %s FOR UPDATE',
                SQL.identifier(student_model._table),
                student_id,
            ))
        if section_ids:
            env.cr.execute(SQL(
                'SELECT id FROM %s WHERE id IN %s ORDER BY id ASC FOR UPDATE',
                SQL.identifier(section_model._table),
                section_ids,
            ))

        section_deltas = {}
        yield section_deltas

        if section_deltas:
            env.flush_all()
            for sec_id in sorted(section_deltas):
                delta = section_deltas[sec_id]
                env.cr.execute(SQL(
                    'UPDATE %s '
                    'SET enrolled_count = enrolled_count + %s, '
                    '    enrollment_lock_version = COALESCE(enrollment_lock_version, 0) + 1 '
                    'WHERE id = %s',
                    SQL.identifier(section_model._table),
                    delta,
                    sec_id,
                ))
            if student_id:
                env.cr.execute(SQL(
                    'UPDATE %s '
                    'SET enrollment_lock_version = COALESCE(enrollment_lock_version, 0) + 1 '
                    'WHERE id = %s',
                    SQL.identifier(student_model._table),
                    student_id,
                ))
                student_model.browse(student_id).invalidate_recordset(
                    ['enrollment_lock_version'], flush=False,
                )
            section_model.browse(list(section_deltas.keys())).invalidate_recordset(
                ['enrollment_lock_version', 'enrolled_count'], flush=False,
            )
