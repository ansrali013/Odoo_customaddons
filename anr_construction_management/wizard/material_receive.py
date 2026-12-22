from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MaterialReceive(models.TransientModel):
    _name = 'anr.construction.material.receive'
    _description = 'Register Material Receipt'

    material_id = fields.Many2one(
        'anr.construction.material',
        string='Material',
        required=True,
        readonly=True
    )

    quantity_pending = fields.Float(
        string='Pending Quantity',
        related='material_id.quantity_pending'
    )

    quantity = fields.Float(
        string='Quantity Received',
        required=True
    )

    receipt_date = fields.Date(
        string='Receipt Date',
        required=True,
        default=fields.Date.context_today
    )

    note = fields.Char(string='Note')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        material = self.env['anr.construction.material'].browse(values.get('material_id'))
        if material.exists() and 'quantity' in fields_list:
            values['quantity'] = material.quantity_pending
        return values

    def action_confirm(self):
        self.ensure_one()
        material = self.material_id

        if material.state not in ('requested', 'partially_received'):
            raise UserError(_('This material can no longer receive deliveries.'))
        if self.quantity <= 0:
            raise UserError(_('The quantity received must be greater than zero.'))
        if self.quantity > material.quantity_pending:
            raise UserError(
                _('Only %.2f is still pending for this material.', material.quantity_pending)
            )

        material._apply_receipt(self.quantity, self.receipt_date, self.note)
        return {'type': 'ir.actions.act_window_close'}
