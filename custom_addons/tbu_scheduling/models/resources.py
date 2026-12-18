from contextlib import contextmanager

from odoo import fields, models
from odoo.tools import SQL


OFFICE_ADMIN = 'tbu_base.group_tbu_sys_admin,tbu_base.group_tbu_academic_office'
INTERNAL = OFFICE_ADMIN + ',tbu_base.group_tbu_faculty_leader'
OFFICE = 'tbu_base.group_tbu_academic_office'
FINAL_STATES = ('closed', 'cancelled')
STATE_SELECTION = [
    ('draft', 'Nháp'), ('open', 'Mở đăng ký'), ('locked', 'Đã chốt lớp'),
    ('closed', 'Đã kết thúc'), ('cancelled', 'Đã hủy'),
]
WEEKDAYS = [(str(day), f'Thứ {day + 1}') for day in range(1, 7)] + [('7', 'Chủ nhật')]


class SchedulingResource(models.AbstractModel):
    _name = 'tbu.scheduling.resource'
    _description = 'Khóa tài nguyên xếp lịch'

    schedule_lock_version = fields.Integer(
        'Phiên bản khóa lịch', default=0, copy=False, readonly=True, groups=OFFICE_ADMIN,
    )

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name == 'schedule_lock_version':
            return False
        return super()._has_field_access(field, operation)


class Room(models.Model):
    _name = 'tbu.room'
    _inherit = ['tbu.room', 'tbu.scheduling.resource']


class Lecturer(models.Model):
    _name = 'tbu.lecturer'
    _inherit = ['tbu.lecturer', 'tbu.scheduling.resource']


@contextmanager
def lock_resources(env, sections, rooms, lecturers):
    """Serialize mutations already authorized on sections/schedules.

    Section rows also serialize edits to inherited lecturer assignments against
    concurrent inserts, including the first schedule in a section.
    """
    locks = [
        ('tbu.class.section', sections.ids, 'write_date', SQL('write_date')),
        ('tbu.room', rooms.ids, 'schedule_lock_version', SQL('COALESCE(schedule_lock_version, 0) + 1')),
        ('tbu.lecturer', lecturers.ids, 'schedule_lock_version', SQL('COALESCE(schedule_lock_version, 0) + 1')),
    ]
    with env.cr.savepoint():
        for model_name, ids, _field, _value in locks:
            if ids:
                env.cr.execute(SQL(
                    'SELECT id FROM %s WHERE id IN %s ORDER BY id FOR UPDATE',
                    SQL.identifier(env[model_name]._table), tuple(sorted(ids)),
                ))
        yield
        # Flush normal ORM writes before invalidating cache entries changed by SQL.
        env.flush_all()
        for model_name, ids, field, value in locks:
            if ids:
                model = env[model_name]
                env.cr.execute(SQL(
                    'UPDATE %s SET %s = %s WHERE id IN %s',
                    SQL.identifier(model._table), SQL.identifier(field), value, tuple(ids),
                ))
                model.browse(ids).invalidate_recordset([field], flush=False)


def overlapping_dates_and_minutes(first, second):
    return (
        first.day_of_week == second.day_of_week
        and first.start_date <= second.end_date
        and second.start_date <= first.end_date
        and first.start_minute < second.end_minute
        and second.start_minute < first.end_minute
    )


# Context marker identity cannot be supplied by an RPC caller.
LOCKED_BY_SECTION = object()
