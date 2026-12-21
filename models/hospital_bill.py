from odoo import api, fields, models
from odoo.exceptions import UserError


class HospitalBill(models.Model):
    _name = 'hospital.bill'
    _description = 'Hospital Bill'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'bill_date desc, id desc'

    _amount_non_negative = models.Constraint('CHECK(amount >= 0)', 'Bill amount cannot be negative.')

    name = fields.Char(
        string='Bill Reference', required=True, copy=False, readonly=True, default='New')
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, ondelete='restrict',
        tracking=True, index=True)
    admission_id = fields.Many2one(
        'hospital.admission', string='Admission', domain="[('patient_id', '=', patient_id)]")
    appointment_id = fields.Many2one(
        'hospital.appointment', string='Appointment', domain="[('patient_id', '=', patient_id)]")
    bill_date = fields.Date(string='Bill Date', required=True, default=fields.Date.context_today)
    description = fields.Text()
    line_ids = fields.One2many('hospital.bill.line', 'bill_id', string='Charges', copy=True)
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True,
        default=lambda self: self.env.company.currency_id)
    amount = fields.Monetary(
        string='Total Amount', currency_field='currency_id', compute='_compute_amount', store=True)
    payment_method = fields.Selection(
        [('cash', 'Cash'), ('card', 'Card'), ('bank', 'Bank Transfer'), ('insurance', 'Insurance')])
    paid_date = fields.Date(readonly=True, copy=False)
    state = fields.Selection(
        [('draft', 'Draft'), ('confirmed', 'Confirmed'), ('paid', 'Paid'), ('cancelled', 'Cancelled')],
        string='Status', default='draft', required=True, tracking=True, index=True)

    @api.depends('line_ids.subtotal')
    def _compute_amount(self):
        for rec in self:
            rec.amount = sum(rec.line_ids.mapped('subtotal'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.bill') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if not rec.line_ids:
                raise UserError(self.env._('Add at least one charge before confirming the bill.'))
        self.write({'state': 'confirmed'})

    def action_pay(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError(self.env._('Only confirmed bills can be marked as paid.'))
            if not rec.payment_method:
                raise UserError(self.env._('Select a payment method first.'))
        self.write({'state': 'paid', 'paid_date': fields.Date.context_today(self)})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_draft(self):
        self.write({'state': 'draft', 'paid_date': False})


class HospitalBillLine(models.Model):
    _name = 'hospital.bill.line'
    _description = 'Hospital Bill Charge'

    bill_id = fields.Many2one('hospital.bill', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='bill_id.currency_id')
    description = fields.Char(required=True)
    quantity = fields.Float(default=1.0, required=True)
    unit_price = fields.Monetary(currency_field='currency_id')
    subtotal = fields.Monetary(compute='_compute_subtotal', store=True, currency_field='currency_id')

    @api.depends('quantity', 'unit_price')
    def _compute_subtotal(self):
        for rec in self:
            rec.subtotal = rec.quantity * rec.unit_price
