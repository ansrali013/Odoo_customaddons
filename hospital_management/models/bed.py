from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HospitalBed(models.Model):
    _name = 'hospital.bed'
    _description = 'Hospital Bed'
    _order = 'ward_id, name'

    _name_ward_unique = models.Constraint(
        'unique(name, ward_id)', 'Bed Number must be unique within the same ward.')

    name = fields.Char(string='Bed Number', required=True)
    ward_id = fields.Many2one('hospital.ward', string='Ward', required=True, ondelete='restrict')
    room_id = fields.Many2one('hospital.room', string='Room', ondelete='set null')
    bed_type = fields.Selection(
        [('standard', 'Standard'), ('electric', 'Electric'), ('icu', 'ICU')],
        string='Bed Type', default='standard', required=True)
    state = fields.Selection(
        [('available', 'Available'), ('occupied', 'Occupied'), ('maintenance', 'Maintenance')],
        string='Status', default='available', required=True, index=True)
    active = fields.Boolean(default=True)
    admission_ids = fields.One2many('hospital.admission', 'bed_id')
    current_admission_id = fields.Many2one(
        'hospital.admission', compute='_compute_current_admission', string='Current Admission')
    current_patient_id = fields.Many2one(
        'hospital.patient', compute='_compute_current_admission', string='Current Patient')

    @api.depends('admission_ids.state')
    def _compute_current_admission(self):
        for rec in self:
            current = rec.admission_ids.filtered(lambda a: a.state == 'admitted')[:1]
            rec.current_admission_id = current
            rec.current_patient_id = current.patient_id

    @api.depends('name', 'ward_id.name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = '%s / %s' % (rec.ward_id.name, rec.name) if rec.ward_id else rec.name

    @api.constrains('ward_id', 'room_id')
    def _check_room_ward(self):
        for rec in self:
            if rec.room_id and rec.room_id.ward_id != rec.ward_id:
                raise ValidationError(self.env._('The room must belong to the same ward as the bed.'))
            ward = rec.ward_id
            if ward and len(ward.bed_ids) > ward.bed_capacity:
                raise ValidationError(self.env._(
                    'Ward %(ward)s is full: its capacity is %(cap)s beds.',
                    ward=ward.name, cap=ward.bed_capacity))

    @api.constrains('state')
    def _check_state_change(self):
        for rec in self:
            if rec.current_admission_id and rec.state != 'occupied':
                raise ValidationError(self.env._(
                    'Bed %s has an admitted patient, so it must stay occupied.', rec.display_name))

    def action_set_available(self):
        self.write({'state': 'available'})

    def action_set_maintenance(self):
        self.write({'state': 'maintenance'})
