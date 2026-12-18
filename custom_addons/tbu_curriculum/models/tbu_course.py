from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.orm.domains import Domain


CONDITION_TYPES = [
    ('prerequisite', 'Tiên quyết'), ('previous', 'Học trước'), ('corequisite', 'Song hành'),
]
DEPENDENCY_TYPES = ('prerequisite', 'previous')


class TbuCourse(models.Model):
    _name = 'tbu.course'
    _inherit = 'tbu.catalog.entry'
    _description = 'Học phần'
    _rec_names_search = ['code', 'name', 'english_name']

    english_name = fields.Char('Tên tiếng Anh', trim=True)
    faculty_id = fields.Many2one('tbu.faculty', string='Khoa', required=True, index=True, ondelete='restrict')
    department_id = fields.Many2one(
        'tbu.department', string='Bộ môn', index=True, ondelete='restrict',
        domain="[('faculty_id', '=', faculty_id)]",
    )
    credits = fields.Float('Tín chỉ', required=True, digits=(5, 2), default=0.0)
    theory_hours = fields.Integer('Tiết lý thuyết', required=True, default=0)
    practice_hours = fields.Integer('Tiết thực hành', required=True, default=0)
    lab_hours = fields.Integer('Tiết thí nghiệm / thảo luận', required=True, default=0)
    total_hours = fields.Integer('Tổng số tiết', compute='_compute_total_hours', store=True)
    is_shared = fields.Boolean('Dùng chung toàn trường', index=True)
    description = fields.Text('Mô tả')
    prerequisite_ids = fields.One2many('tbu.course.prerequisite', 'course_id', string='Điều kiện học phần')
    required_for_ids = fields.One2many('tbu.course.prerequisite', 'required_course_id', string='Điều kiện cho')
    equivalence_ids = fields.One2many('tbu.course.equivalence', 'course_id', string='Học phần tương đương')
    equivalent_to_ids = fields.One2many('tbu.course.equivalence', 'equivalent_course_id', string='Thay thế cho')
    curriculum_line_ids = fields.One2many('tbu.curriculum.line', 'course_id', string='Dòng chương trình')

    _credits_positive = models.Constraint('CHECK (credits > 0)', 'Số tín chỉ của học phần phải lớn hơn 0.')
    _hours_non_negative = models.Constraint(
        'CHECK (theory_hours >= 0 AND practice_hours >= 0 AND lab_hours >= 0)',
        'Số tiết học phần không được âm.',
    )

    def _has_field_access(self, field, operation):
        if operation == 'write' and field.name == 'total_hours':
            return False
        return super()._has_field_access(field, operation)

    @api.depends('theory_hours', 'practice_hours', 'lab_hours')
    def _compute_total_hours(self):
        for course in self:
            course.total_hours = course.theory_hours + course.practice_hours + course.lab_hours

    @api.constrains('faculty_id', 'department_id')
    def _check_department_faculty(self):
        for course in self:
            if course.department_id and course.department_id.faculty_id != course.faculty_id:
                raise ValidationError(_('Bộ môn của Học phần phải trực thuộc cùng Khoa.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_referenced(self):
        records = self.with_context(active_test=False)
        if (records.curriculum_line_ids or records.prerequisite_ids or records.required_for_ids
                or records.equivalence_ids or records.equivalent_to_ids):
            raise UserError(_('Học phần đang được tham chiếu. Hãy lưu trữ thay vì xóa.'))

    def get_course_conditions(self, relation_types=None):
        self.ensure_one()
        self.check_access('read')
        domain = [('course_id', '=', self.id), ('active', '=', True)]
        if relation_types is not None:
            domain.append(('relation_type', 'in', relation_types))
        result = {kind: [] for kind, _label in CONDITION_TYPES}
        rules = self.env['tbu.course.prerequisite'].search(domain)
        for rule in rules:
            required = rule.required_course_id
            result[rule.relation_type].append({
                'rule_id': rule.id,
                'required_course_id': required.id,
                'required_course_code': required.code,
                'required_course_name': required.name,
                'min_grade_note': rule.min_grade_note,
                'rule_param_code': rule.rule_param_code,
            })
        return result

    def get_equivalent_courses(self, target_date=None):
        self.ensure_one()
        self.check_access('read')
        check_date = fields.Date.to_date(target_date) if target_date else fields.Date.context_today(self)
        forward = Domain('course_id', '=', self.id)
        reverse = Domain('equivalent_course_id', '=', self.id) & Domain('bidirectional', '=', True)
        effective = (
            Domain('active', '=', True)
            & (Domain('effective_from', '=', False) | Domain('effective_from', '<=', check_date))
            & (Domain('effective_to', '=', False) | Domain('effective_to', '>=', check_date))
        )
        rules = self.env['tbu.course.equivalence'].search((forward | reverse) & effective)
        candidates = (rules.course_id | rules.equivalent_course_id) - self
        return self.search([('id', 'in', candidates.ids), ('active', '=', True)])

    def get_prerequisite_closure(self, relation_types=DEPENDENCY_TYPES):
        self.ensure_one()
        self.check_access('read')
        rules = self.env['tbu.course.prerequisite']
        frontier = self
        visited = self
        while frontier:
            edges = rules.search([
                ('course_id', 'in', frontier.ids), ('active', '=', True), ('relation_type', 'in', relation_types),
            ])
            frontier = edges.required_course_id - visited
            visited |= frontier
        return visited - self
