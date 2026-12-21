from odoo import fields, models
from odoo.exceptions import UserError


class HospitalMedicineStockWizard(models.TransientModel):
    _name = 'hospital.medicine.stock.wizard'
    _description = 'Receive Medicine Stock'

    medicine_id = fields.Many2one('hospital.medicine', string='Medicine', required=True)
    quantity = fields.Float(string='Quantity Received', required=True, default=1.0)
    note = fields.Char(string='Reference / Supplier')

    def action_confirm(self):
        self.ensure_one()
        if self.quantity <= 0:
            raise UserError(self.env._('Quantity must be greater than zero.'))
        medicine = self.medicine_id
        medicine.stock_qty += self.quantity
        medicine.message_post(body=self.env._(
            'Received %(qty)s units. %(note)s', qty=self.quantity, note=self.note or ''))
        return {'type': 'ir.actions.act_window_close'}
