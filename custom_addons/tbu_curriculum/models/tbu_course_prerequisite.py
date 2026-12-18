from collections import defaultdict, deque

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .tbu_course import CONDITION_TYPES, DEPENDENCY_TYPES


class TbuCoursePrerequisite(models.Model):
    _name = 'tbu.course.prerequisite'
    _description = 'Điều kiện học phần'
    _rec_name = 'display_name'
    _order = 'course_id asc, relation_type asc, required_course_id asc, id asc'

    course_id = fields.Many2one('tbu.course', string='Học phần', required=True, index=True, ondelete='restrict')
    required_course_id = fields.Many2one(
        'tbu.course', string='Học phần điều kiện', required=True, index=True, ondelete='restrict',
        domain="[('id', '!=', course_id)]",
    )
    relation_type = fields.Selection(
        CONDITION_TYPES, 'Loại điều kiện', required=True, default='prerequisite', index=True,
    )
    min_grade_note = fields.Char('Mức đạt yêu cầu', trim=True)
    rule_param_code = fields.Char('Mã tham số quy chế', trim=True)
    active = fields.Boolean('Hiệu lực', default=True, index=True)

    _self_reference_check = models.Constraint(
        'CHECK (course_id <> required_course_id)', 'Học phần không thể tự tham chiếu chính mình làm điều kiện.',
    )
    _pair_active_uniq = models.UniqueIndex(
        '(course_id, required_course_id) WHERE active IS TRUE',
        'Quan hệ điều kiện giữa hai học phần này đã tồn tại.',
    )

    @api.depends('course_id.code', 'required_course_id.code', 'relation_type')
    def _compute_display_name(self):
        labels = dict(self._fields['relation_type']._description_selection(self.env))
        for rule in self:
            left = rule.course_id.code or ''
            right = rule.required_course_id.code or ''
            rule.display_name = f'[{left}] <- [{labels.get(rule.relation_type, "")}] [{right}]'

    @api.constrains('course_id', 'required_course_id', 'relation_type', 'active')
    def _check_dependency_graph(self):
        for rule in self:
            if rule.course_id == rule.required_course_id:
                raise ValidationError(_('Học phần không thể tự tham chiếu chính mình làm điều kiện.'))
        changed_edges = self.filtered(lambda rule: rule.active and rule.relation_type in DEPENDENCY_TYPES)
        if not changed_edges:
            return

        graph = defaultdict(list)
        active_edges = self.search_fetch(
            [('active', '=', True), ('relation_type', 'in', DEPENDENCY_TYPES)],
            ['course_id', 'required_course_id'],
        )
        for edge in active_edges:
            graph[edge.course_id.id].append(edge.required_course_id.id)

        for edge in changed_edges:
            source, target = edge.required_course_id.id, edge.course_id.id
            parents = {source: None}
            queue = deque([source])
            while queue and target not in parents:
                current = queue.popleft()
                for neighbor in graph[current]:
                    if neighbor not in parents:
                        parents[neighbor] = current
                        queue.append(neighbor)
            if target in parents:
                path = [target]
                node = target
                while node != source:
                    node = parents[node]
                    path.append(node)
                cycle = [target, *reversed(path)]
                courses = self.env['tbu.course'].browse(list(dict.fromkeys(cycle)))
                code_by_id = {course.id: course.code for course in courses}
                codes = [code_by_id[course_id] for course_id in cycle]
                raise ValidationError(_('Phát hiện chu trình điều kiện học phần (tiên quyết/học trước): %s',
                                        ' → '.join(codes)))
