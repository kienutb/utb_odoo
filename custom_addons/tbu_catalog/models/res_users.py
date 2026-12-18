from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    tbu_faculty_ids = fields.Many2many(
        'tbu.faculty', 'tbu_faculty_res_users_rel', 'user_id', 'faculty_id',
        string='Khoa phụ trách', context={'active_test': False}, copy=False,
    )

    @api.model
    def _get_invalidation_fields(self):
        return super()._get_invalidation_fields() | {'tbu_faculty_ids'}

    def write(self, vals):
        if 'tbu_faculty_ids' not in vals:
            return super().write(vals)
        self.env.transaction.invalidate_access_cache()
        result = super().write(vals)
        self.env.transaction.invalidate_access_cache()
        return result
