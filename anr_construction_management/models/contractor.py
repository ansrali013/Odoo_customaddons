from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ConstructionContractor(models.Model):
    _name = 'anr.construction.contractor'
    _description = 'Construction Contractor'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_names_search = ['name', 'contractor_code', 'company_name']

    name = fields.Char(
        string='Contractor Name',
        required=True,
        tracking=True
    )

    contractor_code = fields.Char(
        string='Contractor Code',
        readonly=True,
        copy=False,
        default='New'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id'
    )

    company_name = fields.Char(
        string='Company Name'
    )

    email = fields.Char(
        string='Email'
    )

    phone = fields.Char(
        string='Phone'
    )

    mobile = fields.Char(
        string='Mobile'
    )

    street = fields.Char(string='Street')
    city = fields.Char(string='City')
    country_id = fields.Many2one(
        'res.country',
        string='Country'
    )

    specialization = fields.Selection([
        ('civil', 'Civil Work'),
        ('electrical', 'Electrical Work'),
        ('plumbing', 'Plumbing'),
        ('painting', 'Painting'),
        ('roofing', 'Roofing'),
        ('other', 'Other'),
    ], string='Specialization')

    rating = fields.Selection([
        ('0', 'Not Rated'),
        ('1', 'Poor'),
        ('2', 'Fair'),
        ('3', 'Good'),
        ('4', 'Excellent'),
    ], string='Rating', default='0')

    project_ids = fields.Many2many(
        'anr.construction.project',
        string='Assigned Projects'
    )

    contract_amount = fields.Monetary(
        string='Contract Amount',
        currency_field='currency_id'
    )

    expense_ids = fields.One2many(
        'anr.construction.expense',
        'contractor_id',
        string='Payments and Expenses'
    )

    committed_amount = fields.Monetary(
        string='Approved or Paid',
        currency_field='currency_id',
        compute='_compute_amounts',
        store=True,
        help='Expenses approved or paid to this contractor.'
    )

    paid_amount = fields.Monetary(
        string='Paid to Date',
        currency_field='currency_id',
        compute='_compute_amounts',
        store=True
    )

    balance_amount = fields.Monetary(
        string='Contract Balance',
        currency_field='currency_id',
        compute='_compute_amounts',
        store=True,
        help='Contract amount minus approved and paid expenses.'
    )

    project_count = fields.Integer(compute='_compute_counts')
    expense_count = fields.Integer(compute='_compute_counts')

    notes = fields.Text(string='Notes')

    active = fields.Boolean(
        string='Active',
        default=True
    )

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.depends('contract_amount', 'expense_ids.amount', 'expense_ids.state')
    def _compute_amounts(self):
        for record in self:
            counted = record.expense_ids.filtered(
                lambda e: e.state in ('approved', 'paid')
            )
            record.committed_amount = sum(counted.mapped('amount'))
            record.paid_amount = sum(
                counted.filtered(lambda e: e.state == 'paid').mapped('amount')
            )
            record.balance_amount = record.contract_amount - record.committed_amount

    def _compute_counts(self):
        for record in self:
            record.project_count = len(record.project_ids)
            record.expense_count = len(record.expense_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('contractor_code', 'New') == 'New':
                vals['contractor_code'] = self.env['ir.sequence'].next_by_code(
                    'anr.construction.contractor'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('name', 'contractor_code')
    def _compute_display_name(self):
        for record in self:
            if record.contractor_code and record.contractor_code != 'New':
                record.display_name = f'[{record.contractor_code}] {record.name or ""}'
            else:
                record.display_name = record.name or ''

    @api.constrains('contract_amount')
    def _check_contract_amount(self):
        for record in self:
            if record.contract_amount < 0:
                raise ValidationError(
                    _('Contract amount cannot be negative!')
                )

    def action_view_expenses(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Payments of %s', self.name),
            'res_model': 'anr.construction.expense',
            'view_mode': 'list,form',
            'domain': [('contractor_id', '=', self.id)],
            'context': {'default_contractor_id': self.id},
        }

    def action_view_projects(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Projects of %s', self.name),
            'res_model': 'anr.construction.project',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.project_ids.ids)],
        }
