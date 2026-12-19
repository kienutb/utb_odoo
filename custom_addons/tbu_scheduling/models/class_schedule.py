from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.orm.domains import Domain

from .resources import FINAL_STATES, INTERNAL, LOCKED_BY_SECTION, OFFICE, OFFICE_ADMIN, WEEKDAYS, lock_resources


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

    @api.model
    def get_timetable_grid_data(
        self,
        semester_id=False,
        view_mode='week',
        room_id=False,
        lecturer_id=False,
        faculty_id=False,
        week_date=False,
    ):
        self.check_access('read')
        allowed_groups = (
            'tbu_base.group_tbu_academic_office',
            'tbu_base.group_tbu_sys_admin',
            'tbu_base.group_tbu_faculty_leader',
        )
        if not self.env.su and not any(self.env.user.has_group(group) for group in allowed_groups):
            raise AccessError(_('Bạn không có quyền xem lưới thời khóa biểu.'))

        if view_mode not in ('week', 'room', 'lecturer'):
            view_mode = 'week'

        can_read_room_m2o = self._has_field_access(self._fields['room_id'], 'read')
        can_read_lecturer_m2o = self._has_field_access(self._fields['effective_lecturer_id'], 'read')
        can_read_slot_m2o = self._has_field_access(self._fields['start_slot_id'], 'read')
        can_read_faculty_m2o = self._has_field_access(self._fields['faculty_id'], 'read')

        semester_model = self.env['tbu.semester']
        room_model = self.env['tbu.room']
        lecturer_model = self.env['tbu.lecturer']
        faculty_model = self.env['tbu.faculty']
        slot_model = self.env['tbu.time.slot']

        can_read_semesters = semester_model.has_access('read')
        can_read_rooms = room_model.has_access('read')
        can_read_lecturers = lecturer_model.has_access('read')
        can_read_faculties = faculty_model.has_access('read')
        can_read_slots = slot_model.has_access('read')

        semesters_rs = semester_model.search([], order='start_date desc, id desc') if can_read_semesters else semester_model
        semesters = [
            {
                'id': sem.id,
                'code': sem.code,
                'name': sem.name,
                'start_date': fields.Date.to_string(sem.start_date) if sem.start_date else False,
                'end_date': fields.Date.to_string(sem.end_date) if sem.end_date else False,
                'state': sem.state,
                'is_current': sem.is_current,
            }
            for sem in semesters_rs
        ]

        selected_semester_rs = semester_model
        if semester_id:
            try:
                requested_semester_id = int(semester_id)
            except (TypeError, ValueError):
                requested_semester_id = False
            if requested_semester_id:
                selected_semester_rs = semesters_rs.filtered(lambda sem: sem.id == requested_semester_id)[:1]
        elif semesters_rs:
            selected_semester_rs = (
                semesters_rs.filtered('is_current')[:1]
                or semesters_rs.filtered(lambda sem: sem.state == 'open')[:1]
                or semesters_rs[:1]
            )

        selected_semester = (
            {
                'id': selected_semester_rs.id,
                'code': selected_semester_rs.code,
                'name': selected_semester_rs.name,
                'start_date': fields.Date.to_string(selected_semester_rs.start_date) if selected_semester_rs.start_date else False,
                'end_date': fields.Date.to_string(selected_semester_rs.end_date) if selected_semester_rs.end_date else False,
                'state': selected_semester_rs.state,
            }
            if selected_semester_rs else False
        )

        # Compute Monday..Sunday week range. When week_date is omitted, return the whole semester.
        filter_by_week = bool(week_date)
        if filter_by_week:
            anchor_date = fields.Date.to_date(week_date)
        else:
            today = fields.Date.context_today(self)
            if (
                selected_semester_rs
                and selected_semester_rs.start_date
                and selected_semester_rs.end_date
                and not (selected_semester_rs.start_date <= today <= selected_semester_rs.end_date)
            ):
                anchor_date = selected_semester_rs.start_date
            else:
                anchor_date = today
        week_start_date = anchor_date - timedelta(days=anchor_date.weekday())
        week_end_date = week_start_date + timedelta(days=6)

        faculties = []
        if can_read_faculties:
            faculties_rs = faculty_model.search([('active', '=', True)], order='name asc, id asc')
            faculties = [
                {'id': fac.id, 'code': fac.code, 'name': fac.name}
                for fac in faculties_rs
            ]

        def _parse_int(value):
            if value is False or value is None or value == '':
                return False
            if isinstance(value, bool):
                return False
            try:
                return int(value)
            except (TypeError, ValueError):
                return False

        domain = [
            ('section_state', '!=', 'cancelled'),
            ('section_id.active', '=', True),
        ]
        impossible_filter = False
        if selected_semester_rs:
            domain.append(('semester_id', '=', selected_semester_rs.id))
        else:
            impossible_filter = True

        parsed_faculty_id = _parse_int(faculty_id)
        if parsed_faculty_id and can_read_faculty_m2o:
            domain.append(('faculty_id', '=', parsed_faculty_id))
        elif faculty_id and not can_read_faculty_m2o:
            impossible_filter = True

        base_schedules = (
            self.browse()
            if impossible_filter
            else self.search(domain, order='day_of_week asc, start_minute asc, start_date asc, id asc')
        )

        # Apply optional room / lecturer / week filters using caller ACL only (0 sudo).
        filtered_domain = list(domain)
        if filter_by_week:
            filtered_domain.extend([
                ('start_date', '<=', week_end_date),
                ('end_date', '>=', week_start_date),
            ])

        if room_id:
            parsed_room_id = _parse_int(room_id)
            if can_read_room_m2o and parsed_room_id:
                filtered_domain.append(('room_id', '=', parsed_room_id))
            elif isinstance(room_id, str) and not parsed_room_id:
                room_code_filter = room_id[5:] if room_id.startswith('room:') else room_id
                filtered_domain.append(('room_code', '=', room_code_filter))
            elif parsed_room_id and can_read_rooms:
                matched_room = room_model.search([('id', '=', parsed_room_id)], limit=1)
                if matched_room:
                    filtered_domain.append(('room_code', '=', matched_room.code))
                else:
                    impossible_filter = True
            else:
                impossible_filter = True

        if lecturer_id:
            parsed_lecturer_id = _parse_int(lecturer_id)
            if can_read_lecturer_m2o and parsed_lecturer_id:
                filtered_domain.append(('effective_lecturer_id', '=', parsed_lecturer_id))
            elif isinstance(lecturer_id, str) and not parsed_lecturer_id:
                if lecturer_id == 'unassigned':
                    filtered_domain.append(('lecturer_name', '=', False))
                else:
                    lec_name_filter = lecturer_id[9:] if lecturer_id.startswith('lecturer:') else lecturer_id
                    filtered_domain.append(('lecturer_name', '=', lec_name_filter))
            elif parsed_lecturer_id and can_read_lecturers:
                matched_lec = lecturer_model.search([('id', '=', parsed_lecturer_id)], limit=1)
                if matched_lec:
                    filtered_domain.append(('lecturer_name', '=', matched_lec.name))
                else:
                    impossible_filter = True
            else:
                impossible_filter = True

        schedules = (
            self.browse()
            if impossible_filter
            else self.search(filtered_domain, order='day_of_week asc, start_minute asc, start_date asc, id asc')
        )

        if filter_by_week:
            # A recurring schedule can overlap the week without occurring on its weekday.
            schedules = schedules.filtered(
                lambda schedule: schedule.start_date
                <= week_start_date + timedelta(days=int(schedule.day_of_week) - 1)
                <= schedule.end_date
            )

        # Build filter options: full master data for Office/SysAdmin, Safe-Label derived for Faculty Leader.
        if can_read_rooms and can_read_room_m2o:
            rooms_rs = room_model.search([('active', '=', True)], order='building asc, code asc, id asc')
            rooms = [
                {
                    'id': room.id,
                    'key': str(room.id),
                    'code': room.code,
                    'name': room.name,
                    'capacity': room.capacity,
                    'label': f'{room.code} — {room.name}' if room.name and room.name != room.code else (room.code or room.name),
                }
                for room in rooms_rs
            ]
        else:
            room_map = {}
            for sched in base_schedules:
                code = sched.room_code or ''
                name = sched.room_name or code
                if not code and not name:
                    continue
                key = f'room:{code}' if code else f'room:{name}'
                if key not in room_map:
                    room_map[key] = {
                        'id': key,
                        'key': key,
                        'code': code,
                        'name': name,
                        'capacity': 0,
                        'label': f'{code} — {name}' if code and name and name != code else (code or name),
                    }
            rooms = sorted(room_map.values(), key=lambda item: (item['code'], item['label']))

        if can_read_lecturers and can_read_lecturer_m2o:
            lecturers_rs = lecturer_model.search(
                [('active', '=', True), ('employment_status', '=', 'active')],
                order='name asc, id asc',
            )
            lecturers = [
                {
                    'id': lec.id,
                    'key': str(lec.id),
                    'code': lec.lecturer_code,
                    'name': lec.name,
                    'label': f'{lec.name} ({lec.lecturer_code})' if lec.lecturer_code else lec.name,
                }
                for lec in lecturers_rs
            ]
        else:
            lec_map = {}
            for sched in base_schedules:
                name = sched.lecturer_name or ''
                if not name:
                    continue
                key = f'lecturer:{name}'
                if key not in lec_map:
                    lec_map[key] = {
                        'id': key,
                        'key': key,
                        'code': '',
                        'name': name,
                        'label': name,
                    }
            lecturers = sorted(lec_map.values(), key=lambda item: item['label'])

        if can_read_slots and can_read_slot_m2o:
            slots_rs = slot_model.search(
                [('active', '=', True)],
                order='period_number asc, start_minute asc, id asc',
            )
            slots = [
                {
                    'id': slot.id,
                    'period_number': slot.period_number,
                    'session': slot.session,
                    'start_time': slot.start_time,
                    'end_time': slot.end_time,
                    'start_minute': slot.start_minute,
                    'end_minute': slot.end_minute,
                    'label': f'Tiết {slot.period_number} ({slot.start_time}–{slot.end_time})',
                }
                for slot in slots_rs
            ]
        else:
            slot_map = {}
            for sched in base_schedules:
                skey = (sched.start_minute, sched.end_minute)
                if skey not in slot_map:
                    start_str = f'{sched.start_minute // 60:02d}:{sched.start_minute % 60:02d}'
                    end_str = f'{sched.end_minute // 60:02d}:{sched.end_minute % 60:02d}'
                    slot_map[skey] = {
                        'id': f'slot:{sched.start_minute}-{sched.end_minute}',
                        'period_number': 0,
                        'session': 'morning' if sched.start_minute < 720 else ('afternoon' if sched.start_minute < 1080 else 'evening'),
                        'start_time': start_str,
                        'end_time': end_str,
                        'start_minute': sched.start_minute,
                        'end_minute': sched.end_minute,
                        'label': sched.slot_label or f'{start_str}–{end_str}',
                    }
            slots = sorted(slot_map.values(), key=lambda item: (item['start_minute'], item['end_minute']))

        weekday_map = dict(WEEKDAYS)
        weekdays = [{'value': code, 'label': label} for code, label in WEEKDAYS]

        entries = []
        for sched in schedules:
            section = sched.section_id
            r_id = sched.room_id.id if can_read_room_m2o and sched.room_id else False
            r_code = sched.room_code or ''
            r_name = sched.room_name or r_code
            r_key = str(r_id) if r_id else (f'room:{r_code}' if r_code else f'room:{r_name}')

            l_id = sched.effective_lecturer_id.id if can_read_lecturer_m2o and sched.effective_lecturer_id else False
            l_name = sched.lecturer_name or ''
            l_key = str(l_id) if l_id else (f'lecturer:{l_name}' if l_name else 'unassigned')

            entries.append({
                'id': sched.id,
                'section_id': section.id,
                'section_code': section.code or '',
                'section_name': section.name or '',
                'section_state': sched.section_state or '',
                'enrolled_count': section.enrolled_count,
                'max_capacity': section.max_capacity,
                'course_code': sched.course_code or '',
                'course_name': sched.course_name or '',
                'semester_code': sched.semester_code or '',
                'faculty_id': sched.faculty_id.id if can_read_faculty_m2o and sched.faculty_id else False,
                'day_of_week': sched.day_of_week,
                'day_label': weekday_map.get(sched.day_of_week, ''),
                'start_minute': sched.start_minute,
                'end_minute': sched.end_minute,
                'start_time': f'{sched.start_minute // 60:02d}:{sched.start_minute % 60:02d}',
                'end_time': f'{sched.end_minute // 60:02d}:{sched.end_minute % 60:02d}',
                'slot_label': sched.slot_label or '',
                'start_slot_id': sched.start_slot_id.id if can_read_slot_m2o and sched.start_slot_id else False,
                'end_slot_id': sched.end_slot_id.id if can_read_slot_m2o and sched.end_slot_id else False,
                'room_id': r_id,
                'room_key': r_key,
                'room_code': r_code,
                'room_name': r_name,
                'lecturer_id': l_id,
                'lecturer_key': l_key,
                'lecturer_name': l_name,
                'start_date': fields.Date.to_string(sched.start_date) if sched.start_date else False,
                'end_date': fields.Date.to_string(sched.end_date) if sched.end_date else False,
                'note': sched.note or '',
            })

        groups = []
        if view_mode == 'room':
            grouped = {}
            for entry in entries:
                key = entry['room_key']
                if key not in grouped:
                    r_code = entry['room_code']
                    r_name = entry['room_name']
                    grouped[key] = {
                        'key': key,
                        'id': entry['room_id'] or key,
                        'code': r_code,
                        'label': f'{r_code} — {r_name}' if r_code and r_name and r_name != r_code else (r_code or r_name or _('Chưa rõ phòng')),
                        'entries': [],
                    }
                grouped[key]['entries'].append(entry)
            groups = sorted(grouped.values(), key=lambda g: (g['code'], g['label']))
        elif view_mode == 'lecturer':
            grouped = {}
            for entry in entries:
                key = entry['lecturer_key']
                if key not in grouped:
                    grouped[key] = {
                        'key': key,
                        'id': entry['lecturer_id'] or key,
                        'code': '',
                        'label': entry['lecturer_name'] or _('Chưa phân công giảng viên'),
                        'entries': [],
                    }
                grouped[key]['entries'].append(entry)
            groups = sorted(
                grouped.values(),
                key=lambda g: (1 if g['key'] == 'unassigned' else 0, g['label']),
            )

        return {
            'semesters': semesters,
            'selected_semester_id': selected_semester_rs.id if selected_semester_rs else False,
            'selected_semester': selected_semester,
            'rooms': rooms,
            'lecturers': lecturers,
            'faculties': faculties,
            'slots': slots,
            'weekdays': weekdays,
            'view_mode': view_mode,
            'week_start': fields.Date.to_string(week_start_date),
            'week_end': fields.Date.to_string(week_end_date),
            'can_auto_schedule': self.env.user.has_group(OFFICE),
            'entries': entries,
            'groups': groups,
        }
