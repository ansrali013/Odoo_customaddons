from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HospitalPatient(models.Model):
    _name = 'hospital.patient'
    _description = 'Hospital Patient'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    _patient_code_unique = models.Constraint('unique(patient_code)', 'Patient ID must be unique.')

    name = fields.Char(string='Patient Name', required=True, tracking=True)
    patient_code = fields.Char(
        string='Patient ID', required=True, copy=False, index=True, readonly=True, default='New')
    image = fields.Image(string='Photo', max_width=256, max_height=256)
    date_of_birth = fields.Date(string='Date of Birth', tracking=True)
    age = fields.Integer(compute='_compute_age')
    gender = fields.Selection(
        [('male', 'Male'), ('female', 'Female'), ('other', 'Other')], tracking=True)
    blood_group = fields.Selection(
        [('a+', 'A+'), ('a-', 'A-'), ('b+', 'B+'), ('b-', 'B-'),
         ('ab+', 'AB+'), ('ab-', 'AB-'), ('o+', 'O+'), ('o-', 'O-')])
    phone = fields.Char()
    email = fields.Char()
    address = fields.Text()
    emergency_contact = fields.Char(string='Emergency Contact')
    emergency_phone = fields.Char(string='Emergency Contact Phone')
    active = fields.Boolean(default=True)

    appointment_ids = fields.One2many('hospital.appointment', 'patient_id', string='Appointments')
    admission_ids = fields.One2many('hospital.admission', 'patient_id', string='Admissions')
    prescription_ids = fields.One2many('hospital.prescription', 'patient_id', string='Prescriptions')
    lab_test_ids = fields.One2many('hospital.lab.test', 'patient_id', string='Lab Tests')
    medical_history_ids = fields.One2many(
        'hospital.medical.history', 'patient_id', string='Medical History')
    vital_sign_ids = fields.One2many('hospital.vital.signs', 'patient_id', string='Vital Signs')
    nurse_assignment_ids = fields.One2many(
        'hospital.nurse.assignment', 'patient_id', string='Nurse Assignments')
    emergency_ids = fields.One2many('hospital.emergency', 'patient_id', string='Emergency Records')
    bill_ids = fields.One2many('hospital.bill', 'patient_id', string='Bills')

    is_admitted = fields.Boolean(
        compute='_compute_is_admitted', string='Currently Admitted', store=True)
    # Helper fields used by the security rules: which users treat / nurse this patient.
    doctor_user_ids = fields.Many2many(
        'res.users', 'hospital_patient_doctor_user_rel', 'patient_id', 'user_id',
        compute='_compute_doctor_user_ids', store=True, string='Treating Doctors (users)')
    nurse_user_ids = fields.Many2many(
        'res.users', 'hospital_patient_nurse_user_rel', 'patient_id', 'user_id',
        compute='_compute_nurse_user_ids', store=True, string='Assigned Nurses (users)')
    appointment_count = fields.Integer(compute='_compute_counts')
    admission_count = fields.Integer(compute='_compute_counts')
    prescription_count = fields.Integer(compute='_compute_counts')
    lab_test_count = fields.Integer(compute='_compute_counts')
    bill_count = fields.Integer(compute='_compute_counts')

    @api.depends('date_of_birth')
    def _compute_age(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.age = relativedelta(today, rec.date_of_birth).years if rec.date_of_birth else 0

    @api.depends('admission_ids.state')
    def _compute_is_admitted(self):
        for rec in self:
            rec.is_admitted = any(a.state == 'admitted' for a in rec.admission_ids)

    @api.depends('appointment_ids.doctor_id.user_id', 'admission_ids.doctor_id.user_id',
                 'prescription_ids.doctor_id.user_id', 'lab_test_ids.doctor_id.user_id',
                 'medical_history_ids.doctor_id.user_id', 'emergency_ids.doctor_id.user_id')
    def _compute_doctor_user_ids(self):
        for rec in self:
            doctors = (rec.appointment_ids.doctor_id | rec.admission_ids.doctor_id
                       | rec.prescription_ids.doctor_id | rec.lab_test_ids.doctor_id
                       | rec.medical_history_ids.doctor_id | rec.emergency_ids.doctor_id)
            rec.doctor_user_ids = doctors.user_id

    @api.depends('nurse_assignment_ids.nurse_id.user_id')
    def _compute_nurse_user_ids(self):
        for rec in self:
            rec.nurse_user_ids = rec.nurse_assignment_ids.nurse_id.user_id

    @api.depends('appointment_ids', 'admission_ids', 'prescription_ids', 'lab_test_ids', 'bill_ids')
    def _compute_counts(self):
        for rec in self:
            rec.appointment_count = len(rec.appointment_ids)
            rec.admission_count = len(rec.admission_ids)
            rec.prescription_count = len(rec.prescription_ids)
            rec.lab_test_count = len(rec.lab_test_ids)
            rec.bill_count = len(rec.bill_ids)

    @api.constrains('date_of_birth')
    def _check_date_of_birth(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.date_of_birth and rec.date_of_birth > today:
                raise ValidationError(self.env._('Date of birth cannot be in the future.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('patient_code') or vals['patient_code'] == 'New':
                vals['patient_code'] = self.env['ir.sequence'].next_by_code('hospital.patient') or 'New'
        return super().create(vals_list)

    def _open_related(self, model, title, field='patient_id'):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': model,
            'view_mode': 'list,form',
            'domain': [(field, '=', self.id)],
            'context': {'default_%s' % field: self.id},
        }

    def action_view_appointments(self):
        return self._open_related('hospital.appointment', self.env._('Appointments'))

    def action_view_admissions(self):
        return self._open_related('hospital.admission', self.env._('Admissions'))

    def action_view_prescriptions(self):
        return self._open_related('hospital.prescription', self.env._('Prescriptions'))

    def action_view_lab_tests(self):
        return self._open_related('hospital.lab.test', self.env._('Lab Tests'))

    def action_view_bills(self):
        return self._open_related('hospital.bill', self.env._('Bills'))
