from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class PropertyMaintenance(models.Model):
    _name = 'real.estate.maintenance'
    _description = 'Property Maintenance'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'request_date desc, id desc'

    name = fields.Char(
        string='Maintenance Reference',
        readonly=True,
        copy=False,
        default='New'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id'
    )

    property_id = fields.Many2one(
        'real.estate.property',
        string='Property',
        required=True,
        tracking=True
    )

    owner_id = fields.Many2one(
        related='property_id.owner_id',
        string='Property Owner',
        store=True
    )

    tenant_id = fields.Many2one(
        'real.estate.tenant',
        string='Reported By'
    )

    request_date = fields.Date(
        string='Request Date',
        default=fields.Date.context_today,
        required=True
    )

    completion_date = fields.Date(
        string='Completion Date',
        readonly=True,
        copy=False
    )

    maintenance_type = fields.Selection([
        ('electrical', 'Electrical'),
        ('plumbing', 'Plumbing'),
        ('painting', 'Painting'),
        ('cleaning', 'Cleaning'),
        ('structural', 'Structural'),
        ('other', 'Other'),
    ], string='Maintenance Type', required=True)

    priority = fields.Selection([
        ('low', 'Low'),
        ('normal', 'Normal'),
        ('high', 'High'),
        ('urgent', 'Urgent'),
    ], string='Priority', default='normal', tracking=True)

    description = fields.Text(
        string='Issue Description',
        required=True
    )

    technician_name = fields.Char(
        string='Technician Name'
    )

    cost = fields.Monetary(
        string='Maintenance Cost',
        currency_field='currency_id'
    )

    charge_to = fields.Selection([
        ('owner', 'Owner'),
        ('tenant', 'Tenant'),
        ('agency', 'Agency'),
    ], string='Charged To', default='owner')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    days_open = fields.Integer(
        string='Days Open',
        compute='_compute_days_open'
    )

    notes = fields.Text(string='Additional Notes')

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.depends('request_date', 'completion_date', 'state')
    def _compute_days_open(self):
        today = fields.Date.context_today(self)
        for record in self:
            if not record.request_date:
                record.days_open = 0
                continue
            end = record.completion_date if record.state == 'completed' else today
            record.days_open = max((end - record.request_date).days, 0)

    @api.constrains('cost')
    def _check_cost(self):
        for record in self:
            if record.cost < 0:
                raise ValidationError(
                    _('Maintenance cost cannot be negative!')
                )

    @api.constrains('request_date', 'completion_date')
    def _check_dates(self):
        for record in self:
            if record.request_date and record.completion_date:
                if record.completion_date < record.request_date:
                    raise ValidationError(
                        _('Completion date cannot be before request date!')
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'real.estate.maintenance'
                ) or 'New'
        return super().create(vals_list)

    def action_start(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft requests can be started!'))
            record.state = 'in_progress'
            record.property_id._refresh_status()

    def action_complete(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.state != 'in_progress':
                raise UserError(_('Only requests in progress can be completed!'))
            record.write({
                'state': 'completed',
                'completion_date': today,
            })
            record.property_id._refresh_status()

    def action_cancel(self):
        for record in self:
            if record.state not in ('draft', 'in_progress'):
                raise UserError(_('Only open requests can be cancelled!'))
            record.state = 'cancelled'
            record.property_id._refresh_status()

    def action_set_draft(self):
        for record in self:
            if record.state != 'cancelled':
                raise UserError(_('Only cancelled requests can be set back to draft!'))
            record.state = 'draft'
