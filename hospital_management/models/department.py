from odoo import api, fields, models


class HospitalDepartment(models.Model):
    _name = 'hospital.department'
    _description = 'Hospital Department'
    _order = 'name'

    _code_unique = models.Constraint('unique(code)', 'Department Code must be unique.')

    name = fields.Char(string='Department Name', required=True)
    code = fields.Char(string='Department Code', required=True)
    description = fields.Text(string='Description')
    active = fields.Boolean(default=True)
    doctor_ids = fields.One2many('hospital.doctor', 'department_id', string='Doctors')
    doctor_count = fields.Integer(compute='_compute_doctor_count')

    @api.depends('doctor_ids')
    def _compute_doctor_count(self):
        for rec in self:
            rec.doctor_count = len(rec.doctor_ids)
