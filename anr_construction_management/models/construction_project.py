from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ConstructionProject(models.Model):
    _name = 'anr.construction.project'
    _description = 'Construction Project'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _rec_names_search = ['name', 'project_code', 'client_name']

    name = fields.Char(
        string='Project Name',
        required=True,
        tracking=True
    )

    project_code = fields.Char(
        string='Project Code',
        readonly=True,
        copy=False,
        default='New'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id'
    )

    client_name = fields.Char(
        string='Client Name',
        required=True
    )

    project_manager = fields.Many2one(
        'res.users',
        string='Project Manager'
    )

    start_date = fields.Date(
        string='Start Date',
        tracking=True
    )

    expected_end_date = fields.Date(
        string='Expected Completion Date',
        tracking=True
    )

    actual_end_date = fields.Date(
        string='Actual Completion Date',
        copy=False
    )

    budget = fields.Monetary(
        string='Project Budget',
        currency_field='currency_id',
        required=True,
        tracking=True
    )

    description = fields.Text(
        string='Project Description'
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('in_progress', 'In Progress'),
        ('on_hold', 'On Hold'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    active = fields.Boolean(
        string='Active',
        default=True
    )

    # ---- related records ----------------------------------------------
    site_ids = fields.One2many(
        'anr.construction.site',
        'project_id',
        string='Sites'
    )
    material_ids = fields.One2many(
        'anr.construction.material',
        'project_id',
        string='Material Requirements'
    )
    expense_ids = fields.One2many(
        'anr.construction.expense',
        'project_id',
        string='Expenses'
    )
    progress_ids = fields.One2many(
        'anr.construction.progress',
        'project_id',
        string='Progress Reports'
    )

    # ---- budget and progress ----------------------------------------------
    spent_amount = fields.Monetary(
        string='Spent to Date',
        currency_field='currency_id',
        compute='_compute_spending',
        store=True,
        help='Approved and paid expenses.'
    )
    paid_amount = fields.Monetary(
        string='Paid to Date',
        currency_field='currency_id',
        compute='_compute_spending',
        store=True
    )
    remaining_budget = fields.Monetary(
        string='Remaining Budget',
        currency_field='currency_id',
        compute='_compute_spending',
        store=True
    )
    budget_used_pct = fields.Float(
        string='Budget Used (%)',
        compute='_compute_spending',
        store=True
    )
    is_over_budget = fields.Boolean(
        string='Over Budget',
        compute='_compute_spending',
        store=True
    )
    progress = fields.Float(
        string='Progress (%)',
        compute='_compute_progress',
        store=True,
        help='Taken from the latest approved progress report.'
    )

    is_delayed = fields.Boolean(
        string='Delayed',
        compute='_compute_is_delayed',
        search='_search_is_delayed'
    )
    days_remaining = fields.Integer(
        string='Days Remaining',
        compute='_compute_is_delayed'
    )

    site_count = fields.Integer(compute='_compute_counts')
    material_count = fields.Integer(compute='_compute_counts')
    expense_count = fields.Integer(compute='_compute_counts')
    report_count = fields.Integer(compute='_compute_counts')
    contractor_count = fields.Integer(compute='_compute_counts')

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.depends('budget', 'expense_ids.amount', 'expense_ids.state')
    def _compute_spending(self):
        for record in self:
            counted = record.expense_ids.filtered(
                lambda e: e.state in ('approved', 'paid')
            )
            spent = sum(counted.mapped('amount'))
            record.spent_amount = spent
            record.paid_amount = sum(
                counted.filtered(lambda e: e.state == 'paid').mapped('amount')
            )
            record.remaining_budget = record.budget - spent
            record.budget_used_pct = (spent * 100.0 / record.budget) if record.budget else 0.0
            record.is_over_budget = bool(record.budget and spent > record.budget)

    @api.depends(
        'progress_ids.state',
        'progress_ids.progress_percentage',
        'progress_ids.report_date',
    )
    def _compute_progress(self):
        for record in self:
            approved = record.progress_ids.filtered(lambda r: r.state == 'approved')
            latest = approved.sorted(lambda r: (r.report_date, r.id))[-1:]
            record.progress = latest.progress_percentage if latest else 0.0

    @api.depends('expected_end_date', 'state')
    def _compute_is_delayed(self):
        today = fields.Date.context_today(self)
        for record in self:
            open_project = record.state in ('in_progress', 'on_hold')
            record.is_delayed = bool(
                open_project and record.expected_end_date and record.expected_end_date < today
            )
            if open_project and record.expected_end_date:
                record.days_remaining = (record.expected_end_date - today).days
            else:
                record.days_remaining = 0

    def _search_is_delayed(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise UserError(_('Unsupported search on the Delayed field.'))
        today = fields.Date.context_today(self)
        wants_delayed = (operator == '=') == value
        if wants_delayed:
            return [
                ('state', 'in', ('in_progress', 'on_hold')),
                ('expected_end_date', '<', today),
            ]
        return [
            '|', '|',
            ('state', 'not in', ('in_progress', 'on_hold')),
            ('expected_end_date', '=', False),
            ('expected_end_date', '>=', today),
        ]

    def _compute_counts(self):
        Contractor = self.env['anr.construction.contractor']
        for record in self:
            record.site_count = len(record.site_ids)
            record.material_count = len(record.material_ids)
            record.expense_count = len(record.expense_ids)
            record.report_count = len(record.progress_ids)
            record.contractor_count = Contractor.search_count([
                ('project_ids', 'in', record.id),
            ])

    # ------------------------------------------------------------------
    # Constraints and ORM
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('project_code', 'New') == 'New':
                vals['project_code'] = self.env['ir.sequence'].next_by_code(
                    'anr.construction.project'
                ) or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_active(self):
        for record in self:
            if record.state not in ('draft', 'cancelled'):
                raise UserError(
                    _('Only draft or cancelled projects can be deleted. Archive it instead.')
                )
            if record.expense_ids:
                raise UserError(
                    _('This project has recorded expenses and cannot be deleted. Archive it instead.')
                )

    @api.depends('name', 'project_code')
    def _compute_display_name(self):
        for record in self:
            if record.project_code and record.project_code != 'New':
                record.display_name = f'[{record.project_code}] {record.name or ""}'
            else:
                record.display_name = record.name or ''

    @api.constrains('budget')
    def _check_budget(self):
        for record in self:
            if record.budget < 0:
                raise ValidationError(
                    _('Project budget cannot be negative!')
                )

    @api.constrains('start_date', 'expected_end_date')
    def _check_project_dates(self):
        for record in self:
            if (
                record.start_date
                and record.expected_end_date
                and record.expected_end_date < record.start_date
            ):
                raise ValidationError(
                    _('Expected completion date cannot be before start date!')
                )

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------

    def action_start(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.state not in ('draft', 'on_hold'):
                raise UserError(
                    _('Only draft or on-hold projects can be started!')
                )
            values = {'state': 'in_progress'}
            if not record.start_date:
                values['start_date'] = today
            record.write(values)

    def action_hold(self):
        for record in self:
            if record.state != 'in_progress':
                raise UserError(
                    _('Only projects in progress can be put on hold!')
                )
            record.state = 'on_hold'

    def action_complete(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.state not in ('in_progress', 'on_hold'):
                raise UserError(
                    _('Only projects in progress or on hold can be completed!')
                )
            open_sites = record.site_ids.filtered(
                lambda s: s.state in ('planned', 'active', 'on_hold')
            )
            if open_sites:
                raise UserError(
                    _(
                        'Complete or cancel these sites first: %s',
                        ', '.join(open_sites.mapped('name')),
                    )
                )
            record.write({
                'state': 'completed',
                'actual_end_date': today,
            })

    def action_cancel(self):
        for record in self:
            if record.state in ('completed', 'cancelled'):
                raise UserError(
                    _('Completed or cancelled projects cannot be cancelled!')
                )
            if record.expense_ids.filtered(lambda e: e.state == 'paid'):
                raise UserError(
                    _('Money has already been paid on this project. Put it on hold instead.')
                )
            record.state = 'cancelled'

    def action_reset_draft(self):
        for record in self:
            if record.state != 'cancelled':
                raise UserError(
                    _('Only cancelled projects can be set back to draft!')
                )
            record.state = 'draft'

    def action_reopen(self):
        if not self.env.user.has_group('anr_construction_management.group_construction_manager'):
            raise UserError(_('Only construction managers can reopen a completed project.'))
        for record in self:
            if record.state != 'completed':
                raise UserError(_('Only completed projects can be reopened!'))
            record.write({'state': 'in_progress', 'actual_end_date': False})

    # ------------------------------------------------------------------
    # Smart buttons
    # ------------------------------------------------------------------

    def _open_related(self, title, model, domain=None):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': model,
            'view_mode': 'list,form',
            'domain': domain if domain is not None else [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_view_sites(self):
        return self._open_related(_('Sites'), 'anr.construction.site')

    def action_view_materials(self):
        return self._open_related(_('Material Requirements'), 'anr.construction.material')

    def action_view_expenses(self):
        return self._open_related(_('Expenses'), 'anr.construction.expense')

    def action_view_reports(self):
        return self._open_related(_('Progress Reports'), 'anr.construction.progress')

    def action_view_contractors(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Contractors'),
            'res_model': 'anr.construction.contractor',
            'view_mode': 'list,form',
            'domain': [('project_ids', 'in', self.id)],
        }
