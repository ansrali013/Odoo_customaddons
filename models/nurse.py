from odoo import api, fields, models


class HospitalNurse(models.Model):
    _name = 'hospital.nurse'
    _description = 'Hospital Nurse'
    _order = 'name'

    _user_unique = models.Constraint(
        'unique(user_id)', 'An Odoo user can only be linked to one nurse profile.')

    name = fields.Char(string='Nurse Name', required=True)
    image = fields.Image(string='Photo', max_width=256, max_height=256)
    user_id = fields.Many2one('res.users', string='Related User', ondelete='restrict')
    department_id = fields.Many2one('hospital.department', string='Department')
    registration_number = fields.Char(string='Nursing Registration Number')
    phone = fields.Char()
    email = fields.Char()
    active = fields.Boolean(default=True)

    @api.model
    def _current_nurse(self):
        return self.sudo().search([('user_id', '=', self.env.uid)], limit=1)
