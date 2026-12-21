from odoo import _, api, fields, models


class PropertyOwner(models.Model):
    _name = 'real.estate.owner'
    _description = 'Property Owner'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_names_search = ['name', 'owner_code']

    name = fields.Char(
        string='Owner Name',
        required=True,
        tracking=True
    )

    owner_code = fields.Char(
        string='Owner Reference',
        readonly=True,
        copy=False,
        default='New'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id'
    )

    email = fields.Char(string='Email')
    phone = fields.Char(string='Phone')
    mobile = fields.Char(string='Mobile')

    image = fields.Image(
        string='Owner Image',
        max_width=1024,
        max_height=1024
    )

    street = fields.Char(string='Street')
    city = fields.Char(string='City')
    country_id = fields.Many2one(
        'res.country',
        string='Country'
    )

    property_ids = fields.One2many(
        'real.estate.property',
        'owner_id',
        string='Properties'
    )

    property_count = fields.Integer(
        string='Total Properties',
        compute='_compute_property_count'
    )

    rented_count = fields.Integer(
        string='Rented Properties',
        compute='_compute_income'
    )

    monthly_income = fields.Monetary(
        string='Monthly Rent Income',
        currency_field='currency_id',
        compute='_compute_income'
    )

    notes = fields.Text(string='Notes')
    active = fields.Boolean(default=True)

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.depends('property_ids')
    def _compute_property_count(self):
        for record in self:
            record.property_count = len(record.property_ids)

    def _compute_income(self):
        Agreement = self.env['real.estate.rental.agreement']
        for record in self:
            running = Agreement.search([
                ('owner_id', '=', record.id),
                ('state', '=', 'running'),
            ])
            record.rented_count = len(running.mapped('property_id'))
            record.monthly_income = sum(running.mapped('monthly_rent'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('owner_code', 'New') == 'New':
                vals['owner_code'] = self.env['ir.sequence'].next_by_code(
                    'real.estate.owner'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('name', 'owner_code')
    def _compute_display_name(self):
        for record in self:
            if record.owner_code and record.owner_code != 'New':
                record.display_name = f'[{record.owner_code}] {record.name or ""}'
            else:
                record.display_name = record.name or ''

    def action_view_properties(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Properties of %s', self.name),
            'res_model': 'real.estate.property',
            'view_mode': 'list,form',
            'domain': [('owner_id', '=', self.id)],
            'context': {'default_owner_id': self.id},
        }
