from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HospitalAdmission(models.Model):
    _name = 'hospital.admission'
    _description = 'Hospital Patient Admission'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'admission_date desc'

    name = fields.Char(
        string='Admission Reference', required=True, copy=False, readonly=True, default='New')
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, ondelete='restrict',
        tracking=True, index=True)
    doctor_id = fields.Many2one(
        'hospital.doctor', string='Admitting Doctor', required=True, tracking=True,
        default=lambda self: self.env['hospital.doctor']._current_doctor())
    ward_id = fields.Many2one(
        'hospital.ward', string='Ward', required=True, tracking=True)
    bed_id = fields.Many2one(
        'hospital.bed', string='Bed', required=True, ondelete='restrict', tracking=True,
        domain="[('ward_id', '=', ward_id), ('state', '=', 'available')]")
    emergency_id = fields.Many2one('hospital.emergency', string='From Emergency', copy=False)
    admission_date = fields.Datetime(
        string='Admission Date', required=True, default=fields.Datetime.now)
    discharge_date = fields.Datetime(string='Discharge Date', copy=False)
    length_of_stay = fields.Float(
        string='Stay (days)', compute='_compute_length_of_stay', digits=(16, 1))
    reason = fields.Text(string='Admission Reason')
    discharge_notes = fields.Text(string='Discharge Summary')
    state = fields.Selection(
        [('draft', 'Draft'), ('admitted', 'Admitted'), ('discharged', 'Discharged'),
         ('cancelled', 'Cancelled')],
        string='Status', default='draft', required=True, tracking=True, index=True)
    nurse_assignment_ids = fields.One2many('hospital.nurse.assignment', 'admission_id')
    bill_ids = fields.One2many('hospital.bill', 'admission_id')

    @api.depends('admission_date', 'discharge_date', 'state')
    def _compute_length_of_stay(self):
        now = fields.Datetime.now()
        for rec in self:
            if not rec.admission_date:
                rec.length_of_stay = 0.0
                continue
            end = rec.discharge_date or (now if rec.state == 'admitted' else rec.admission_date)
            rec.length_of_stay = max((end - rec.admission_date).total_seconds() / 86400.0, 0.0)

    @api.onchange('ward_id')
    def _onchange_ward_id(self):
        if self.bed_id and self.bed_id.ward_id != self.ward_id:
            self.bed_id = False

    @api.constrains('bed_id', 'ward_id', 'state', 'patient_id', 'admission_date', 'discharge_date')
    def _check_admission(self):
        for rec in self:
            if rec.bed_id.ward_id != rec.ward_id:
                raise ValidationError(self.env._('Selected bed does not belong to the selected ward.'))
            if rec.discharge_date and rec.discharge_date < rec.admission_date:
                raise ValidationError(self.env._('Discharge date cannot be before the admission date.'))
            if rec.state != 'admitted':
                continue
            if rec.bed_id.state == 'maintenance':
                raise ValidationError(self.env._('This bed is under maintenance and cannot be assigned.'))
            others = self.sudo().search([('id', '!=', rec.id), ('state', '=', 'admitted')])
            if others.filtered(lambda a: a.bed_id == rec.bed_id):
                raise ValidationError(self.env._('This bed is already assigned to another admitted patient.'))
            if others.filtered(lambda a: a.patient_id == rec.patient_id):
                raise ValidationError(self.env._(
                    '%s is already admitted. Discharge the current admission first.',
                    rec.patient_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.admission') or 'New'
        records = super().create(vals_list)
        records._sync_beds()
        records._sync_emergency()
        return records

    def write(self, vals):
        old_beds = self.bed_id
        result = super().write(vals)
        if 'state' in vals or 'bed_id' in vals:
            (old_beds | self.bed_id)._sync_from_admissions()
        if 'state' in vals:
            self._sync_emergency()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_except_admitted(self):
        if any(rec.state == 'admitted' for rec in self):
            raise UserError(self.env._('You cannot delete an admitted patient. Discharge or cancel the admission first.'))

    def unlink(self):
        beds = self.bed_id
        result = super().unlink()
        beds._sync_from_admissions()
        return result

    def _sync_beds(self):
        self.bed_id._sync_from_admissions()

    def _sync_emergency(self):
        for rec in self.filtered(lambda a: a.emergency_id and a.state == 'admitted'):
            rec.emergency_id.sudo().write({'state': 'admitted'})

    # Workflow ----------------------------------------------------------------
    def action_admit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(self.env._('Only draft admissions can be admitted.'))
        self.write({'state': 'admitted'})

    def action_discharge(self):
        for rec in self:
            if rec.state != 'admitted':
                raise UserError(self.env._('Only admitted patients can be discharged.'))
        self.write({'state': 'discharged', 'discharge_date': fields.Datetime.now()})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_draft(self):
        self.write({'state': 'draft'})

    def action_create_bill(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Bill'),
            'res_model': 'hospital.bill',
            'view_mode': 'form',
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_admission_id': self.id,
            },
        }


class HospitalBedSync(models.Model):
    _inherit = 'hospital.bed'

    def _sync_from_admissions(self):
        """Keep bed status in line with admissions. Runs as superuser so that
        receptionists and doctors can admit patients without bed write access."""
        for bed in self.sudo().exists():
            busy = self.env['hospital.admission'].sudo().search_count(
                [('bed_id', '=', bed.id), ('state', '=', 'admitted')])
            if busy and bed.state != 'occupied':
                bed.state = 'occupied'
            elif not busy and bed.state == 'occupied':
                bed.state = 'available'
