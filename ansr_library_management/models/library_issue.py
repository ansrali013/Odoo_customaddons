from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL


class LibraryIssue(models.Model):
    _name = 'library.issue'
    _description = 'Library Book Issue'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'issue_date desc, id desc'

    name = fields.Char(
        string='Issue Reference',
        readonly=True,
        copy=False,
        default='New'
    )

    book_id = fields.Many2one(
        'library.book',
        string='Book',
        required=True,
        tracking=True
    )

    member_id = fields.Many2one(
        'library.member',
        string='Member',
        required=True,
        tracking=True
    )

    issue_date = fields.Date(
        string='Issue Date',
        default=fields.Date.context_today,
        required=True,
        tracking=True
    )

    due_date = fields.Date(
        string='Due Date',
        required=True,
        default=lambda self: self._default_due_date(),
        tracking=True
    )

    return_date = fields.Date(
        string='Return Date',
        readonly=True,
        copy=False,
        tracking=True
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('issued', 'Issued'),
            ('returned', 'Returned'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        copy=False,
        tracking=True
    )

    renew_count = fields.Integer(
        string='Renewals',
        default=0,
        copy=False,
        readonly=True
    )

    is_overdue = fields.Boolean(
        string='Overdue',
        compute='_compute_is_overdue',
        search='_search_is_overdue'
    )

    overdue_days = fields.Integer(
        string='Overdue Days',
        compute='_compute_fine'
    )

    fine_per_day = fields.Float(
        string='Fine Per Day',
        default=lambda self: self.env['library.settings'].get_settings().fine_per_day
    )

    fine_amount = fields.Float(
        string='Total Fine',
        compute='_compute_fine'
    )

    fine_state = fields.Selection(
        [
            ('none', 'No Fine'),
            ('unpaid', 'Unpaid'),
            ('paid', 'Paid'),
            ('waived', 'Waived'),
        ],
        string='Fine Status',
        default='none',
        copy=False,
        tracking=True
    )

    fine_paid_date = fields.Date(
        string='Fine Settled On',
        readonly=True,
        copy=False
    )

    last_reminder_date = fields.Date(
        string='Last Reminder',
        readonly=True,
        copy=False
    )

    notes = fields.Text(
        string='Notes'
    )

    # ------------------------------------------------------------------
    # Defaults and computes
    # ------------------------------------------------------------------

    @api.model
    def _default_due_date(self):
        days = self.env['library.settings'].get_settings().loan_days
        return fields.Date.context_today(self) + timedelta(days=days)

    @api.onchange('issue_date')
    def _onchange_issue_date(self):
        if self.issue_date and self.state == 'draft':
            days = self.env['library.settings'].get_settings().loan_days
            self.due_date = self.issue_date + timedelta(days=days)

    @api.depends('due_date', 'state')
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for record in self:
            record.is_overdue = bool(
                record.state == 'issued'
                and record.due_date
                and record.due_date < today
            )

    def _search_is_overdue(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise UserError(_('Unsupported search on the Overdue field.'))
        today = fields.Date.context_today(self)
        wants_overdue = (operator == '=') == value
        if wants_overdue:
            return [('state', '=', 'issued'), ('due_date', '<', today)]
        return ['|', ('state', '!=', 'issued'), ('due_date', '>=', today)]

    @api.depends('due_date', 'return_date', 'state', 'fine_per_day')
    def _compute_fine(self):
        today = fields.Date.context_today(self)

        for record in self:
            record.overdue_days = 0
            record.fine_amount = 0.0

            if record.due_date and record.state in ('issued', 'returned'):
                actual_date = record.return_date or today

                if actual_date > record.due_date:
                    days = (actual_date - record.due_date).days
                    record.overdue_days = days
                    record.fine_amount = days * record.fine_per_day

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------

    @api.constrains('issue_date', 'due_date')
    def _check_dates(self):
        for record in self:
            if record.issue_date and record.due_date:
                if record.due_date < record.issue_date:
                    raise ValidationError(
                        _('Due date cannot be earlier than issue date!')
                    )

    # ------------------------------------------------------------------
    # ORM overrides
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(
                        'library.issue'
                    ) or 'New'
                )

        return super().create(vals_list)

    def write(self, vals):
        if {'book_id', 'member_id'} & set(vals):
            if any(record.state != 'draft' for record in self):
                raise UserError(
                    _('The book and the member can only be changed on draft issues.')
                )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_issued(self):
        if any(record.state == 'issued' for record in self):
            raise UserError(
                _('An issued book cannot be deleted. Return it first.')
            )

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------

    def action_issue(self):
        settings = self.env['library.settings'].get_settings()

        for record in self:
            if record.state != 'draft':
                raise UserError(
                    _('Only draft records can be issued!')
                )

            member = record.member_id
            book = record.book_id

            if member.membership_status != 'active':
                raise UserError(
                    _('This member does not have an active membership!')
                )

            if settings.block_unpaid_fines and member.unpaid_fine > 0:
                raise UserError(
                    _(
                        '%(member)s has unpaid fines of %(amount).2f. '
                        'Collect the fines before issuing more books.',
                        member=member.name,
                        amount=member.unpaid_fine,
                    )
                )

            # Serialise concurrent issues of the same title so the last
            # copy can never be handed out twice.
            self.env.cr.execute(SQL(
                'SELECT id FROM library_book WHERE id = %s FOR UPDATE',
                book.id,
            ))

            on_loan = self.search_count([
                ('book_id', '=', book.id),
                ('state', '=', 'issued'),
            ])
            if on_loan >= book.total_copies:
                raise UserError(
                    _('This book is currently unavailable!')
                )

            member_loans = self.search_count([
                ('member_id', '=', member.id),
                ('state', '=', 'issued'),
            ])
            if member_loans >= settings.max_books_per_member:
                raise UserError(
                    _(
                        '%(member)s already holds %(count)s books, which is '
                        'the maximum allowed.',
                        member=member.name,
                        count=member_loans,
                    )
                )

            already_has_copy = self.search_count([
                ('book_id', '=', book.id),
                ('member_id', '=', member.id),
                ('state', '=', 'issued'),
            ])
            if already_has_copy:
                raise UserError(
                    _('This member already has a copy of this book.')
                )

            record.write({'state': 'issued'})

    def action_return(self):
        today = fields.Date.context_today(self)

        for record in self:
            if record.state != 'issued':
                raise UserError(
                    _('Only issued books can be returned!')
                )

            record.write({
                'return_date': today,
                'state': 'returned',
            })
            record.fine_state = 'unpaid' if record.fine_amount > 0 else 'none'

    def action_renew(self):
        settings = self.env['library.settings'].get_settings()
        today = fields.Date.context_today(self)

        for record in self:
            if record.state != 'issued':
                raise UserError(
                    _('Only issued books can be renewed!')
                )
            if record.due_date < today:
                raise UserError(
                    _('Overdue books must be returned before they can be borrowed again.')
                )
            if record.renew_count >= settings.max_renewals:
                raise UserError(
                    _(
                        'This loan has already been renewed %s times, '
                        'which is the maximum allowed.',
                        record.renew_count,
                    )
                )

            record.write({
                'due_date': record.due_date + timedelta(days=settings.loan_days),
                'renew_count': record.renew_count + 1,
            })

    def action_cancel(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(
                    _('Only draft records can be cancelled!')
                )
            record.state = 'cancelled'

    def action_set_draft(self):
        for record in self:
            if record.state != 'cancelled':
                raise UserError(
                    _('Only cancelled records can be set back to draft!')
                )
            record.state = 'draft'

    def action_collect_fine(self):
        today = fields.Date.context_today(self)

        for record in self:
            if record.state != 'returned' or record.fine_state != 'unpaid':
                raise UserError(
                    _('There is no unpaid fine on this record.')
                )
            record.write({
                'fine_state': 'paid',
                'fine_paid_date': today,
            })

    def action_waive_fine(self):
        if not self.env.user.has_group('ansr_library_management.group_library_manager'):
            raise AccessError(
                _('Only library managers can waive fines.')
            )

        today = fields.Date.context_today(self)

        for record in self:
            if record.fine_state != 'unpaid':
                raise UserError(
                    _('There is no unpaid fine on this record.')
                )
            record.write({
                'fine_state': 'waived',
                'fine_paid_date': today,
            })

    # ------------------------------------------------------------------
    # Scheduled actions
    # ------------------------------------------------------------------

    @api.model
    def _cron_send_overdue_reminders(self):
        """Email members about overdue books, at most once per interval."""
        template = self.env.ref(
            'ansr_library_management.mail_template_library_overdue',
            raise_if_not_found=False,
        )
        if not template:
            return

        settings = self.env['library.settings'].get_settings()
        today = fields.Date.context_today(self)

        overdue = self.search([
            ('state', '=', 'issued'),
            ('due_date', '<', today),
            ('member_id.email', '!=', False),
        ])

        for record in overdue:
            last = record.last_reminder_date
            if last and (today - last).days < settings.reminder_interval_days:
                continue
            template.send_mail(record.id, force_send=False)
            record.last_reminder_date = today
