from odoo import _, api, fields, models


class PropertyTenant(models.Model):
    _name = 'real.estate.tenant'
    _description = 'Property Tenant'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_names_search = ['name', 'tenant_code', 'identity_number']

    name = fields.Char(
        string='Tenant Name',
        required=True,
        tracking=True
    )

    tenant_code = fields.Char(
        string='Tenant Reference',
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
        string='Tenant Image',
        max_width=1024,
        max_height=1024
    )

    street = fields.Char(string='Street')
    city = fields.Char(string='City')
    country_id = fields.Many2one(
        'res.country',
        string='Country'
    )

    date_of_birth = fields.Date(string='Date of Birth')

    identity_number = fields.Char(
        string='National ID / CNIC'
    )

    agreement_ids = fields.One2many(
        'real.estate.rental.agreement',
        'tenant_id',
        string='Rental Agreements'
    )

    agreement_count = fields.Integer(
        string='Total Agreements',
        compute='_compute_agreement_count'
    )

    active_agreement_count = fields.Integer(
        string='Active Agreements',
        compute='_compute_balance'
    )

    outstanding_balance = fields.Monetary(
        string='Outstanding Rent',
        currency_field='currency_id',
        compute='_compute_balance'
    )

    notes = fields.Text(string='Notes')
    active = fields.Boolean(default=True)

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.depends('agreement_ids')
    def _compute_agreement_count(self):
        for record in self:
            record.agreement_count = len(record.agreement_ids)

    def _compute_balance(self):
        Payment = self.env['real.estate.rent.payment']
        for record in self:
            record.active_agreement_count = len(record.agreement_ids.filtered(
                lambda a: a.state in ('confirmed', 'running')
            ))
            pending = Payment.search([
                ('tenant_id', '=', record.id),
                ('state', 'in', ('draft', 'partial')),
            ])
            record.outstanding_balance = sum(pending.mapped('remaining_amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('tenant_code', 'New') == 'New':
                vals['tenant_code'] = self.env['ir.sequence'].next_by_code(
                    'real.estate.tenant'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('name', 'tenant_code')
    def _compute_display_name(self):
        for record in self:
            if record.tenant_code and record.tenant_code != 'New':
                record.display_name = f'[{record.tenant_code}] {record.name or ""}'
            else:
                record.display_name = record.name or ''

    def action_view_agreements(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Agreements of %s', self.name),
            'res_model': 'real.estate.rental.agreement',
            'view_mode': 'list,form',
            'domain': [('tenant_id', '=', self.id)],
            'context': {'default_tenant_id': self.id},
        }

    def action_view_unpaid_rent(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Unpaid rent of %s', self.name),
            'res_model': 'real.estate.rent.payment',
            'view_mode': 'list,form',
            'domain': [
                ('tenant_id', '=', self.id),
                ('state', 'in', ('draft', 'partial')),
            ],
        }
