from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HospitalMedicineDispensing(models.Model):
    _name = 'hospital.medicine.dispensing'
    _description = 'Hospital Medicine Dispensing'
    _inherit = ['mail.thread']
    _order = 'dispensing_date desc, id desc'

    name = fields.Char(
        string='Dispensing Reference', required=True, copy=False, readonly=True, default='New')
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, ondelete='restrict', index=True)
    prescription_id = fields.Many2one(
        'hospital.prescription', string='Prescription', ondelete='restrict',
        domain="[('patient_id', '=', patient_id), ('state', '=', 'confirmed')]")
    medicine_id = fields.Many2one(
        'hospital.medicine', string='Medicine', required=True, ondelete='restrict')
    quantity = fields.Float(string='Quantity', required=True, default=1.0)
    currency_id = fields.Many2one(related='medicine_id.currency_id')
    unit_price = fields.Monetary(related='medicine_id.unit_price', currency_field='currency_id')
    amount = fields.Monetary(compute='_compute_amount', store=True, currency_field='currency_id')
    stock_available = fields.Float(related='medicine_id.stock_qty', string='In Stock')
    dispensing_date = fields.Datetime(
        string='Dispensing Date', required=True, default=fields.Datetime.now)
    dispensed_by = fields.Many2one(
        'res.users', string='Dispensed By', default=lambda self: self.env.user)
    state = fields.Selection(
        [('draft', 'Draft'), ('dispensed', 'Dispensed'), ('cancelled', 'Cancelled')],
        string='Status', default='draft', required=True, tracking=True, index=True)

    @api.depends('quantity', 'unit_price')
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.quantity * rec.unit_price

    @api.constrains('quantity', 'patient_id', 'prescription_id', 'medicine_id', 'state')
    def _check_dispensing_details(self):
        for rec in self:
            if rec.quantity <= 0:
                raise ValidationError(self.env._('Medicine quantity must be greater than zero.'))
            presc = rec.prescription_id
            if not presc:
                continue
            if presc.patient_id != rec.patient_id:
                raise ValidationError(self.env._('Selected prescription does not belong to this patient.'))
            line = presc.medicine_line_ids.filtered(lambda l: l.medicine_id == rec.medicine_id)
            if not line:
                raise ValidationError(self.env._('Selected medicine is not included in this prescription.'))
            if rec.state == 'dispensed':
                done = presc.dispensing_ids.filtered(
                    lambda d: d.state == 'dispensed' and d.medicine_id == rec.medicine_id)
                if sum(done.mapped('quantity')) > line[0].quantity:
                    raise ValidationError(self.env._(
                        'You cannot dispense more %(med)s than prescribed (%(qty)s).',
                        med=rec.medicine_id.name, qty=line[0].quantity))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.medicine.dispensing') or 'New'
        return super().create(vals_list)

    def action_dispense(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(self.env._('Only draft dispensing records can be dispensed.'))
            if rec.prescription_id and rec.prescription_id.state != 'confirmed':
                raise UserError(self.env._('The prescription must be confirmed before dispensing.'))
            medicine = rec.medicine_id.sudo()
            if medicine.stock_qty < rec.quantity:
                raise UserError(self.env._(
                    'Not enough stock for %(med)s: %(have)s available, %(need)s requested.',
                    med=medicine.name, have=medicine.stock_qty, need=rec.quantity))
            medicine.stock_qty -= rec.quantity
            rec.write({'state': 'dispensed', 'dispensing_date': fields.Datetime.now(),
                       'dispensed_by': self.env.uid})

    def action_cancel(self):
        for rec in self:
            if rec.state == 'dispensed':
                rec.medicine_id.sudo().stock_qty += rec.quantity
        self.write({'state': 'cancelled'})

    def action_draft(self):
        for rec in self:
            if rec.state == 'dispensed':
                raise UserError(self.env._('Cancel a dispensed record instead of resetting it to draft.'))
        self.write({'state': 'draft'})
