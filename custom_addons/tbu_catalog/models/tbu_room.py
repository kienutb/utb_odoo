from odoo import fields, models


class TbuRoom(models.Model):
    _name = 'tbu.room'
    _inherit = 'tbu.catalog.entry'
    _description = 'Phòng học'
    _order = 'building asc, code asc, id asc'

    building = fields.Char('Tòa nhà / Cơ sở', index=True)
    floor = fields.Integer('Tầng', default=1)
    capacity = fields.Integer('Sức chứa', required=True, default=40)
    room_type = fields.Selection([
        ('lecture', 'Giảng đường lý thuyết'), ('lab', 'Phòng thực hành / Máy tính'),
        ('hall', 'Hội trường'), ('online', 'Phòng trực tuyến'),
    ], 'Loại phòng', required=True, default='lecture', index=True)
    equipment_note = fields.Text('Trang thiết bị')

    _capacity_positive = models.Constraint('CHECK (capacity > 0)', 'Sức chứa phòng học phải lớn hơn 0.')
