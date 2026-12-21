from odoo import api, fields, models
from odoo.exceptions import UserError


class HospitalLabTest(models.Model):
    _name = 'hospital.lab.test'
    _description = 'Hospital Laboratory Test'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'test_date desc, id desc'

    name = fields.Char(
        string='Test Reference', required=True, copy=False, readonly=True, default='New')
    patient_id = fields.Many2one(
        'hospital.patient', string='Patient', required=True, ondelete='restrict',
        tracking=True, index=True)
    doctor_id = fields.Many2one(
        'hospital.doctor', string='Requested By', required=True,
        default=lambda self: self.env['hospital.doctor']._current_doctor())
    test_name = fields.Char(string='Test Name', required=True)
    priority = fields.Selection(
        [('normal', 'Normal'), ('urgent', 'Urgent')], default='normal', required=True)
    test_date = fields.Datetime(string='Requested On', required=True, default=fields.Datetime.now)
    result = fields.Text(string='Test Result')
    result_date = fields.Datetime(string='Result Date', readonly=True, copy=False)
    technician_id = fields.Many2one('res.users', string='Lab Technician', copy=False)
    state = fields.Selection(
        [('draft', 'Draft'), ('requested', 'Requested'), ('in_progress', 'In Progress'),
         ('completed', 'Completed'), ('cancelled', 'Cancelled')],
        string='Status', default='draft', required=True, tracking=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('hospital.lab.test') or 'New'
        return super().create(vals_list)

    def action_request(self):
        self.write({'state': 'requested'})

    def action_start(self):
        self.write({'state': 'in_progress', 'technician_id': self.env.uid})

    def action_complete(self):
        for rec in self:
            if not (rec.result or '').strip():
                raise UserError(self.env._('Enter the test result before completing the test.'))
        self.write({'state': 'completed', 'result_date': fields.Datetime.now(),
                    'technician_id': self.env.uid})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_draft(self):
        self.write({'state': 'draft'})
