from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PropertyAgent(models.Model):
    _name = 'real.estate.agent'
    _description = 'Real Estate Agent'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_names_search = ['name', 'agent_code']

    name = fields.Char(
        string='Agent Name',
        required=True,
        tracking=True
    )

    agent_code = fields.Char(
        string='Agent Reference',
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
        string='Agent Image',
        max_width=1024,
        max_height=1024
    )

    street = fields.Char(string='Street')
    city = fields.Char(string='City')
    country_id = fields.Many2one(
        'res.country',
        string='Country'
    )

    commission_rate = fields.Float(
        string='Commission Rate (%)'
    )

    property_ids = fields.One2many(
        'real.estate.property',
        'agent_id',
        string='Assigned Properties'
    )

    property_count = fields.Integer(
        string='Total Properties',
        compute='_compute_property_count'
    )

    sold_count = fields.Integer(
        string='Properties Sold',
        compute='_compute_sales',
        store=True
    )

    commission_earned = fields.Monetary(
        string='Commission Earned',
        currency_field='currency_id',
        compute='_compute_sales',
        store=True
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

    @api.depends('property_ids.property_status', 'property_ids.commission_amount')
    def _compute_sales(self):
        for record in self:
            sold = record.property_ids.filtered(
                lambda p: p.property_status == 'sold'
            )
            record.sold_count = len(sold)
            record.commission_earned = sum(sold.mapped('commission_amount'))

    @api.constrains('commission_rate')
    def _check_commission_rate(self):
        for record in self:
            if not 0 <= record.commission_rate <= 100:
                raise ValidationError(
                    _('Commission rate must be between 0 and 100!')
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('agent_code', 'New') == 'New':
                vals['agent_code'] = self.env['ir.sequence'].next_by_code(
                    'real.estate.agent'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('name', 'agent_code')
    def _compute_display_name(self):
        for record in self:
            if record.agent_code and record.agent_code != 'New':
                record.display_name = f'[{record.agent_code}] {record.name or ""}'
            else:
                record.display_name = record.name or ''

    def action_view_properties(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Properties of %s', self.name),
            'res_model': 'real.estate.property',
            'view_mode': 'list,form',
            'domain': [('agent_id', '=', self.id)],
            'context': {'default_agent_id': self.id},
        }
