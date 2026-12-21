from odoo import api, fields, models
from odoo.exceptions import UserError


class HospitalPrescription(models.Model):
    _name = 'hospital.prescription'
    _description = 'Hospital Prescription'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'prescription_date desc, id desc'

    name = fields.Char(
        string='Prescription Reference', required=True, copy=False, readonly=True, default='New')
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, ondelete='restrict',
        tracking=True, index=True)
    doctor_id = fields.Many2one(
        'hospital.doctor', string='Doctor', required=True, tracking=True,
        default=lambda self: self.env['hospital.doctor']._current_doctor())
    appointment_id = fields.Many2one(
        'hospital.appointment', string='Appointment', domain="[('patient_id', '=', patient_id)]")
    prescription_date = fields.Date(
        string='Prescription Date', required=True, default=fields.Date.context_today)
    diagnosis = fields.Text()
    notes = fields.Text(string='Doctor Notes')
    medicine_line_ids = fields.One2many(
        'hospital.prescription.line', 'prescription_id', string='Medicines', copy=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('confirmed', 'Confirmed'), ('cancelled', 'Cancelled')],
        string='Status', default='draft', required=True, tracking=True, index=True)
    dispensing_ids = fields.One2many('hospital.medicine.dispensing', 'prescription_id')
    dispensing_count = fields.Integer(compute='_compute_dispensing_count')

    @api.depends('dispensing_ids')
    def _compute_dispensing_count(self):
        for rec in self:
            rec.dispensing_count = len(rec.dispensing_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.prescription') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if not rec.medicine_line_ids:
                raise UserError(self.env._('Add at least one medicine before confirming.'))
        self.write({'state': 'confirmed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_draft(self):
        self.write({'state': 'draft'})

    def action_dispense(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Dispense Medicines'),
            'res_model': 'hospital.medicine.dispensing',
            'view_mode': 'form',
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_prescription_id': self.id,
            },
        }

    def action_view_dispensing(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Dispensing'),
            'res_model': 'hospital.medicine.dispensing',
            'view_mode': 'list,form',
            'domain': [('prescription_id', '=', self.id)],
        }
