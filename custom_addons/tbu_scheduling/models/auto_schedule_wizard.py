from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .resources import OFFICE, WEEKDAYS


WEEKDAY_SCOPES = {
    'mon_fri': [str(day) for day in range(1, 6)],
    'mon_sat': [str(day) for day in range(1, 7)],
    'all': [str(day) for day in range(1, 8)],
}


def _intervals_overlap(start_a, end_a, min_start_a, min_end_a, start_b, end_b, min_start_b, min_end_b):
    return (
        start_a <= end_b
        and start_b <= end_a
        and min_start_a < min_end_b
        and min_start_b < min_end_a
    )


def _has_busy_overlap(entries, start_date, end_date, start_minute, end_minute):
    return any(
        _intervals_overlap(
            start_date, end_date, start_minute, end_minute,
            b_start, b_end, b_min_start, b_min_end,
        )
        for b_start, b_end, b_min_start, b_min_end in entries
    )


class TbuAutoScheduleWizard(models.TransientModel):
    _name = 'tbu.auto.schedule.wizard'
    _description = 'Trình hướng dẫn xếp thời khóa biểu tự động'

    @api.model
    def _default_semester_id(self):
        semester_model = self.env['tbu.semester']
        if not semester_model.has_access('read'):
            return False
        semester = semester_model.search(
            [('state', '=', 'open')],
            order='start_date desc, id desc',
            limit=1,
        )
        if not semester:
            semester = semester_model.search(
                [('state', '=', 'draft')],
                order='start_date desc, id desc',
                limit=1,
            )
        return semester.id if semester else False

    semester_id = fields.Many2one(
        'tbu.semester',
        string='Học kỳ',
        required=True,
        ondelete='cascade',
        domain="[('state', 'in', ('draft', 'open'))]",
        default=_default_semester_id,
    )
    faculty_id = fields.Many2one(
        'tbu.faculty',
        string='Khoa',
        ondelete='set null',
        default=False,
    )
    section_ids = fields.Many2many(
        'tbu.class.section',
        'tbu_auto_schedule_wizard_section_rel',
        'wizard_id',
        'section_id',
        string='Lớp học phần chỉ định',
        domain="[('semester_id', '=', semester_id), ('state', 'in', ('draft', 'open'))]",
    )
    room_ids = fields.Many2many(
        'tbu.room',
        'tbu_auto_schedule_wizard_room_rel',
        'wizard_id',
        'room_id',
        string='Phòng học ứng viên',
        domain="[('active', '=', True)]",
    )
    sessions_per_week = fields.Integer(
        string='Số buổi mỗi tuần',
        required=True,
        default=1,
    )
    slots_per_session = fields.Integer(
        string='Số tiết liên tiếp mỗi buổi',
        required=True,
        default=3,
    )
    weekday_scope = fields.Selection(
        [
            ('mon_sat', 'Thứ 2 – Thứ 7'),
            ('mon_fri', 'Thứ 2 – Thứ 6'),
            ('all', 'Cả tuần (Thứ 2 – CN)'),
        ],
        string='Phạm vi ngày trong tuần',
        required=True,
        default='mon_sat',
    )
    only_unscheduled = fields.Boolean(
        string='Chỉ xếp lớp chưa đủ buổi lịch',
        default=True,
    )
    replace_draft_schedules = fields.Boolean(
        string='Thay thế lịch của lớp Nháp',
        default=False,
    )
    state = fields.Selection(
        [
            ('config', 'Cấu hình'),
            ('preview', 'Xem trước'),
            ('done', 'Hoàn tất'),
        ],
        string='Trạng thái',
        required=True,
        default='config',
        readonly=True,
    )
    line_ids = fields.One2many(
        'tbu.auto.schedule.wizard.line',
        'wizard_id',
        string='Kết quả đề xuất',
    )
    scheduled_count = fields.Integer(
        string='Số buổi đề xuất',
        compute='_compute_counts',
        default=0,
    )
    unscheduled_count = fields.Integer(
        string='Số buổi không xếp được',
        compute='_compute_counts',
        default=0,
    )
    summary_note = fields.Text(
        string='Tóm tắt kết quả',
        readonly=True,
        default=False,
    )

    @api.depends('line_ids.status')
    def _compute_counts(self):
        for wizard in self:
            wizard.scheduled_count = sum(1 for line in wizard.line_ids if line.status == 'proposed')
            wizard.unscheduled_count = sum(1 for line in wizard.line_ids if line.status == 'unscheduled')

    @api.constrains('sessions_per_week', 'slots_per_session')
    def _check_parameters(self):
        for wizard in self:
            if not (1 <= wizard.sessions_per_week <= 6):
                raise ValidationError(_('Số buổi mỗi tuần phải nằm trong khoảng từ 1 đến 6.'))
            if not (1 <= wizard.slots_per_session <= 6):
                raise ValidationError(_('Số tiết liên tiếp mỗi buổi phải nằm trong khoảng từ 1 đến 6.'))

    @api.onchange('semester_id', 'faculty_id')
    def _onchange_scope_reset_sections(self):
        if self.section_ids:
            self.section_ids = self.section_ids.filtered(
                lambda sec: (
                    sec.semester_id == self.semester_id
                    and sec.state in ('draft', 'open')
                    and (not self.faculty_id or sec.faculty_id == self.faculty_id)
                )
            )

    def _check_office_access(self):
        self.env['tbu.class.schedule'].check_access('create')
        if not self.env.su and not self.env.user.has_group(OFFICE):
            raise AccessError(_('Chỉ Phòng Đào tạo được chạy trình hướng dẫn xếp thời khóa biểu tự động.'))

    def _get_target_sections(self):
        self.ensure_one()
        section_model = self.env['tbu.class.section']
        if self.section_ids:
            return self.section_ids.filtered(
                lambda sec: (
                    sec.active
                    and sec.semester_id == self.semester_id
                    and sec.state in ('draft', 'open')
                    and (not self.faculty_id or sec.faculty_id == self.faculty_id)
                )
            )
        domain = [
            ('semester_id', '=', self.semester_id.id),
            ('state', 'in', ('draft', 'open')),
            ('active', '=', True),
        ]
        if self.faculty_id:
            domain.append(('faculty_id', '=', self.faculty_id.id))
        return section_model.search(domain)

    def _get_candidate_rooms(self):
        self.ensure_one()
        if self.room_ids:
            return self.room_ids.filtered('active')
        return self.env['tbu.room'].search([('active', '=', True)])

    def _build_slot_blocks(self):
        self.ensure_one()
        k = self.slots_per_session
        slots = self.env['tbu.time.slot'].search(
            [('active', '=', True)],
            order='session asc, period_number asc, start_minute asc, id asc',
        )
        by_session = defaultdict(list)
        for slot in slots:
            by_session[slot.session].append(slot)

        session_order = ('morning', 'afternoon', 'evening')
        ordered_sessions = [s for s in session_order if s in by_session]
        ordered_sessions.extend(s for s in by_session if s not in session_order)

        blocks = []
        for session_key in ordered_sessions:
            group = sorted(by_session[session_key], key=lambda s: (s.period_number, s.start_minute, s.id))
            for idx in range(len(group) - k + 1):
                window = group[idx:idx + k]
                if all(
                    window[pos + 1].period_number == window[pos].period_number + 1
                    for pos in range(k - 1)
                ):
                    start_slot, end_slot = window[0], window[-1]
                    blocks.append((start_slot, end_slot, start_slot.start_minute, end_slot.end_minute))
        return blocks

    def _reopen_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Xếp thời khóa biểu tự động'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_preview(self):
        self.ensure_one()
        self._check_office_access()
        self._check_parameters()

        semester = self.semester_id
        if not semester or not semester.start_date or not semester.end_date:
            raise ValidationError(_('Học kỳ chưa có đầy đủ ngày bắt đầu và ngày kết thúc.'))

        sections = self._get_target_sections()
        rooms = self._get_candidate_rooms()
        slot_blocks = self._build_slot_blocks()
        allowed_days = WEEKDAY_SCOPES.get(self.weekday_scope, WEEKDAY_SCOPES['mon_sat'])
        enforce_capacity = self.env['tbu.system.parameter'].get_param_value(
            'tbu.scheduling.enforce_room_capacity', default=True,
        )

        # Build existing occupancy map while keeping open/locked/closed schedules intact.
        existing_schedules = self.env['tbu.class.schedule'].search([
            ('semester_id', '=', semester.id),
            ('section_state', '!=', 'cancelled'),
            ('section_id.active', '=', True),
        ])
        replace_draft_ids = (
            set(sections.filtered(lambda sec: sec.state == 'draft').ids)
            if self.replace_draft_schedules else set()
        )

        room_busy = defaultdict(list)
        lecturer_busy = defaultdict(list)
        section_busy = defaultdict(list)
        day_total_count = {day: 0 for day in allowed_days}
        lecturer_day_count = defaultdict(int)
        section_day_count = defaultdict(int)
        existing_count_by_section = defaultdict(int)

        for sched in existing_schedules:
            sec_id = sched.section_id.id
            if sec_id in replace_draft_ids:
                continue
            interval = (sched.start_date, sched.end_date, sched.start_minute, sched.end_minute)
            day = sched.day_of_week
            if sched.room_id:
                room_busy[(day, sched.room_id.id)].append(interval)
            if sched.effective_lecturer_id:
                lecturer_busy[(day, sched.effective_lecturer_id.id)].append(interval)
                lecturer_day_count[(sched.effective_lecturer_id.id, day)] += 1
            section_busy[(day, sec_id)].append(interval)
            section_day_count[(sec_id, day)] += 1
            if day in day_total_count:
                day_total_count[day] += 1
            existing_count_by_section[sec_id] += 1

        # Determine how many sessions each section needs.
        plan = []
        skipped_count = 0
        for sec in sections:
            if sec.id in replace_draft_ids:
                needed = self.sessions_per_week
            elif self.only_unscheduled:
                needed = max(0, self.sessions_per_week - existing_count_by_section[sec.id])
            else:
                needed = self.sessions_per_week
            if needed > 0:
                plan.append((sec, needed))
            else:
                skipped_count += 1

        # Most-Constrained-First (MCF) descending order.
        plan.sort(
            key=lambda item: (1 if item[0].lecturer_id else 0, item[0].max_capacity, -item[0].id),
            reverse=True,
        )

        # Clear previous preview lines and generate new proposals without writing tbu.class.schedule.
        self.line_ids.unlink()
        line_vals_list = []
        start_date = semester.start_date
        end_date = semester.end_date

        for sec, needed in plan:
            lec_id = sec.lecturer_id.id if sec.lecturer_id else False
            lec_name = sec.lecturer_id.name if sec.lecturer_id else (sec.lecturer_name or False)
            if enforce_capacity:
                candidate_rooms = sorted(
                    (room for room in rooms if room.capacity >= sec.max_capacity),
                    key=lambda room: (room.capacity, room.id),
                )
            else:
                candidate_rooms = sorted(rooms, key=lambda room: (room.capacity, room.id))

            for _session_idx in range(needed):
                if not slot_blocks:
                    line_vals_list.append({
                        'wizard_id': self.id,
                        'section_id': sec.id,
                        'lecturer_name': lec_name,
                        'start_date': start_date,
                        'end_date': end_date,
                        'status': 'unscheduled',
                        'reason': _(
                            'Không có cụm %s tiết liên tiếp hợp lệ trong cùng buổi học.',
                            self.slots_per_session,
                        ),
                    })
                    continue
                if not rooms:
                    line_vals_list.append({
                        'wizard_id': self.id,
                        'section_id': sec.id,
                        'lecturer_name': lec_name,
                        'start_date': start_date,
                        'end_date': end_date,
                        'status': 'unscheduled',
                        'reason': _('Không có phòng học đang hoạt động trong danh sách ứng viên.'),
                    })
                    continue
                if not candidate_rooms:
                    line_vals_list.append({
                        'wizard_id': self.id,
                        'section_id': sec.id,
                        'lecturer_name': lec_name,
                        'start_date': start_date,
                        'end_date': end_date,
                        'status': 'unscheduled',
                        'reason': _(
                            'Không có phòng học đủ sức chứa (>= %s sinh viên).',
                            sec.max_capacity,
                        ),
                    })
                    continue

                ordered_days = sorted(
                    allowed_days,
                    key=lambda d: (
                        section_day_count[(sec.id, d)],
                        lecturer_day_count[(lec_id, d)] if lec_id else 0,
                        day_total_count[d],
                        d,
                    ),
                )
                placed = False
                saw_room_conflict = False
                saw_lecturer_conflict = False
                saw_section_conflict = False

                for day in ordered_days:
                    for start_slot, end_slot, min_start, min_end in slot_blocks:
                        if _has_busy_overlap(
                            section_busy[(day, sec.id)], start_date, end_date, min_start, min_end,
                        ):
                            saw_section_conflict = True
                            continue
                        if lec_id and _has_busy_overlap(
                            lecturer_busy[(day, lec_id)], start_date, end_date, min_start, min_end,
                        ):
                            saw_lecturer_conflict = True
                            continue
                        chosen_room = None
                        for room in candidate_rooms:
                            if _has_busy_overlap(
                                room_busy[(day, room.id)], start_date, end_date, min_start, min_end,
                            ):
                                saw_room_conflict = True
                                continue
                            chosen_room = room
                            break
                        if not chosen_room:
                            continue

                        interval = (start_date, end_date, min_start, min_end)
                        room_busy[(day, chosen_room.id)].append(interval)
                        section_busy[(day, sec.id)].append(interval)
                        section_day_count[(sec.id, day)] += 1
                        day_total_count[day] += 1
                        if lec_id:
                            lecturer_busy[(day, lec_id)].append(interval)
                            lecturer_day_count[(lec_id, day)] += 1

                        line_vals_list.append({
                            'wizard_id': self.id,
                            'section_id': sec.id,
                            'lecturer_name': lec_name,
                            'day_of_week': day,
                            'start_slot_id': start_slot.id,
                            'end_slot_id': end_slot.id,
                            'room_id': chosen_room.id,
                            'start_date': start_date,
                            'end_date': end_date,
                            'status': 'proposed',
                            'reason': False,
                        })
                        placed = True
                        break
                    if placed:
                        break

                if not placed:
                    if saw_room_conflict and not saw_lecturer_conflict:
                        reason = _('Không còn phòng trống phù hợp ở các khung giờ khả dụng.')
                    elif saw_lecturer_conflict and not saw_room_conflict:
                        reason = _('Giảng viên đã kín lịch ở các khung giờ khả dụng.')
                    elif saw_section_conflict and not saw_room_conflict and not saw_lecturer_conflict:
                        reason = _('Lớp học phần đã kín lịch ở các khung giờ khả dụng.')
                    else:
                        reason = _('Không tìm được khe thời gian trống (trùng phòng, giảng viên hoặc lịch lớp).')
                    line_vals_list.append({
                        'wizard_id': self.id,
                        'section_id': sec.id,
                        'lecturer_name': lec_name,
                        'start_date': start_date,
                        'end_date': end_date,
                        'status': 'unscheduled',
                        'reason': reason,
                    })

        if line_vals_list:
            self.env['tbu.auto.schedule.wizard.line'].create(line_vals_list)

        proposed_count = sum(1 for vals in line_vals_list if vals['status'] == 'proposed')
        unscheduled_count = sum(1 for vals in line_vals_list if vals['status'] == 'unscheduled')
        summary_lines = [
            _('Học kỳ: %s', semester.name),
            _('Số lớp trong phạm vi: %s (bỏ qua do đã đủ lịch: %s)', len(sections), skipped_count),
            _('Đề xuất xếp được: %s buổi | Không xếp được: %s buổi', proposed_count, unscheduled_count),
        ]
        if self.replace_draft_schedules:
            summary_lines.append(
                _('Chế độ thay thế lịch lớp Nháp đang bật (%s lớp Nháp trong phạm vi).', len(replace_draft_ids)),
            )

        self.write({
            'state': 'preview',
            'summary_note': '\n'.join(summary_lines),
        })
        return self._reopen_wizard()

    def action_apply(self):
        self.ensure_one()
        self._check_office_access()

        if self.state != 'preview':
            self.action_preview()

        deleted_count = 0
        if self.replace_draft_schedules:
            target_draft_sections = self._get_target_sections().filtered(lambda sec: sec.state == 'draft')
            if target_draft_sections:
                old_draft_schedules = self.env['tbu.class.schedule'].search([
                    ('section_id', 'in', target_draft_sections.ids),
                    ('section_state', '=', 'draft'),
                ])
                if old_draft_schedules:
                    deleted_count = len(old_draft_schedules)
                    old_draft_schedules.unlink()

        proposed_lines = self.line_ids.filtered(
            lambda line: (
                line.status == 'proposed'
                and line.day_of_week
                and line.start_slot_id
                and line.end_slot_id
                and line.room_id
            )
        )
        created_schedules = self.env['tbu.class.schedule']
        if proposed_lines:
            vals_list = [
                {
                    'section_id': line.section_id.id,
                    'day_of_week': line.day_of_week,
                    'start_slot_id': line.start_slot_id.id,
                    'end_slot_id': line.end_slot_id.id,
                    'room_id': line.room_id.id,
                    'start_date': line.start_date,
                    'end_date': line.end_date,
                    'note': _('Tạo tự động bởi trình xếp TKB'),
                }
                for line in proposed_lines
            ]
            created_schedules = self.env['tbu.class.schedule'].create(vals_list)

        summary_lines = [
            _('Đã áp dụng thời khóa biểu cho học kỳ: %s', self.semester_id.name),
            _('Đã tạo mới: %s buổi học | Không xếp được: %s buổi', len(created_schedules), self.unscheduled_count),
        ]
        if deleted_count:
            summary_lines.append(_('Đã xóa thay thế: %s buổi lịch cũ của các lớp Nháp.', deleted_count))

        self.write({
            'state': 'done',
            'summary_note': '\n'.join(summary_lines),
        })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Xếp thời khóa biểu hoàn tất'),
                'message': _(
                    'Đã tạo %s buổi học (không xếp được: %s).',
                    len(created_schedules),
                    self.unscheduled_count,
                ),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.client',
                    'tag': 'tbu_scheduling.timetable_grid',
                    'name': _('Lưới thời khóa biểu'),
                    'params': {'semester_id': self.semester_id.id},
                    'context': {
                        'default_semester_id': self.semester_id.id,
                        'semester_id': self.semester_id.id,
                    },
                },
            },
        }

    def action_back_to_config(self):
        self.ensure_one()
        self._check_office_access()
        self.line_ids.unlink()
        self.write({
            'state': 'config',
            'summary_note': False,
        })
        return self._reopen_wizard()


