from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class Property(models.Model):
    _name = 'real.estate.property'
    _description = 'Real Estate Property'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    _rec_names_search = ['name', 'property_code']

    name = fields.Char(
        string='Property Name',
        required=True,
        tracking=True
    )

    property_code = fields.Char(
        string='Property Reference',
        readonly=True,
        copy=False,
        default='New'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id'
    )

    property_type_id = fields.Many2one(
        'real.estate.property.type',
        string='Property Type',
        required=True,
        tracking=True
    )

    property_status = fields.Selection([
        ('available', 'Available'),
        ('rented', 'Rented'),
        ('sold', 'Sold'),
        ('maintenance', 'Under Maintenance'),
    ], string='Status', default='available', tracking=True, copy=False)

    property_for = fields.Selection([
        ('rent', 'For Rent'),
        ('sale', 'For Sale'),
        ('both', 'Rent / Sale'),
    ], string='Purpose', default='rent', required=True)

    owner_id = fields.Many2one(
        'real.estate.owner',
        string='Property Owner',
        tracking=True
    )

    agent_id = fields.Many2one(
        'real.estate.agent',
        string='Responsible Agent'
    )

    street = fields.Char(string='Street')
    city = fields.Char(string='City')
    state_id = fields.Many2one('res.country.state', string='State')
    country_id = fields.Many2one('res.country', string='Country')
    zip_code = fields.Char(string='ZIP Code')

    bedrooms = fields.Integer(string='Bedrooms', default=0)
    bathrooms = fields.Integer(string='Bathrooms', default=0)
    area = fields.Float(string='Area (Sq. Ft.)')

    rent_price = fields.Monetary(
        string='Monthly Rent',
        currency_field='currency_id'
    )
    sale_price = fields.Monetary(
        string='Sale Price',
        currency_field='currency_id'
    )

    description = fields.Html(string='Property Description')
    property_image = fields.Image(
        string='Property Image',
        max_width=1920,
        max_height=1920
    )

    # ---- sale -----------------------------------------------------------
    buyer_id = fields.Many2one(
        'real.estate.tenant',
        string='Buyer',
        copy=False,
        help='Clients are stored in the Tenants list; pick the buyer from it.'
    )
    sold_price = fields.Monetary(
        string='Sold Price',
        currency_field='currency_id',
        copy=False
    )
    sold_date = fields.Date(
        string='Sold On',
        readonly=True,
        copy=False
    )
    commission_amount = fields.Monetary(
        string='Agent Commission',
        currency_field='currency_id',
        compute='_compute_commission_amount',
        store=True
    )

    # ---- relations and statistics -----------------------------------------
    agreement_ids = fields.One2many(
        'real.estate.rental.agreement',
        'property_id',
        string='Rental Agreements'
    )
    maintenance_ids = fields.One2many(
        'real.estate.maintenance',
        'property_id',
        string='Maintenance Requests'
    )
    agreement_count = fields.Integer(
        string='Agreements',
        compute='_compute_counts'
    )
    maintenance_count = fields.Integer(
        string='Maintenance Requests',
        compute='_compute_counts'
    )
    open_maintenance_count = fields.Integer(
        string='Open Requests',
        compute='_compute_counts'
    )
    maintenance_cost_total = fields.Monetary(
        string='Total Maintenance Cost',
        currency_field='currency_id',
        compute='_compute_counts'
    )
    current_agreement_id = fields.Many2one(
        'real.estate.rental.agreement',
        string='Current Agreement',
        compute='_compute_current_agreement'
    )
    current_tenant_id = fields.Many2one(
        'real.estate.tenant',
        string='Current Tenant',
        compute='_compute_current_agreement'
    )

    active = fields.Boolean(default=True)

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.depends('sold_price', 'property_status', 'agent_id.commission_rate')
    def _compute_commission_amount(self):
        for record in self:
            if record.property_status == 'sold' and record.agent_id:
                record.commission_amount = (
                    record.sold_price * record.agent_id.commission_rate / 100.0
                )
            else:
                record.commission_amount = 0.0

    def _compute_counts(self):
        for record in self:
            maintenance = record.maintenance_ids
            record.agreement_count = len(record.agreement_ids)
            record.maintenance_count = len(maintenance)
            record.open_maintenance_count = len(maintenance.filtered(
                lambda m: m.state in ('draft', 'in_progress')
            ))
            record.maintenance_cost_total = sum(
                maintenance.filtered(lambda m: m.state != 'cancelled').mapped('cost')
            )

    def _compute_current_agreement(self):
        for record in self:
            current = record.agreement_ids.filtered(
                lambda a: a.state in ('confirmed', 'running')
            ).sorted('start_date')[:1]
            record.current_agreement_id = current
            record.current_tenant_id = current.tenant_id

    @api.depends('name', 'property_code')
    def _compute_display_name(self):
        for record in self:
            if record.property_code and record.property_code != 'New':
                record.display_name = f'[{record.property_code}] {record.name or ""}'
            else:
                record.display_name = record.name or ''

    # ------------------------------------------------------------------
    # Constraints and ORM
    # ------------------------------------------------------------------

    @api.constrains('bedrooms', 'bathrooms', 'area', 'rent_price', 'sale_price', 'sold_price')
    def _check_property_values(self):
        for record in self:
            if record.bedrooms < 0 or record.bathrooms < 0:
                raise ValidationError(_('Bedrooms and bathrooms cannot be negative!'))
            if record.area < 0:
                raise ValidationError(_('Area cannot be negative!'))
            if record.rent_price < 0 or record.sale_price < 0 or record.sold_price < 0:
                raise ValidationError(_('Property prices cannot be negative!'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('property_code', 'New') == 'New':
                vals['property_code'] = self.env['ir.sequence'].next_by_code(
                    'real.estate.property'
                ) or 'New'
        return super().create(vals_list)

    # ------------------------------------------------------------------
    # Status handling
    # ------------------------------------------------------------------

    def _refresh_status(self):
        """Derive the status from agreements and maintenance requests.

        Sold properties are never touched; a property with a live agreement is
        rented, one with work in progress is under maintenance, otherwise it is
        available.
        """
        Agreement = self.env['real.estate.rental.agreement']
        Maintenance = self.env['real.estate.maintenance']

        for record in self:
            if record.property_status == 'sold':
                continue

            if Agreement.search_count([
                ('property_id', '=', record.id),
                ('state', 'in', ('confirmed', 'running')),
            ]):
                new_status = 'rented'
            elif Maintenance.search_count([
                ('property_id', '=', record.id),
                ('state', '=', 'in_progress'),
            ]):
                new_status = 'maintenance'
            else:
                new_status = 'available'

            if record.property_status != new_status:
                record.property_status = new_status

    def action_mark_sold(self):
        for record in self:
            if record.property_for == 'rent':
                raise UserError(_('This property is not offered for sale.'))
            if record.property_status == 'sold':
                raise UserError(_('This property is already sold.'))
            if record.agreement_ids.filtered(
                lambda a: a.state in ('confirmed', 'running')
            ):
                raise UserError(
                    _('End the active rental agreement before selling this property.')
                )
            if not record.buyer_id or record.sold_price <= 0:
                raise UserError(
                    _('Enter the buyer and the sold price before marking the property as sold.')
                )
            record.write({
                'property_status': 'sold',
                'sold_date': fields.Date.context_today(self),
            })

    def action_reopen(self):
        if not self.env.user.has_group('anr_real_estate.group_real_estate_manager'):
            raise AccessError(_('Only managers can reopen a sold property.'))
        for record in self:
            if record.property_status != 'sold':
                raise UserError(_('Only sold properties can be reopened.'))
            record.write({
                'property_status': 'available',
                'sold_date': False,
                'sold_price': 0.0,
                'buyer_id': False,
            })
            record._refresh_status()

    # ------------------------------------------------------------------
    # Smart buttons
    # ------------------------------------------------------------------

    def action_view_agreements(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Agreements of %s', self.name),
            'res_model': 'real.estate.rental.agreement',
            'view_mode': 'list,form',
            'domain': [('property_id', '=', self.id)],
            'context': {'default_property_id': self.id},
        }

    def action_view_maintenance(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Maintenance of %s', self.name),
            'res_model': 'real.estate.maintenance',
            'view_mode': 'list,form',
            'domain': [('property_id', '=', self.id)],
            'context': {'default_property_id': self.id},
        }
