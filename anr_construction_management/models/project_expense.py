from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ProjectExpense(models.Model):
    _name = 'anr.construction.expense'
    _description = 'Construction Project Expense'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'expense_date desc, id desc'
    _rec_names_search = ['name', 'expense_code']

    name = fields.Char(
        string='Expense Description',
        required=True,
        tracking=True
    )

    expense_code = fields.Char(
        string='Expense Reference',
        readonly=True,
        copy=False,
        default='New'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id'
    )

    project_id = fields.Many2one(
        'anr.construction.project',
        string='Construction Project',
        required=True,
        ondelete='restrict'
    )

    site_id = fields.Many2one(
        'anr.construction.site',
        string='Construction Site',
        domain="[('project_id', '=', project_id)]"
    )

    contractor_id = fields.Many2one(
        'anr.construction.contractor',
        string='Contractor'
    )

    expense_category = fields.Selection([
        ('material', 'Material'),
        ('labor', 'Labor'),
        ('equipment', 'Equipment'),
        ('transport', 'Transportation'),
        ('utility', 'Utilities'),
        ('other', 'Other'),
    ], string='Expense Category', required=True)

    expense_date = fields.Date(
        string='Expense Date',
        required=True,
        default=fields.Date.context_today
    )

    amount = fields.Monetary(
        string='Expense Amount',
        currency_field='currency_id',
        required=True,
        tracking=True
    )

    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('cheque', 'Cheque'),
        ('other', 'Other'),
    ], string='Payment Method', default='cash')

    reference = fields.Char(
        string='Payment Reference'
    )

    description = fields.Text(
        string='Additional Details'
    )

    approved_by = fields.Many2one(
        'res.users',
        string='Approved By',
        readonly=True,
        copy=False
    )

    approved_date = fields.Date(
        string='Approved On',
        readonly=True,
        copy=False
    )

    paid_date = fields.Date(
        string='Paid On',
        readonly=True,
        copy=False
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    notes = fields.Text(string='Notes')

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('expense_code', 'New') == 'New':
                vals['expense_code'] = self.env['ir.sequence'].next_by_code(
                    'anr.construction.expense'
                ) or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_processed(self):
        if any(record.state in ('approved', 'paid') for record in self):
            raise UserError(
                _('Approved or paid expenses cannot be deleted. Cancel them instead.')
            )

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.site_id and self.site_id.project_id != self.project_id:
            self.site_id = False

    @api.constrains('amount')
    def _check_expense_amount(self):
        for record in self:
            if record.amount < 0:
                raise ValidationError(
                    _('Expense amount cannot be negative!')
                )

    @api.constrains('project_id', 'site_id')
    def _check_site_project(self):
        for record in self:
            if record.site_id and record.site_id.project_id != record.project_id:
                raise ValidationError(
                    _('The selected site does not belong to this project!')
                )

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------

    def _check_limits(self):
        """Approving past the budget or the contract needs a manager."""
        self.ensure_one()
        is_manager = self.env.user.has_group(
            'anr_construction_management.group_construction_manager'
        )
        if is_manager:
            return

        project = self.project_id
        if project.budget > 0 and project.spent_amount + self.amount > project.budget:
            raise UserError(
                _(
                    'Approving this expense would exceed the budget of %(project)s '
                    '(%(spent).2f spent of %(budget).2f). A construction manager must approve it.',
                    project=project.name,
                    spent=project.spent_amount,
                    budget=project.budget,
                )
            )

        contractor = self.contractor_id
        if contractor and contractor.contract_amount > 0:
            if contractor.committed_amount + self.amount > contractor.contract_amount:
                raise UserError(
                    _(
                        'Approving this expense would exceed the contract amount of '
                        '%(contractor)s. A construction manager must approve it.',
                        contractor=contractor.name,
                    )
                )

    def action_approve(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft expenses can be approved!'))
            if record.amount <= 0:
                raise UserError(_('Enter an amount greater than zero before approving.'))
            record._check_limits()
            record.write({
                'state': 'approved',
                'approved_by': self.env.user.id,
                'approved_date': today,
            })

    def action_mark_paid(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.state != 'approved':
                raise UserError(
                    _('Only approved expenses can be marked as paid!')
                )
            record.write({
                'state': 'paid',
                'paid_date': today,
            })

    def action_cancel(self):
        for record in self:
            if record.state not in ('draft', 'approved'):
                raise UserError(
                    _('Only draft or approved expenses can be cancelled!')
                )
            record.state = 'cancelled'

    def action_set_draft(self):
        for record in self:
            if record.state != 'cancelled':
                raise UserError(_('Only cancelled expenses can be set back to draft!'))
            record.write({
                'state': 'draft',
                'approved_by': False,
                'approved_date': False,
            })