class TbuAutoScheduleWizardLine(models.TransientModel):
    _name = 'tbu.auto.schedule.wizard.line'
    _description = 'Dòng đề xuất xếp thời khóa biểu tự động'
    _order = 'status asc, day_of_week asc, start_slot_id asc, section_id asc, id asc'

    wizard_id = fields.Many2one(
        'tbu.auto.schedule.wizard',
        string='Trình hướng dẫn',
        required=True,
        ondelete='cascade',
        index=True,
    )
    section_id = fields.Many2one(
        'tbu.class.section',
        string='Lớp học phần',
        required=True,
        ondelete='cascade',
        index=True,
    )
    course_code = fields.Char(
        string='Mã học phần',
        related='section_id.course_code',
        readonly=True,
    )
    section_code = fields.Char(
        string='Mã lớp',
        related='section_id.code',
        readonly=True,
    )
    lecturer_name = fields.Char(
        string='Giảng viên',
        readonly=True,
    )
    day_of_week = fields.Selection(
        WEEKDAYS,
        string='Thứ',
    )
    start_slot_id = fields.Many2one(
        'tbu.time.slot',
        string='Tiết bắt đầu',
        ondelete='set null',
    )
    end_slot_id = fields.Many2one(
        'tbu.time.slot',
        string='Tiết kết thúc',
        ondelete='set null',
    )
    room_id = fields.Many2one(
        'tbu.room',
        string='Phòng học',
        ondelete='set null',
    )
    start_date = fields.Date(string='Ngày bắt đầu')
    end_date = fields.Date(string='Ngày kết thúc')
    status = fields.Selection(
        [
            ('proposed', 'Đề xuất'),
            ('unscheduled', 'Không xếp được'),
        ],
        string='Trạng thái',
        required=True,
        default='proposed',
    )
    reason = fields.Char(
        string='Lý do',
        readonly=True,
    )
