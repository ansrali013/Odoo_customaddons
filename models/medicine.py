from odoo import api, fields, models


class HospitalMedicine(models.Model):
    _name = 'hospital.medicine'
    _description = 'Hospital Medicine'
    _inherit = ['mail.thread']
    _order = 'name'

    _medicine_code_unique = models.Constraint('unique(medicine_code)', 'Medicine Code must be unique.')
    _stock_non_negative = models.Constraint('CHECK(stock_qty >= 0)', 'Medicine stock cannot be negative.')
    _price_non_negative = models.Constraint('CHECK(unit_price >= 0)', 'Unit price cannot be negative.')

    name = fields.Char(string='Medicine Name', required=True)
    medicine_code = fields.Char(string='Medicine Code', copy=False, readonly=True, default='New')
    manufacturer = fields.Char()
    medicine_type = fields.Selection(
        [('tablet', 'Tablet'), ('capsule', 'Capsule'), ('syrup', 'Syrup'),
         ('injection', 'Injection'), ('cream', 'Cream'), ('other', 'Other')],
        string='Medicine Type', default='tablet')
    description = fields.Text()
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id, required=True)
    unit_price = fields.Monetary(string='Unit Price', currency_field='currency_id')
    stock_qty = fields.Float(string='In Stock', digits=(16, 2), tracking=True)
    reorder_level = fields.Float(string='Reorder Level', default=10.0)
    is_low_stock = fields.Boolean(compute='_compute_is_low_stock', store=True, string='Low Stock')
    active = fields.Boolean(default=True)

    @api.depends('stock_qty', 'reorder_level')
    def _compute_is_low_stock(self):
        for rec in self:
            rec.is_low_stock = rec.stock_qty <= rec.reorder_level

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('medicine_code') or vals['medicine_code'] == 'New':
                vals['medicine_code'] = self.env['ir.sequence'].next_by_code('hospital.medicine') or 'New'
        return super().create(vals_list)

    def action_receive_stock(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Receive Stock'),
            'res_model': 'hospital.medicine.stock.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_medicine_id': self.id},
        }
