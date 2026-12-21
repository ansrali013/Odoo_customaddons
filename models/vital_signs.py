from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HospitalVitalSigns(models.Model):
    _name = 'hospital.vital.signs'
    _description = 'Patient Vital Signs'
    _order = 'recorded_at desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, ondelete='restrict', index=True)
    recorded_by = fields.Many2one(
        'hospital.nurse', string='Recorded By',
        default=lambda self: self.env['hospital.nurse']._current_nurse())
    recorded_at = fields.Datetime(string='Recorded At', required=True, default=fields.Datetime.now)
    temperature = fields.Float(string='Temperature (°C)', digits=(4, 1))
    systolic_bp = fields.Integer(string='Systolic BP (mmHg)')
    diastolic_bp = fields.Integer(string='Diastolic BP (mmHg)')
    pulse = fields.Integer(string='Pulse (bpm)')
    respiratory_rate = fields.Integer(string='Respiratory Rate (/min)')
    oxygen_saturation = fields.Float(string='Oxygen Saturation (%)', digits=(4, 1))
    notes = fields.Text()
    blood_pressure = fields.Char(compute='_compute_blood_pressure', string='Blood Pressure')
    is_abnormal = fields.Boolean(compute='_compute_is_abnormal', store=True, string='Needs Attention')

    @api.depends('patient_id.name', 'recorded_at')
    def _compute_name(self):
        for rec in self:
            rec.name = '%s - %s' % (
                rec.patient_id.name or '', fields.Datetime.to_string(rec.recorded_at) if rec.recorded_at else '')

    @api.depends('systolic_bp', 'diastolic_bp')
    def _compute_blood_pressure(self):
        for rec in self:
            rec.blood_pressure = (
                '%s/%s' % (rec.systolic_bp, rec.diastolic_bp) if rec.systolic_bp or rec.diastolic_bp else '')

    @api.depends('temperature', 'systolic_bp', 'diastolic_bp', 'pulse', 'respiratory_rate',
                 'oxygen_saturation')
    def _compute_is_abnormal(self):
        for rec in self:
            rec.is_abnormal = bool(
                (rec.temperature and (rec.temperature >= 38.5 or rec.temperature < 35.0))
                or (rec.oxygen_saturation and rec.oxygen_saturation < 92.0)
                or (rec.pulse and (rec.pulse > 120 or rec.pulse < 45))
                or (rec.systolic_bp and (rec.systolic_bp >= 180 or rec.systolic_bp < 85))
                or (rec.diastolic_bp and rec.diastolic_bp >= 110)
                or (rec.respiratory_rate and (rec.respiratory_rate > 28 or rec.respiratory_rate < 8))
            )

    @api.constrains('temperature', 'systolic_bp', 'diastolic_bp', 'pulse', 'respiratory_rate',
                    'oxygen_saturation')
    def _check_ranges(self):
        for rec in self:
            if rec.oxygen_saturation and not 0 < rec.oxygen_saturation <= 100:
                raise ValidationError(self.env._('Oxygen saturation must be between 0 and 100%.'))
            if rec.temperature and not 25 <= rec.temperature <= 46:
                raise ValidationError(self.env._('Temperature must be between 25 and 46 °C.'))
            if rec.systolic_bp and rec.diastolic_bp and rec.diastolic_bp >= rec.systolic_bp:
                raise ValidationError(self.env._('Diastolic pressure must be lower than systolic pressure.'))
            for value in (rec.systolic_bp, rec.diastolic_bp, rec.pulse, rec.respiratory_rate):
                if value < 0:
                    raise ValidationError(self.env._('Vital sign values cannot be negative.'))
