from odoo import api, fields, models


class HospitalRoom(models.Model):
    _name = 'hospital.room'
    _description = 'Hospital Room'
    _order = 'name'

    _name_ward_unique = models.Constraint(
        'unique(name, ward_id)', 'Room Number must be unique within the same ward.')

    name = fields.Char(string='Room Number', required=True)
    ward_id = fields.Many2one('hospital.ward', string='Ward', required=True, ondelete='restrict')
    room_type = fields.Selection(
        [('general', 'General'), ('private', 'Private'), ('icu', 'ICU'), ('isolation', 'Isolation')],
        string='Room Type', required=True, default='general')
    description = fields.Text()
    active = fields.Boolean(default=True)
    bed_ids = fields.One2many('hospital.bed', 'room_id', string='Beds')
    bed_count = fields.Integer(compute='_compute_bed_count')

    @api.depends('bed_ids')
    def _compute_bed_count(self):
        for rec in self:
            rec.bed_count = len(rec.bed_ids)

    @api.depends('name', 'ward_id.name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = '%s / %s' % (rec.ward_id.name, rec.name) if rec.ward_id else rec.name
