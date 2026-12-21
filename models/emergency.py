from odoo import api, fields, models
from odoo.exceptions import UserError


class HospitalEmergency(models.Model):
    _name = 'hospital.emergency'
    _description = 'Hospital Emergency Case'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'arrival_date desc'

    name = fields.Char(
        string='Emergency Reference', required=True, copy=False, readonly=True, default='New')
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', ondelete='restrict', tracking=True, index=True)
    patient_name = fields.Char(
        string='Patient Name', required=True,
        compute='_compute_patient_name', store=True, readonly=False, precompute=True)
    contact_phone = fields.Char(string='Contact Phone')
    doctor_id = fields.Many2one('hospital.doctor', string='Assigned Doctor', tracking=True)
    arrival_date = fields.Datetime(string='Arrival Date', required=True, default=fields.Datetime.now)
    priority = fields.Selection(
        [('low', 'Low'), ('medium', 'Medium'), ('high', 'High'), ('critical', 'Critical')],
        string='Priority', default='medium', required=True, tracking=True)
    symptoms = fields.Text()
    state = fields.Selection(
        [('waiting', 'Waiting'), ('in_treatment', 'In Treatment'), ('admitted', 'Admitted'),
         ('discharged', 'Discharged'), ('cancelled', 'Cancelled')],
        string='Status', default='waiting', required=True, tracking=True, index=True)
    admission_ids = fields.One2many('hospital.admission', 'emergency_id')
    color = fields.Integer(compute='_compute_color')

    @api.depends('patient_id')
    def _compute_patient_name(self):
        for rec in self:
            if rec.patient_id:
                rec.patient_name = rec.patient_id.name

    @api.depends('priority')
    def _compute_color(self):
        mapping = {'low': 10, 'medium': 4, 'high': 2, 'critical': 1}
        for rec in self:
            rec.color = mapping.get(rec.priority, 0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.emergency') or 'New'
        return super().create(vals_list)

    def action_start_treatment(self):
        self.write({'state': 'in_treatment'})

    def action_discharge(self):
        self.write({'state': 'discharged'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'waiting'})

    def action_admit(self):
        self.ensure_one()
        if not self.patient_id:
            raise UserError(self.env._(
                'Link a registered patient to this emergency case before admitting to a ward.'))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Admit Patient'),
            'res_model': 'hospital.admission',
            'view_mode': 'form',
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_doctor_id': self.doctor_id.id,
                'default_reason': self.symptoms,
                'default_emergency_id': self.id,
            },
        }
