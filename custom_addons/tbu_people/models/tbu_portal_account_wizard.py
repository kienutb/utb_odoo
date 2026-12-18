import secrets

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import email_normalize


def _escape_ilike(value):
    return value.replace('\\', '\\\\').replace('%', r'\%').replace('_', r'\_')


class TbuPortalAccountWizard(models.TransientModel):
    _name = 'tbu.portal.account.wizard'
    _description = 'Wizard Cấp tài khoản Portal (Sandbox)'

    target_type = fields.Selection([
        ('student', 'Sinh viên'),
        ('lecturer', 'Giảng viên'),
    ], string='Đối tượng', required=True, default='student')
    student_id = fields.Many2one(
        'tbu.student', string='Sinh viên', default=False,
        domain="[('user_id', '=', False), ('active', '=', True)]",
    )
    lecturer_id = fields.Many2one(
        'tbu.lecturer', string='Giảng viên', default=False,
        domain="[('user_id', '=', False), ('active', '=', True)]",
    )
    login = fields.Char('Tên đăng nhập Portal', required=True, trim=True)
    portal_email = fields.Char('Email tài khoản Portal', required=True, trim=True)
    sandbox_mode = fields.Boolean('Chế độ Sandbox (không gửi email SMTP)', default=True)
    initial_password = fields.Char('Mật khẩu tạm (Sandbox)', default=False)
    state = fields.Selection([
        ('draft', 'Chuẩn bị'),
        ('done', 'Đã cấp tài khoản'),
    ], string='Trạng thái', required=True, default='draft', readonly=True)
    created_user_id = fields.Many2one('res.users', string='Tài khoản vừa tạo', readonly=True, default=False)
    result_message = fields.Text('Kết quả', readonly=True)

    @staticmethod
    def _suggest_credentials(target_type, student, lecturer):
        if target_type == 'student' and student:
            school_email = (student.school_email or '').strip().lower()
            code = (student.student_code or '').strip().lower()
            return school_email or code, school_email or False
        if target_type == 'lecturer' and lecturer:
            work_email = (lecturer.work_email or '').strip().lower()
            code = (lecturer.lecturer_code or '').strip().lower()
            return work_email or code, work_email or False
        return False, False

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        target_type = defaults.get('target_type', 'student')
        student_id = defaults.get('student_id')
        lecturer_id = defaults.get('lecturer_id')

        active_model = self.env.context.get('active_model')
        active_id = self.env.context.get('active_id')
        if not student_id and active_model == 'tbu.student' and active_id:
            target_type = 'student'
            student_id = active_id
            defaults['target_type'] = target_type
            defaults['student_id'] = student_id
        elif not lecturer_id and active_model == 'tbu.lecturer' and active_id:
            target_type = 'lecturer'
            lecturer_id = active_id
            defaults['target_type'] = target_type
            defaults['lecturer_id'] = lecturer_id

        student = self.env['tbu.student'].browse(student_id) if student_id else self.env['tbu.student']
        lecturer = self.env['tbu.lecturer'].browse(lecturer_id) if lecturer_id else self.env['tbu.lecturer']
        login, portal_email = self._suggest_credentials(target_type, student, lecturer)
        if 'login' in fields_list and not defaults.get('login') and login:
            defaults['login'] = login
        if 'portal_email' in fields_list and not defaults.get('portal_email') and portal_email:
            defaults['portal_email'] = portal_email
        return defaults

    @api.onchange('target_type', 'student_id', 'lecturer_id')
    def _onchange_target(self):
        if self.target_type == 'student':
            self.lecturer_id = False
        elif self.target_type == 'lecturer':
            self.student_id = False
        login, portal_email = self._suggest_credentials(self.target_type, self.student_id, self.lecturer_id)
        if login:
            self.login = login
        if portal_email:
            self.portal_email = portal_email

    def action_provision_portal_account(self):
        """Provision a Portal user in sandbox or email mode with explicit permission checks before .sudo()."""
        self.ensure_one()
        self.check_access('write')
        if not self.env.su and not (
            self.env.user.has_group('tbu_base.group_tbu_academic_office')
            or self.env.user.has_group('tbu_base.group_tbu_sys_admin')
        ):
            raise AccessError(_('Chỉ Phòng Đào tạo hoặc Admin kỹ thuật được phép cấp tài khoản Portal.'))

        if self.state != 'draft':
            raise UserError(_('Wizard này đã hoàn tất cấp tài khoản.'))

        if self.target_type == 'student':
            target = self.student_id
            target_group = self.env.ref('tbu_base.group_tbu_student')
        elif self.target_type == 'lecturer':
            target = self.lecturer_id
            target_group = self.env.ref('tbu_base.group_tbu_lecturer')
        else:
            raise ValidationError(_('Loại đối tượng không hợp lệ.'))

        if not target:
            raise ValidationError(_('Vui lòng chọn hồ sơ Sinh viên hoặc Giảng viên cần cấp tài khoản.'))

        # Verify caller has write access on the target profile before any .sudo() on res.users.
        target.check_access('write')
        if not target.active:
            raise UserError(_('Không thể cấp tài khoản Portal cho hồ sơ đã lưu trữ.'))
        if target.user_id:
            raise UserError(_('Hồ sơ này đã được gắn tài khoản Portal.'))

        login = (self.login or '').strip().lower()
        portal_email = email_normalize(self.portal_email) or ''
        if not login:
            raise ValidationError(_('Tên đăng nhập Portal không được để trống.'))
        if not portal_email:
            raise ValidationError(_('Email tài khoản Portal không hợp lệ.'))

        ResUsers = self.env['res.users']
        existing_users = ResUsers.with_context(active_test=False).sudo().search([
            '|',
            ('login', '=ilike', _escape_ilike(login)),
            ('email', '=ilike', _escape_ilike(portal_email)),
        ])
        if existing_users:
            if any(not user.share for user in existing_users):
                raise UserError(_(
                    'Tên đăng nhập hoặc email đã thuộc về tài khoản nội bộ (Internal). '
                    'Không được phép ghi đè hoặc hạ cấp tài khoản nội bộ.'
                ))
            raise UserError(_('Tên đăng nhập hoặc email Portal đã tồn tại trên hệ thống.'))

        if self.target_type == 'student':
            partner = target.partner_id
            if not partner:
                partner = self.env['res.partner'].sudo().create({
                    'name': target.name,
                    'ref': target.student_code,
                    'is_company': False,
                    'active': True,
                })
                target.write({'partner_id': partner.id})
            if any(not u.share for u in partner.with_context(active_test=False).sudo().user_ids):
                raise UserError(_('Đối tác của sinh viên đang gắn tài khoản nội bộ (Internal).'))
            partner.sudo().write({'email': portal_email})
        else:
            # Always create a dedicated minimal partner for the lecturer's Portal account;
            # never reuse hr.employee.work_contact_id or an internal user's partner.
            partner = self.env['res.partner'].sudo().create({
                'name': target.name,
                'ref': target.lecturer_code,
                'email': portal_email,
                'is_company': False,
                'active': True,
            })

        company = partner.company_id or self.env.company
        user_values = {
            'name': target.name,
            'login': login,
            'email': portal_email,
            'partner_id': partner.id,
            'company_id': company.id,
            'company_ids': [Command.set([company.id])],
        }
        if self.sandbox_mode:
            # Pass temporary password at creation time so res.users.write({'password': ...})
            # does not trigger mail's _notify_security_setting_update email in sandbox mode.
            user_values['password'] = self.initial_password or secrets.token_urlsafe(12)

        # Technical .sudo() reason: base/security/ir.access.csv restricts res.users creation
        # to base.group_erp_manager, which must not be granted to Academic Office.
        user_sudo = ResUsers.with_context(
            no_reset_password=True,
            mail_create_nosubscribe=True,
            mail_notrack=True,
        ).sudo()._create_user_from_template(user_values)
        user_sudo.with_context(
            mail_create_nosubscribe=True,
            mail_notrack=True,
        ).write({
            'active': True,
            'group_ids': [Command.set([target_group.id])],
        })

        if self.sandbox_mode:
            message = _(
                'Đã cấp tài khoản Portal (Sandbox, không gửi email) cho %(name)s: login=%(login)s.',
                name=target.name,
                login=user_sudo.login,
            )
        else:
            user_sudo.partner_id.signup_prepare()
            user_sudo.with_context(create_user=1).action_reset_password()
            message = _(
                'Đã cấp tài khoản Portal và gửi email kích hoạt cho %(name)s: login=%(login)s.',
                name=target.name,
                login=user_sudo.login,
            )

        # Link user_id back to target profile using caller's permissions (no .sudo()).
        target.write({'user_id': user_sudo.id})
        self.write({
            'state': 'done',
            'created_user_id': user_sudo.id,
            'initial_password': False,
            'result_message': message,
        })
        return {
            'name': _('Cấp tài khoản Portal (Sandbox)'),
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
