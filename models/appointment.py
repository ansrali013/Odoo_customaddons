from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HospitalAppointment(models.Model):
    _name = 'hospital.appointment'
    _description = 'Hospital Appointment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'appointment_date desc'

    name = fields.Char(
        string='Appointment Reference', required=True, copy=False, readonly=True, default='New')
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, tracking=True, index=True)
    doctor_id = fields.Many2one(
        'hospital.doctor', string='Doctor', required=True, tracking=True, index=True,
        default=lambda self: self.env['hospital.doctor']._current_doctor())
    department_id = fields.Many2one(
        'hospital.department', string='Department', required=True,
        compute='_compute_department_id', store=True, readonly=False, precompute=True)
    appointment_date = fields.Datetime(
        string='Appointment Date', required=True, tracking=True,
        default=fields.Datetime.now, index=True)
    duration = fields.Float(string='Duration (hours)', default=0.5)
    appointment_end = fields.Datetime(compute='_compute_end', store=True)
    reason = fields.Text(string='Appointment Reason')
    notes = fields.Text(string='Consultation Notes')
    state = fields.Selection(
        [('draft', 'Draft'), ('confirmed', 'Confirmed'), ('in_progress', 'In Progress'),
         ('done', 'Done'), ('cancelled', 'Cancelled')],
        string='Status', default='draft', required=True, tracking=True, index=True)
    prescription_ids = fields.One2many('hospital.prescription', 'appointment_id')
    prescription_count = fields.Integer(compute='_compute_prescription_count')

    @api.depends('doctor_id')
    def _compute_department_id(self):
        for rec in self:
            if rec.doctor_id:
                rec.department_id = rec.doctor_id.department_id

    @api.depends('appointment_date', 'duration')
    def _compute_end(self):
        for rec in self:
            rec.appointment_end = (
                rec.appointment_date + timedelta(hours=rec.duration or 0.5)
                if rec.appointment_date else False)

    @api.depends('prescription_ids')
    def _compute_prescription_count(self):
        for rec in self:
            rec.prescription_count = len(rec.prescription_ids)

    @api.constrains('doctor_id', 'appointment_date', 'duration', 'state')
    def _check_doctor_availability(self):
        for rec in self:
            if rec.state == 'cancelled' or not rec.appointment_date:
                continue
            if rec.duration <= 0:
                raise ValidationError(self.env._('Duration must be greater than zero.'))
            clash = self.sudo().search_count([
                ('id', '!=', rec.id),
                ('doctor_id', '=', rec.doctor_id.id),
                ('state', 'not in', ('cancelled', 'done')),
                ('appointment_date', '<', rec.appointment_end),
                ('appointment_end', '>', rec.appointment_date),
            ])
            if clash and rec.state != 'done':
                raise ValidationError(self.env._(
                    '%(doctor)s already has an appointment overlapping this time slot.',
                    doctor=rec.doctor_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.appointment') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_draft(self):
        self.write({'state': 'draft'})

    def action_new_prescription(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Prescription'),
            'res_model': 'hospital.prescription',
            'view_mode': 'form',
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_doctor_id': self.doctor_id.id,
                'default_appointment_id': self.id,
            },
        }

    def action_view_prescriptions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Prescriptions'),
            'res_model': 'hospital.prescription',
            'view_mode': 'list,form',
            'domain': [('appointment_id', '=', self.id)],
        }
