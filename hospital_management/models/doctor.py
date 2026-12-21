from odoo import api, fields, models


class HospitalDoctor(models.Model):
    _name = 'hospital.doctor'
    _description = 'Hospital Doctor'
    _order = 'name'

    _user_unique = models.Constraint(
        'unique(user_id)', 'An Odoo user can only be linked to one doctor profile.')
    _registration_unique = models.Constraint(
        'unique(registration_number)', 'Medical registration number must be unique.')

    name = fields.Char(string='Doctor Name', required=True)
    image = fields.Image(string='Photo', max_width=256, max_height=256)
    user_id = fields.Many2one('res.users', string='Related User', ondelete='restrict')
    department_id = fields.Many2one('hospital.department', string='Department', required=True)
    specialization = fields.Char()
    registration_number = fields.Char(string='Medical Registration Number', required=True)
    phone = fields.Char()
    email = fields.Char()
    active = fields.Boolean(default=True)
    appointment_count = fields.Integer(compute='_compute_appointment_count')

    def _compute_appointment_count(self):
        groups = self.env['hospital.appointment']._read_group(
            [('doctor_id', 'in', self.ids)], ['doctor_id'], ['__count'])
        counts = {doctor.id: count for doctor, count in groups}
        for rec in self:
            rec.appointment_count = counts.get(rec.id, 0)

    @api.model
    def _current_doctor(self):
        return self.sudo().search([('user_id', '=', self.env.uid)], limit=1)

    def action_view_appointments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Appointments'),
            'res_model': 'hospital.appointment',
            'view_mode': 'list,calendar,form',
            'domain': [('doctor_id', '=', self.id)],
            'context': {'default_doctor_id': self.id},
        }
