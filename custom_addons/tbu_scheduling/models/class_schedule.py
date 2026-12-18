from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.orm.domains import Domain

from .resources import FINAL_STATES, INTERNAL, LOCKED_BY_SECTION, OFFICE_ADMIN, WEEKDAYS, lock_resources


class ClassSchedule(models.Model):
    _name = 'tbu.class.schedule'
    _description = 'Lịch học lớp học phần'
    _rec_name = 'display_name'
    _order = 'day_of_week asc, start_minute asc, start_date asc, id asc'

    section_id = fields.Many2one(
        'tbu.class.section', string='Lớp học phần', required=True, index=True, ondelete='cascade',
    )
    semester_id = fields.Many2one(related='section_id.semester_id', store=True, index=True, groups=INTERNAL)
    faculty_id = fields.Many2one(related='section_id.faculty_id', store=True, index=True, groups=INTERNAL)
    section_state = fields.Selection(related='section_id.state', store=True, index=True)
    day_of_week = fields.Selection(WEEKDAYS, string='Thứ', required=True, index=True, default='1')
    start_slot_id = fields.Many2one(
        'tbu.time.slot', string='Tiết bắt đầu', required=True, index=True, ondelete='restrict',
        groups=OFFICE_ADMIN, domain=[('active', '=', True)],
    )
    end_slot_id = fields.Many2one(
        'tbu.time.slot', string='Tiết kết thúc', required=True, index=True, ondelete='restrict',
        groups=OFFICE_ADMIN, domain=[('active', '=', True)],
    )
    start_minute = fields.Integer(compute='_compute_minutes', compute_sudo=True, store=True, index=True)
    end_minute = fields.Integer(compute='_compute_minutes', compute_sudo=True, store=True, index=True)
    start_date = fields.Date('Ngày bắt đầu', required=True, index=True)
    end_date = fields.Date('Ngày kết thúc', required=True, index=True)
    room_id = fields.Many2one(
        'tbu.room', string='Phòng học', required=True, index=True, ondelete='restrict', groups=OFFICE_ADMIN,
        domain=[('active', '=', True)],
    )
    lecturer_id = fields.Many2one(
        'tbu.lecturer', string='Giảng viên riêng', index=True, ondelete='restrict', groups=OFFICE_ADMIN,
        domain=[('active', '=', True), ('employment_status', '=', 'active')],
    )
    effective_lecturer_id = fields.Many2one(
        'tbu.lecturer', string='Giảng viên', index=True, ondelete='restrict', groups=OFFICE_ADMIN,
        compute='_compute_effective_lecturer', compute_sudo=True, store=True,
    )
    room_code = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    room_name = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True)
    lecturer_name = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True)
    course_code = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    course_name = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True)
    semester_code = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True, index=True)
    slot_label = fields.Char(compute='_compute_safe_labels', compute_sudo=True, store=True)
    note = fields.Char('Ghi chú', trim=True)

    _day_of_week_check = models.Constraint(
        "CHECK (day_of_week IN ('1','2','3','4','5','6','7'))", 'Thứ trong tuần không hợp lệ.',
    )
    _minute_range_check = models.Constraint(
        'CHECK (start_minute >= 0 AND end_minute <= 1440 AND end_minute > start_minute)',
        'Khung thời gian buổi học không hợp lệ.',
    )
    _date_range_check = models.Constraint(
        'CHECK (end_date >= start_date)', 'Ngày kết thúc buổi học phải lớn hơn hoặc bằng ngày bắt đầu.',
    )
    _room_conflict_idx = models.Index(
        '(semester_id, room_id, day_of_week, start_date, end_date, start_minute, end_minute)',
    )
    _lecturer_conflict_idx = models.Index(
        '(semester_id, effective_lecturer_id, day_of_week, start_date, end_date, start_minute, end_minute)',
    )
    _section_order_idx = models.Index('(section_id, day_of_week, start_minute)')

    def _has_field_access(self, field, operation):
        if operation == 'write' and not self.env.su and field.name in {
            'semester_id', 'faculty_id', 'section_state', 'start_minute', 'end_minute', 'effective_lecturer_id',
            'room_code', 'room_name', 'lecturer_name', 'course_code', 'course_name', 'semester_code', 'slot_label',
        }:
            return False
        return super()._has_field_access(field, operation)

    @api.depends('start_slot_id.start_minute', 'end_slot_id.end_minute')
    def _compute_minutes(self):
        for schedule in self:
            schedule.start_minute = schedule.start_slot_id.start_minute
            schedule.end_minute = schedule.end_slot_id.end_minute

    @api.depends('lecturer_id', 'section_id.lecturer_id')
    def _compute_effective_lecturer(self):
        for schedule in self:
            schedule.effective_lecturer_id = schedule.lecturer_id or schedule.section_id.lecturer_id

    @api.depends('room_id.code', 'room_id.name', 'effective_lecturer_id.name', 'section_id.course_code',
                 'section_id.course_name', 'section_id.semester_code', 'start_slot_id.period_number',
                 'end_slot_id.period_number', 'start_slot_id.start_time', 'end_slot_id.end_time')
    def _compute_safe_labels(self):
        for schedule in self:
            schedule.room_code = schedule.room_id.code
            schedule.room_name = schedule.room_id.name
            schedule.lecturer_name = schedule.effective_lecturer_id.name
            schedule.course_code = schedule.section_id.course_code
            schedule.course_name = schedule.section_id.course_name
            schedule.semester_code = schedule.section_id.semester_code
            start, end = schedule.start_slot_id, schedule.end_slot_id
            schedule.slot_label = (
                f'Tiết {start.period_number}–{end.period_number} ({start.start_time}–{end.end_time})'
                if start and end else False
            )

    @api.depends('course_code', 'day_of_week', 'slot_label')
    def _compute_display_name(self):
        for schedule in self:
            schedule.display_name = (
                f'{schedule.course_code or ""} - {dict(WEEKDAYS).get(schedule.day_of_week, "")}'
                f' ({schedule.slot_label or ""})'
            )

    @api.onchange('section_id')
    def _onchange_section_dates(self):
        if self.section_id:
            self.start_date = self.section_id.semester_id.start_date
            self.end_date = self.section_id.semester_id.end_date

    @api.constrains('start_slot_id', 'end_slot_id')
    def _check_slots(self):
        for schedule in self:
            start, end = schedule.start_slot_id, schedule.end_slot_id
            if not start.active or not end.active or end.start_minute < start.start_minute:
                raise ValidationError(_('Chọn các tiết đang hoạt động theo đúng thứ tự.'))

    @api.constrains('start_date', 'end_date', 'section_id')
    def _check_schedule_dates(self):
        for schedule in self:
            schedule._validate_dates(schedule.section_id, schedule.start_date, schedule.end_date)

    @api.model
    def _validate_dates(self, section, start, end):
        semester = section.semester_id
        if start and end and semester and not (
            semester.start_date <= fields.Date.to_date(start) <= fields.Date.to_date(end) <= semester.end_date
        ):
            raise ValidationError(_('Khoảng ngày của buổi học phải nằm trong học kỳ và theo đúng thứ tự.'))

    @api.constrains('room_id', 'section_id')
    def _check_room_capacity(self):
        if not self:
            return
        self.check_access('read')
        enforce = self.env['tbu.system.parameter'].get_param_value(
            'tbu.scheduling.enforce_room_capacity', default=True,
        )
        if enforce and any(schedule.room_id.capacity < schedule.section_id.max_capacity for schedule in self):
            raise ValidationError(_('Sức chứa phòng học nhỏ hơn sĩ số tối đa của lớp học phần.'))

    @api.constrains('lecturer_id')
    def _check_active_lecturer(self):
        for lecturer in self.lecturer_id:
            if not lecturer.active or lecturer.employment_status != 'active':
                raise ValidationError(_('Chỉ có thể phân công giảng viên đang công tác.'))

    def _check_schedule_conflicts(self):
        self.flush_model()
        for schedule in self:
            if not schedule.section_id.active or schedule.section_state == 'cancelled':
                continue
            overlap = Domain([
                ('id', '!=', schedule.id), ('semester_id', '=', schedule.semester_id.id),
                ('day_of_week', '=', schedule.day_of_week),
                ('start_date', '<=', schedule.end_date), ('end_date', '>=', schedule.start_date),
                ('start_minute', '<', schedule.end_minute), ('end_minute', '>', schedule.start_minute),
                ('section_state', '!=', 'cancelled'), ('section_id.active', '=', True),
            ])
            if self.search_count(overlap & Domain('room_id', '=', schedule.room_id.id), limit=1):
                raise ValidationError(_('Trùng lịch phòng học %s.', schedule.room_code))
            if schedule.effective_lecturer_id and self.search_count(
                overlap & Domain('effective_lecturer_id', '=', schedule.effective_lecturer_id.id), limit=1,
            ):
                raise ValidationError(_('Trùng lịch giảng dạy của giảng viên %s.', schedule.lecturer_name))

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        defaults = self.default_get(['section_id', 'room_id', 'lecturer_id'])
        vals_list = [defaults | vals for vals in vals_list]
        sections = self.env['tbu.class.section'].browse([vals['section_id'] for vals in vals_list if vals.get('section_id')])
        sections.check_access('read')
        sections._check_schedule_editable()
        for vals in vals_list:
            self._validate_dates(
                sections.browse(vals.get('section_id')), vals.get('start_date'), vals.get('end_date'),
            )
        if self.env.context.get('_scheduling_lock') is LOCKED_BY_SECTION:
            return super().create(vals_list)
        rooms = self.env['tbu.room'].browse([vals['room_id'] for vals in vals_list if vals.get('room_id')])
        lecturers = self.env['tbu.lecturer'].browse([vals['lecturer_id'] for vals in vals_list if vals.get('lecturer_id')])
        with lock_resources(self.env, sections, rooms, lecturers | sections.lecturer_id):
            schedules = super().create(vals_list)
            schedules._check_schedule_conflicts()
            return schedules

    def write(self, vals):
        self.check_access('write')
        sections = self.section_id | self.env['tbu.class.section'].browse(vals.get('section_id'))
        sections.check_access('read')
        sections._check_schedule_editable()
        for schedule in self:
            schedule._validate_dates(
                sections.browse(vals['section_id']) if 'section_id' in vals else schedule.section_id,
                vals.get('start_date', schedule.start_date), vals.get('end_date', schedule.end_date),
            )
        if self.env.context.get('_scheduling_lock') is LOCKED_BY_SECTION:
            return super().write(vals)
        rooms = self.room_id | self.env['tbu.room'].browse(vals.get('room_id'))
        lecturers = (
            self.effective_lecturer_id | self.lecturer_id | sections.lecturer_id
            | self.env['tbu.lecturer'].browse(vals.get('lecturer_id'))
        )
        with lock_resources(self.env, sections, rooms, lecturers):
            result = super().write(vals)
            self._check_schedule_conflicts()
            return result

    @api.ondelete(at_uninstall=False)
    def _unlink_only_editable_section(self):
        if any(section.state in ('locked', *FINAL_STATES) for section in self.section_id):
            raise UserError(_('Không thể xóa lịch của lớp đã chốt, kết thúc hoặc hủy.'))
