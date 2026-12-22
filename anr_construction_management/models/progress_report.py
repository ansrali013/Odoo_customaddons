from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionProgressReport(models.Model):
    _name = 'anr.construction.progress'
    _description = 'Construction Progress Report'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'report_date desc, id desc'
    _rec_names_search = ['name', 'report_code']

    name = fields.Char(
        string='Report Title',
        required=True,
        tracking=True
    )

    report_code = fields.Char(
        string='Report Reference',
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

    site_id = fields.Many2one(
        'anr.construction.site',
        string='Construction Site',
        domain="[('project_id', '=', project_id)]"
    )

    report_date = fields.Date(
        string='Report Date',
        required=True,
        default=fields.Date.context_today
    )

    prepared_by = fields.Many2one(
        'res.users',
        string='Prepared By',
        default=lambda self: self.env.user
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

    progress_percentage = fields.Float(
        string='Progress Percentage',
        required=True,
        tracking=True
    )

    workers_present = fields.Integer(
        string='Workers on Site'
    )

    weather = fields.Selection([
        ('sunny', 'Sunny'),
        ('cloudy', 'Cloudy'),
        ('rainy', 'Rainy'),
        ('stormy', 'Stormy'),
    ], string='Weather')

    work_completed = fields.Text(
        string='Work Completed'
    )

    pending_work = fields.Text(
        string='Pending Work'
    )

    challenges = fields.Text(
        string='Challenges / Issues'
    )

    next_steps = fields.Text(
        string='Next Steps'
    )

    notes = fields.Text(
        string='Additional Notes'
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
    ], string='Status', default='draft', tracking=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('report_code', 'New') == 'New':
                vals['report_code'] = self.env['ir.sequence'].next_by_code(
                    'anr.construction.progress'
                ) or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_approved(self):
        if any(record.state == 'approved' for record in self):
            raise UserError(
                _('Approved reports cannot be deleted. Return them to draft first.')
            )

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.site_id and self.site_id.project_id != self.project_id:
            self.site_id = False

    @api.constrains('progress_percentage')
    def _check_progress_percentage(self):
        for record in self:
            if not 0 <= record.progress_percentage <= 100:
                raise ValidationError(
                    _('Progress percentage must be between 0 and 100!')
                )

    @api.constrains('workers_present')
    def _check_workers(self):
        for record in self:
            if record.workers_present < 0:
                raise ValidationError(_('The number of workers cannot be negative!'))

    @api.constrains('project_id', 'site_id')
    def _check_site_project(self):
        for record in self:
            if record.site_id and record.site_id.project_id != record.project_id:
                raise ValidationError(
                    _('The selected site does not belong to this project!')
                )

    def action_submit(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft reports can be submitted!'))
            record.state = 'submitted'

    def action_approve(self):
        if not self.env.user.has_group('anr_construction_management.group_construction_manager'):
            raise AccessError(_('Only construction managers can approve progress reports.'))

        today = fields.Date.context_today(self)
        for record in self:
            if record.state != 'submitted':
                raise UserError(_('Only submitted reports can be approved!'))
            record.write({
                'state': 'approved',
                'approved_by': self.env.user.id,
                'approved_date': today,
            })

    def action_set_draft(self):
        for record in self:
            if record.state not in ('submitted', 'approved'):
                raise UserError(_('Only submitted or approved reports can be returned to draft!'))
            if record.state == 'approved' and not self.env.user.has_group(
                'anr_construction_management.group_construction_manager'
            ):
                raise AccessError(_('Only construction managers can reopen an approved report.'))
            record.write({
                'state': 'draft',
                'approved_by': False,
                'approved_date': False,
            })
