from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HospitalWard(models.Model):
    _name = 'hospital.ward'
    _description = 'Hospital Ward'
    _order = 'name'

    _name_unique = models.Constraint('unique(name)', 'Ward Name must be unique.')

    name = fields.Char(string='Ward Name', required=True)
    ward_type = fields.Selection(
        [('general', 'General'), ('private', 'Private'), ('icu', 'ICU'),
         ('emergency', 'Emergency'), ('maternity', 'Maternity')],
        string='Ward Type', required=True, default='general')
    bed_capacity = fields.Integer(string='Bed Capacity', required=True, default=1)
    description = fields.Text()
    active = fields.Boolean(default=True)
    bed_ids = fields.One2many('hospital.bed', 'ward_id', string='Beds')
    bed_count = fields.Integer(compute='_compute_bed_stats')
    available_bed_count = fields.Integer(compute='_compute_bed_stats')
    occupied_bed_count = fields.Integer(compute='_compute_bed_stats')
    occupancy_rate = fields.Float(compute='_compute_bed_stats', string='Occupancy (%)')

    @api.depends('bed_ids.state', 'bed_ids.active')
    def _compute_bed_stats(self):
        for rec in self:
            beds = rec.bed_ids
            rec.bed_count = len(beds)
            rec.available_bed_count = len(beds.filtered(lambda b: b.state == 'available'))
            rec.occupied_bed_count = len(beds.filtered(lambda b: b.state == 'occupied'))
            usable = len(beds.filtered(lambda b: b.state != 'maintenance'))
            rec.occupancy_rate = (rec.occupied_bed_count / usable * 100.0) if usable else 0.0

    @api.constrains('bed_capacity')
    def _check_bed_capacity(self):
        for rec in self:
            if rec.bed_capacity < 1:
                raise ValidationError(self.env._('Bed Capacity must be at least 1.'))
            if len(rec.bed_ids) > rec.bed_capacity:
                raise ValidationError(self.env._(
                    'Ward %(ward)s has %(beds)s beds, more than its capacity of %(cap)s.',
                    ward=rec.name, beds=len(rec.bed_ids), cap=rec.bed_capacity))
