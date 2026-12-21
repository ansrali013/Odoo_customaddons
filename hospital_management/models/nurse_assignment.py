from odoo import api, fields, models


class HospitalNurseAssignment(models.Model):
    _name = 'hospital.nurse.assignment'
    _description = 'Nurse Patient Assignment'
    _order = 'assignment_date desc, id desc'

    name = fields.Char(
        string='Assignment Reference', required=True, copy=False, readonly=True, default='New')
    nurse_id = fields.Many2one(
        'hospital.nurse', string='Nurse', required=True, ondelete='restrict',
        default=lambda self: self.env['hospital.nurse']._current_nurse())
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, ondelete='restrict', index=True)
    admission_id = fields.Many2one(
        'hospital.admission', string='Admission', domain="[('patient_id', '=', patient_id)]")
    assignment_date = fields.Datetime(
        string='Assignment Date', required=True, default=fields.Datetime.now)
    notes = fields.Text(string='Care Notes')
    state = fields.Selection(
        [('assigned', 'Assigned'), ('in_progress', 'In Progress'), ('completed', 'Completed'),
         ('cancelled', 'Cancelled')],
        string='Status', default='assigned', required=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.nurse.assignment') or 'New'
        return super().create(vals_list)

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_complete(self):
        self.write({'state': 'completed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'assigned'})
