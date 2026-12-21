from odoo import models, fields, api


class PropertyType(models.Model):
    _name = 'real.estate.property.type'
    _description = 'Property Type'
    _order = 'name'

    name = fields.Char(
        string='Property Type',
        required=True
    )

    description = fields.Text(
        string='Description'
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    property_ids = fields.One2many(
        'real.estate.property',
        'property_type_id',
        string='Properties'
    )

    property_count = fields.Integer(
        string='Total Properties',
        compute='_compute_property_count'
    )

    @api.depends('property_ids')
    def _compute_property_count(self):
        for record in self:
            record.property_count = len(record.property_ids)
