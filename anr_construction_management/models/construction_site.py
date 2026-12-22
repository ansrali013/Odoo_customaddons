from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ConstructionSite(models.Model):
    _name = 'anr.construction.site'
    _description = 'Construction Site'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _rec_names_search = ['name', 'site_code']

    name = fields.Char(
        string='Site Name',
        required=True,
        tracking=True
    )

    site_code = fields.Char(
        string='Site Code',
        readonly=True,
        copy=False,
        default='New'
    )

    project_id = fields.Many2one(
        'anr.construction.project',
        string='Construction Project',
        required=True,
        ondelete='restrict'
    )

    site_manager = fields.Many2one(
        'res.users',
        string='Site Manager'
    )

    street = fields.Char(string='Street')
    city = fields.Char(string='City')
    state_id = fields.Many2one('res.country.state', string='State')
    country_id = fields.Many2one('res.country', string='Country')
    zip_code = fields.Char(string='ZIP Code')

    start_date = fields.Date(string='Site Start Date')
    expected_end_date = fields.Date(string='Expected End Date')

    site_area = fields.Float(
        string='Site Area (Sq. Ft.)'
    )

    description = fields.Text(
        string='Site Description'
    )

    state = fields.Selection([
        ('planned', 'Planned'),
        ('active', 'Active'),
        ('on_hold', 'On Hold'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='planned', tracking=True, copy=False)

    active = fields.Boolean(
        string='Active',
        default=True
    )

    progress_ids = fields.One2many(
        'anr.construction.progress',
        'site_id',
        string='Progress Reports'
    )

    progress = fields.Float(
        string='Progress (%)',
        compute='_compute_progress',
        store=True,
        help='Taken from the latest approved progress report of this site.'
    )

    report_count = fields.Integer(compute='_compute_counts')
    material_count = fields.Integer(compute='_compute_counts')
    expense_count = fields.Integer(compute='_compute_counts')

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

    def _compute_counts(self):
        Material = self.env['anr.construction.material']
        Expense = self.env['anr.construction.expense']
        for record in self:
            record.report_count = len(record.progress_ids)
            record.material_count = Material.search_count([('site_id', '=', record.id)])
            record.expense_count = Expense.search_count([('site_id', '=', record.id)])

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('site_code', 'New') == 'New':
                vals['site_code'] = self.env['ir.sequence'].next_by_code(
                    'anr.construction.site'
                ) or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        for record in self:
            if record.state in ('active', 'completed'):
                raise UserError(
                    _('Active or completed sites cannot be deleted. Archive the site instead.')
                )

    @api.depends('name', 'site_code')
    def _compute_display_name(self):
        for record in self:
            if record.site_code and record.site_code != 'New':
                record.display_name = f'[{record.site_code}] {record.name or ""}'
            else:
                record.display_name = record.name or ''

    @api.constrains('site_area')
    def _check_site_area(self):
        for record in self:
            if record.site_area < 0:
                raise ValidationError(
                    _('Site area cannot be negative!')
                )

    @api.constrains('start_date', 'expected_end_date')
    def _check_site_dates(self):
        for record in self:
            if (
                record.start_date
                and record.expected_end_date
                and record.expected_end_date < record.start_date
            ):
                raise ValidationError(
                    _('Expected end date cannot be before start date!')
                )

    def action_activate(self):
        for record in self:
            if record.state not in ('planned', 'on_hold'):
                raise UserError(
                    _('Only planned or on-hold sites can be activated!')
                )
            if record.project_id.state in ('completed', 'cancelled'):
                raise UserError(
                    _('The project of this site is %s, so the site cannot be activated.',
                      dict(record.project_id._fields['state'].selection)[record.project_id.state])
                )
            record.state = 'active'

    def action_hold(self):
        for record in self:
            if record.state != 'active':
                raise UserError(_('Only active sites can be put on hold!'))
            record.state = 'on_hold'

    def action_complete(self):
        for record in self:
            if record.state != 'active':
                raise UserError(_('Only active sites can be completed!'))
            record.state = 'completed'

    def action_cancel(self):
        for record in self:
            if record.state in ('completed', 'cancelled'):
                raise UserError(_('Completed or cancelled sites cannot be cancelled!'))
            record.state = 'cancelled'

    def action_reset_planned(self):
        for record in self:
            if record.state != 'cancelled':
                raise UserError(_('Only cancelled sites can be set back to planned!'))
            record.state = 'planned'

    def _open_related(self, title, model):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': model,
            'view_mode': 'list,form',
            'domain': [('site_id', '=', self.id)],
            'context': {
                'default_site_id': self.id,
                'default_project_id': self.project_id.id,
            },
        }

    def action_view_reports(self):
        return self._open_related(_('Progress Reports'), 'anr.construction.progress')

    def action_view_materials(self):
        return self._open_related(_('Material Requirements'), 'anr.construction.material')

    def action_view_expenses(self):
        return self._open_related(_('Expenses'), 'anr.construction.expense')
