from werkzeug.exceptions import Forbidden

from odoo import http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.http import request


class TbuPortalController(CustomerPortal):

    def _is_tbu_portal_student(self):
        user = request.env.user
        return bool(
            not user._is_public()
            and user.share
            and user.has_group('tbu_base.group_tbu_student')
            and not user.has_group('tbu_base.group_tbu_lecturer')
        )

    def _is_tbu_portal_lecturer(self):
        user = request.env.user
        return bool(
            not user._is_public()
            and user.share
            and user.has_group('tbu_base.group_tbu_lecturer')
            and not user.has_group('tbu_base.group_tbu_student')
        )

    def _require_tbu_student(self, student_id=None):
        if not self._is_tbu_portal_student():
            raise Forbidden()
        # Odoo returns env.user in superuser mode. Run the lookup in the request environment.
        student = request.env.user.with_env(request.env)._get_tbu_student()
        if not student or (student_id is not None and student.id != student_id):
            raise Forbidden()
        return student

    def _require_tbu_lecturer(self, lecturer_id=None):
        if not self._is_tbu_portal_lecturer():
            raise Forbidden()
        lecturer = request.env.user.with_env(request.env)._get_tbu_lecturer()
        if not lecturer or (lecturer_id is not None and lecturer.id != lecturer_id):
            raise Forbidden()
        return lecturer

    @staticmethod
    def _mask_national_id(national_id):
        value = (national_id or '').strip()
        return '*' * (len(value) - 4) + value[-4:] if len(value) >= 4 else ''

    def _prepare_tbu_student_portal_values(
        self, student, page_name='tbu_student_dashboard', active_nav='overview', **kw,
    ):
        values = self._prepare_portal_layout_values()
        values.update(
            page_name=page_name,
            tbu_role='student',
            tbu_portal_active_nav=active_nav,
            student=student,
            masked_national_id=self._mask_national_id(student.national_id),
            tbu_portal_home_url='/my/tbu/student',
        )
        return values

    def _prepare_tbu_lecturer_portal_values(
        self, lecturer, page_name='tbu_lecturer_dashboard', active_nav='overview', **kw,
    ):
        values = self._prepare_portal_layout_values()
        values.update(
            page_name=page_name,
            tbu_role='lecturer',
            tbu_portal_active_nav=active_nav,
            lecturer=lecturer,
            masked_national_id=self._mask_national_id(lecturer.national_id),
            tbu_portal_home_url='/my/tbu/lecturer',
        )
        return values

    @http.route('/my/tbu', type='http', auth='user', methods=['GET'], website=True, readonly=True)
    def tbu_portal_index(self, **kw):
        if self._is_tbu_portal_student():
            self._require_tbu_student()
            return request.redirect('/my/tbu/student')
        if self._is_tbu_portal_lecturer():
            self._require_tbu_lecturer()
            return request.redirect('/my/tbu/lecturer')
        raise Forbidden()

    @http.route('/my/tbu/student', type='http', auth='user', methods=['GET'], website=True, readonly=True)
    def tbu_student_dashboard(self, **kw):
        return self._render_tbu_student(self._require_tbu_student())

    @http.route('/my/tbu/student/<int:student_id>', type='http', auth='user',
                methods=['GET'], website=True, readonly=True)
    def tbu_student_detail_guard(self, student_id, **kw):
        return self._render_tbu_student(self._require_tbu_student(student_id))

    def _render_tbu_student(self, student):
        return request.render(
            'tbu_portal.portal_tbu_student_dashboard', self._prepare_tbu_student_portal_values(student),
        )

    @http.route('/my/tbu/lecturer', type='http', auth='user', methods=['GET'], website=True, readonly=True)
    def tbu_lecturer_dashboard(self, **kw):
        return self._render_tbu_lecturer(self._require_tbu_lecturer())

    @http.route('/my/tbu/lecturer/<int:lecturer_id>', type='http', auth='user',
                methods=['GET'], website=True, readonly=True)
    def tbu_lecturer_detail_guard(self, lecturer_id, **kw):
        return self._render_tbu_lecturer(self._require_tbu_lecturer(lecturer_id))

    def _render_tbu_lecturer(self, lecturer):
        return request.render(
            'tbu_portal.portal_tbu_lecturer_dashboard', self._prepare_tbu_lecturer_portal_values(lecturer),
        )
