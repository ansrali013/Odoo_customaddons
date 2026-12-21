from odoo import api, fields, models


class HospitalMedicalHistory(models.Model):
    _name = 'hospital.medical.history'
    _description = 'Patient Medical History'
    _order = 'record_date desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, ondelete='restrict', index=True)
    doctor_id = fields.Many2one(
        'hospital.doctor', string='Recorded By',
        default=lambda self: self.env['hospital.doctor']._current_doctor())
    record_date = fields.Date(string='Record Date', required=True, default=fields.Date.context_today)
    history_type = fields.Selection(
        [('condition', 'Medical Condition'), ('allergy', 'Allergy'), ('surgery', 'Surgery'),
         ('other', 'Other')], string='History Type', required=True)
    description = fields.Text(string='Details', required=True)

    @api.depends('history_type', 'description')
    def _compute_name(self):
        labels = dict(self._fields['history_type'].selection)
        for rec in self:
            text = (rec.description or '').strip().split('\n')[0][:50]
            rec.name = '%s: %s' % (labels.get(rec.history_type, ''), text)
