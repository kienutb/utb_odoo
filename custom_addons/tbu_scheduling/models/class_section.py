import re
from itertools import combinations, product

from odoo import _, api, Command, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL

from .resources import (
    FINAL_STATES, INTERNAL, LOCKED_BY_SECTION, OFFICE, OFFICE_ADMIN, STATE_SELECTION, WEEKDAYS,
    lock_resources, overlapping_dates_and_minutes,
)


AUDIT_FIELDS = {
    f'{prefix}_{suffix}' for prefix in ('opened', 'locked', 'closed', 'cancelled') for suffix in ('by_id', 'at')
}
LABEL_FIELDS = {'semester_code', 'semester_name', 'course_code', 'course_name', 'course_credits',
                'faculty_name', 'lecturer_name', 'schedule_summary'}
WORKFLOW_WRITE = object()


class ClassSection(models.Model):
    _name = 'tbu.class.section'
    _description = 'Lớp học phần'
    _order = 'semester_id desc, course_code asc, code asc, id asc'
    _rec_names_search = ['code', 'name', 'course_code', 'course_name']

    code = fields.Char('Mã lớp', required=True, index=True, trim=True)
    name = fields.Char('Tên lớp', required=True, index=True, trim=True)
    semester_id = fields.Many2one('tbu.semester', string='Học kỳ', required=True, index=True,
                                  ondelete='restrict', groups=INTERNAL)
    course_id = fields.Many2one('tbu.course', string='Học phần', required=True, index=True,
                                ondelete='restrict', groups=INTERNAL, domain=[('active', '=', True)])
    faculty_id = fields.Many2one(related='course_id.faculty_id', store=True, index=True, groups=INTERNAL)
    lecturer_id = fields.Many2one(
        'tbu.lecturer', string='Giảng viên phụ trách', index=True, ondelete='restrict', groups=OFFICE_ADMIN,
        domain=[('active', '=', True), ('employment_status', '=', 'active')],
    )
    max_capacity = fields.Integer('Sĩ số tối đa', required=True, default=40)
    enrolled_count = fields.Integer('Đã đăng ký', required=True, default=0, readonly=True, copy=False)
    remaining_seats = fields.Integer('Chỗ còn lại', compute='_compute_remaining_seats')
    state = fields.Selection(STATE_SELECTION, string='Trạng thái', required=True, index=True, default='draft',
                             readonly=True, copy=False)
    active = fields.Boolean('Hoạt động', default=True, index=True)
    note = fields.Text('Ghi chú nội bộ', groups=INTERNAL)
    schedule_ids = fields.One2many('tbu.class.schedule', 'section_id', string='Thời khóa biểu', copy=False)
    schedule_count = fields.Integer(compute='_compute_schedule_count')
    semester_code = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    semester_name = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True)
    course_code = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    course_name = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    course_credits = fields.Float(compute='_compute_safe_labels', compute_sudo=True, store=True, digits=(5, 2))
    faculty_name = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True)
    lecturer_name = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True)
    schedule_summary = fields.Char(compute='_compute_schedule_summary', compute_sudo=True)
    opened_by_id = fields.Many2one('res.users', ondelete='restrict', groups=INTERNAL, readonly=True, copy=False)
    opened_at = fields.Datetime(groups=INTERNAL, readonly=True, copy=False)
    locked_by_id = fields.Many2one('res.users', ondelete='restrict', groups=INTERNAL, readonly=True, copy=False)
    locked_at = fields.Datetime(groups=INTERNAL, readonly=True, copy=False)
    closed_by_id = fields.Many2one('res.users', ondelete='restrict', groups=INTERNAL, readonly=True, copy=False)
    closed_at = fields.Datetime(groups=INTERNAL, readonly=True, copy=False)
    cancelled_by_id = fields.Many2one('res.users', ondelete='restrict', groups=INTERNAL, readonly=True, copy=False)
    cancelled_at = fields.Datetime(groups=INTERNAL, readonly=True, copy=False)

    _semester_code_lower_uniq = models.UniqueIndex(
        '(semester_id, LOWER(code))', 'Mã lớp học phần đã tồn tại trong học kỳ này (không phân biệt chữ hoa/thường).',
    )
    _max_capacity_positive = models.Constraint('CHECK (max_capacity > 0)', 'Sĩ số tối đa phải lớn hơn 0.')
    _enrolled_count_bounds = models.Constraint(
        'CHECK (enrolled_count >= 0 AND enrolled_count <= max_capacity)',
        'Sĩ số đã đăng ký phải nằm trong khoảng từ 0 đến sĩ số tối đa.',
    )
    _semester_course_state_idx = models.Index('(semester_id, course_id, state, active)')

    def _has_field_access(self, field, operation):
        if field.name in AUDIT_FIELDS and self.env.context.get('_scheduling_workflow') is WORKFLOW_WRITE:
            return super()._has_field_access(field, operation)
        if operation == 'write' and not self.env.su and field.name in (
            LABEL_FIELDS | AUDIT_FIELDS | {'faculty_id', 'enrolled_count'}
        ):
            return False
        return super()._has_field_access(field, operation)

    def _order_to_sql(self, table, order, reverse=False):
        if (order or self._order) == self._order and not self._has_field_access(self._fields['semester_id'], 'read'):
            order = 'semester_code desc, course_code asc, code asc, id asc'
        return super()._order_to_sql(table, order, reverse)

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for section in self:
            section.display_name = f'[{section.code}] {section.name}'

    @api.depends('max_capacity', 'enrolled_count')
    def _compute_remaining_seats(self):
        for section in self:
            section.remaining_seats = max(0, section.max_capacity - section.enrolled_count)

    @api.depends('schedule_ids')
    @api.depends_context('uid')
    def _compute_schedule_count(self):
        for section in self:
            section.schedule_count = len(section.schedule_ids)

    @api.depends('semester_id.code', 'semester_id.name', 'course_id.code', 'course_id.name',
                 'course_id.credits', 'faculty_id.name', 'lecturer_id.name')
    def _compute_safe_labels(self):
        for section in self:
            section.semester_code = section.semester_id.code
            section.semester_name = section.semester_id.name
            section.course_code = section.course_id.code
            section.course_name = section.course_id.name
            section.course_credits = section.course_id.credits
            section.faculty_name = section.faculty_id.name
            section.lecturer_name = section.lecturer_id.name

    @api.depends('schedule_ids.day_of_week', 'schedule_ids.slot_label', 'schedule_ids.room_code')
    @api.depends_context('uid')
    def _compute_schedule_summary(self):
        days = dict(WEEKDAYS)
        for section in self:
            schedules = section.with_user(section.env.uid).schedule_ids
            section.schedule_summary = '; '.join(
                f'{days[schedule.day_of_week]} ({schedule.slot_label}, {schedule.room_code})'
                for schedule in schedules
            )

    @api.constrains('code')
    def _check_code(self):
        if any(not re.fullmatch(r'[A-Za-z0-9_.-]+', section.code or '') for section in self):
            raise ValidationError(_('Mã lớp chỉ được chứa chữ cái Latin, chữ số hoặc dấu _, - và .'))

    @api.constrains('course_id')
    def _check_course_active(self):
        if any(section.state == 'draft' and not section.course_id.active for section in self):
            raise ValidationError(_('Học phần của lớp nháp phải đang hoạt động.'))

    @api.constrains('lecturer_id')
    def _check_lecturer_active(self):
        if any(not lecturer.active or lecturer.employment_status != 'active' for lecturer in self.lecturer_id):
            raise ValidationError(_('Chỉ có thể phân công giảng viên đang công tác.'))

    @api.constrains('semester_id', 'max_capacity')
    def _check_schedule_limits(self):
        self.schedule_ids._check_schedule_dates()
        self.schedule_ids._check_room_capacity()

    def _check_schedule_editable(self):
        if any(section.state in FINAL_STATES for section in self):
            raise UserError(_('Không thể sửa lớp hoặc lịch của lớp đã kết thúc hoặc đã hủy.'))

    def _resources_for_commands(self, values_list):
        schedules = self.schedule_ids
        rooms = self.env['tbu.room']
        lecturers = self.env['tbu.lecturer']
        model = self.env['tbu.class.schedule']
        for vals in values_list:
            lecturers |= lecturers.browse(vals.get('lecturer_id'))
            for command in vals.get('schedule_ids', ()):
                if command[0] == Command.SET:
                    schedules |= model.browse(command[2])
                elif command[0] in (Command.LINK, Command.UPDATE, Command.DELETE, Command.UNLINK):
                    schedules |= model.browse(command[1])
                if command[0] in (Command.CREATE, Command.UPDATE):
                    rooms |= rooms.browse(command[2].get('room_id'))
                    lecturers |= lecturers.browse(command[2].get('lecturer_id'))
        sections = self | schedules.section_id
        sections.check_access('read')
        rooms |= schedules.room_id
        lecturers |= schedules.lecturer_id | schedules.effective_lecturer_id | sections.lecturer_id
        return sections, rooms, lecturers

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        defaults = self.default_get(['lecturer_id', 'schedule_ids'])
        vals_list = [defaults | vals for vals in vals_list]
        for vals in vals_list:
            if vals.get('enrolled_count') or vals.get('state', 'draft') != 'draft':
                raise UserError(_('Lớp mới phải là lớp nháp và chưa có sinh viên đăng ký.'))
            vals.pop('enrolled_count', None)
            vals['state'] = 'draft'
        context = {key: value for key, value in self.env.context.items()
                   if key not in {'default_enrolled_count', 'default_state'}}
        sections, rooms, lecturers = self._resources_for_commands(vals_list)
        with lock_resources(self.env, sections, rooms, lecturers):
            records = super(ClassSection, self.with_context(context, _scheduling_lock=LOCKED_BY_SECTION)).create(vals_list)
            records.schedule_ids._check_schedule_conflicts()
            return records.with_env(self.env)

    def write(self, vals):
        self.check_access('write')
        self._check_schedule_editable()
        if 'state' in vals:
            raise UserError(_('Dùng các thao tác vòng đời để thay đổi trạng thái lớp.'))
        if any(section.state == 'locked' for section in self) and (
            vals.keys() & {'semester_id', 'course_id', 'code'} or vals.get('active') is False
        ):
            raise UserError(_('Không thể đổi mã, học kỳ, học phần hoặc lưu trữ lớp đã chốt.'))
        if not vals.keys() & {'lecturer_id', 'semester_id', 'schedule_ids', 'active', 'max_capacity'}:
            return super().write(vals)
        sections, rooms, lecturers = self._resources_for_commands([vals])
        with lock_resources(self.env, sections, rooms, lecturers):
            result = super(ClassSection, self.with_context(_scheduling_lock=LOCKED_BY_SECTION)).write(vals)
            sections.schedule_ids._check_schedule_conflicts()
            return result

    def _transition(self, source, destination, audit_prefix):
        self.check_access('write')
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được thay đổi trạng thái lớp.'))
        sections, rooms, lecturers = self._resources_for_commands([])
        with lock_resources(self.env, sections, rooms, lecturers):
            for section in self:
                if section.state not in source:
                    raise UserError(_('Không thể chuyển trạng thái lớp học phần từ trạng thái hiện tại.'))
                if destination == 'open' and (
                    not section.active or section.semester_id.state != 'open' or not section.course_id.active
                ):
                    raise UserError(_('Chỉ mở lớp hoạt động có học phần hoạt động và học kỳ đang mở.'))
                if destination == 'cancelled' and section.enrolled_count:
                    raise UserError(_('Không thể hủy lớp đã có sinh viên đăng ký.'))
            if destination == 'open':
                self.schedule_ids._check_schedule_dates()
                self.schedule_ids._check_room_capacity()
                self.schedule_ids._check_schedule_conflicts()
            # The workflow alone writes protected audit values after authorization.
            updates = {'state': destination, f'{audit_prefix}_by_id': self.env.uid,
                       f'{audit_prefix}_at': fields.Datetime.now()}
            self._write_workflow_values(updates)
        return True

    def _write_workflow_values(self, vals):
        super(ClassSection, self.with_context(_scheduling_workflow=WORKFLOW_WRITE)).write(vals)

    def action_open(self):
        return self._transition(('draft',), 'open', 'opened')

    def action_lock(self):
        return self._transition(('open',), 'locked', 'locked')

    def action_close(self):
        return self._transition(('locked',), 'closed', 'closed')

    def action_cancel(self):
        return self._transition(('draft', 'open', 'locked'), 'cancelled', 'cancelled')

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(section.state != 'draft' or section.enrolled_count for section in self):
            raise UserError(_('Chỉ xóa lớp nháp chưa có sinh viên đăng ký.'))

    def has_available_seat(self):
        self.ensure_one()
        self.check_access('read')
        return self.active and self.state == 'open' and self.enrolled_count < self.max_capacity

    def _read_reference_keys(self):
        self.check_access('read')
        if not self:
            return {}
        self.flush_recordset(['semester_id', 'course_id'])
        # Internal comparison only, using section IDs already filtered by ir.access.
        # Protected FK values never leave the public API.
        return {section_id: (semester, course) for section_id, semester, course in self.env.execute_query(SQL(
            'SELECT id, semester_id, course_id FROM tbu_class_section WHERE id IN %s', tuple(self.ids),
        ))}

    @api.model
    def get_open_sections_for_semester(self, semester_id, course_id=None):
        self.check_access('read')
        semester_id = semester_id.id if isinstance(semester_id, models.BaseModel) else semester_id
        course_id = course_id.id if isinstance(course_id, models.BaseModel) else course_id
        opened = self.search([('state', '=', 'open'), ('active', '=', True)])
        keys = opened._read_reference_keys()
        return opened.filtered(lambda sec: keys[sec.id][0] == semester_id and (
            not course_id or keys[sec.id][1] == course_id
        ))

    def check_sections_time_conflict(self, other_section):
        other_section = self.browse(other_section) if not isinstance(other_section, models.BaseModel) else other_section
        self.check_access('read')
        other_section.check_access('read')
        return self._find_conflicts(self | other_section, product(self, other_section))

    @api.model
    def find_schedule_conflicts(self, sections):
        sections = self.browse(sections.ids if isinstance(sections, models.BaseModel) else sections)
        return self._find_conflicts(sections, combinations(sections, 2))

    def _find_conflicts(self, sections, pairs):
        sections = self.browse(sections.ids)
        keys = sections._read_reference_keys()
        schedules = sections.schedule_ids
        schedules.check_access('read')
        schedules_by_section = schedules.grouped('section_id')
        result = []
        for first, second in pairs:
            if (first == second or keys[first.id][0] != keys[second.id][0]
                    or not first.active or not second.active or 'cancelled' in (first.state, second.state)):
                continue
            for sched_a, sched_b in product(
                schedules_by_section.get(first, ()), schedules_by_section.get(second, ()),
            ):
                if overlapping_dates_and_minutes(sched_a, sched_b):
                    result.append({
                        'section_a_id': first.id, 'section_b_id': second.id,
                        'schedule_a_id': sched_a.id, 'schedule_b_id': sched_b.id,
                        'day_of_week': sched_a.day_of_week,
                        'start_minute': max(sched_a.start_minute, sched_b.start_minute),
                        'end_minute': min(sched_a.end_minute, sched_b.end_minute),
                        'overlap_start_date': max(sched_a.start_date, sched_b.start_date),
                        'overlap_end_date': min(sched_a.end_date, sched_b.end_date),
                    })
        return result
