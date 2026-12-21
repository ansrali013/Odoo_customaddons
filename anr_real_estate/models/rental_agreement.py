import calendar

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class RentalAgreement(models.Model):
    _name = 'real.estate.rental.agreement'
    _description = 'Rental Agreement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(
        string='Agreement Reference',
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

    tenant_id = fields.Many2one(
        'real.estate.tenant',
        string='Tenant',
        required=True,
        tracking=True
    )

    owner_id = fields.Many2one(
        related='property_id.owner_id',
        string='Property Owner',
        store=True
    )

    start_date = fields.Date(
        string='Start Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True
    )

    end_date = fields.Date(
        string='End Date',
        required=True,
        tracking=True
    )

    duration_months = fields.Integer(
        string='Duration (Months)',
        compute='_compute_duration_months'
    )

    monthly_rent = fields.Monetary(
        string='Monthly Rent',
        currency_field='currency_id',
        required=True,
        tracking=True
    )

    security_deposit = fields.Monetary(
        string='Security Deposit',
        currency_field='currency_id'
    )

    deposit_state = fields.Selection([
        ('pending', 'Not Received'),
        ('received', 'Held'),
        ('refunded', 'Refunded'),
    ], string='Deposit Status', default='pending', copy=False, tracking=True)

    payment_day = fields.Integer(
        string='Payment Due Day',
        default=1
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('running', 'Running'),
        ('expired', 'Expired'),
        ('terminated', 'Terminated'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    termination_date = fields.Date(
        string='Terminated On',
        readonly=True,
        copy=False
    )

    previous_agreement_id = fields.Many2one(
        'real.estate.rental.agreement',
        string='Renewal Of',
        readonly=True,
        copy=False
    )

    payment_ids = fields.One2many(
        'real.estate.rent.payment',
        'agreement_id',
        string='Rent Payments'
    )

    payment_count = fields.Integer(
        string='Rent Instalments',
        compute='_compute_payment_stats'
    )
    total_due = fields.Monetary(
        string='Total Rent Due',
        currency_field='currency_id',
        compute='_compute_payment_stats'
    )
    total_paid = fields.Monetary(
        string='Total Paid',
        currency_field='currency_id',
        compute='_compute_payment_stats'
    )
    balance = fields.Monetary(
        string='Balance',
        currency_field='currency_id',
        compute='_compute_payment_stats'
    )
    overdue_amount = fields.Monetary(
        string='Overdue Amount',
        currency_field='currency_id',
        compute='_compute_payment_stats'
    )
    next_due_date = fields.Date(
        string='Next Due Date',
        compute='_compute_payment_stats'
    )

    notes = fields.Text(string='Additional Notes')

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @staticmethod
    def _months_between(start, end):
        """Whole months covered by the period start..end (inclusive)."""
        delta = relativedelta(end + relativedelta(days=1), start)
        months = delta.years * 12 + delta.months
        return months + (1 if delta.days > 0 else 0)

    @api.depends('start_date', 'end_date')
    def _compute_duration_months(self):
        for record in self:
            if record.start_date and record.end_date and record.end_date > record.start_date:
                record.duration_months = self._months_between(
                    record.start_date, record.end_date
                )
            else:
                record.duration_months = 0

    @api.depends(
        'payment_ids.amount_due',
        'payment_ids.amount_paid',
        'payment_ids.state',
        'payment_ids.due_date',
    )
    def _compute_payment_stats(self):
        today = fields.Date.context_today(self)
        for record in self:
            valid = record.payment_ids.filtered(lambda p: p.state != 'cancelled')
            pending = valid.filtered(lambda p: p.state in ('draft', 'partial'))
            upcoming = pending.filtered(lambda p: p.due_date >= today).sorted('due_date')

            record.payment_count = len(valid)
            record.total_due = sum(valid.mapped('amount_due'))
            record.total_paid = sum(valid.mapped('amount_paid'))
            record.balance = record.total_due - record.total_paid
            record.overdue_amount = sum(
                p.remaining_amount for p in pending if p.due_date < today
            )
            record.next_due_date = upcoming[:1].due_date if upcoming else False

    # ------------------------------------------------------------------
    # Constraints and ORM
    # ------------------------------------------------------------------

    @api.constrains('start_date', 'end_date', 'monthly_rent',
                    'security_deposit', 'payment_day')
    def _check_agreement_values(self):
        for record in self:
            if record.start_date and record.end_date:
                if record.end_date <= record.start_date:
                    raise ValidationError(
                        _('End date must be after start date!')
                    )

            if record.monthly_rent < 0 or record.security_deposit < 0:
                raise ValidationError(
                    _('Rent and security deposit cannot be negative!')
                )

            if not 1 <= record.payment_day <= 31:
                raise ValidationError(
                    _('Payment day must be between 1 and 31!')
                )

    @api.constrains('property_id', 'start_date', 'end_date', 'state')
    def _check_overlap(self):
        for record in self:
            if record.state not in ('confirmed', 'running'):
                continue
            clash = self.search([
                ('id', '!=', record.id),
                ('property_id', '=', record.property_id.id),
                ('state', 'in', ('confirmed', 'running')),
                ('start_date', '<=', record.end_date),
                ('end_date', '>=', record.start_date),
            ], limit=1)
            if clash:
                raise ValidationError(
                    _(
                        'This property already has an active agreement (%(ref)s) '
                        'that overlaps these dates.',
                        ref=clash.name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'real.estate.rental.agreement'
                ) or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_active(self):
        if any(record.state not in ('draft', 'cancelled') for record in self):
            raise UserError(
                _('Only draft or cancelled agreements can be deleted.')
            )

    @api.onchange('property_id')
    def _onchange_property_id(self):
        if self.property_id and not self.monthly_rent:
            self.monthly_rent = self.property_id.rent_price

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------

    def action_confirm(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft agreements can be confirmed!'))

            prop = record.property_id
            if prop.property_status == 'sold':
                raise UserError(_('A sold property cannot be rented!'))
            if prop.property_for == 'sale':
                raise UserError(
                    _('This property is offered for sale only. Change its purpose to rent it out.')
                )

            record.state = 'confirmed'
            prop._refresh_status()

    def action_start(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.state != 'confirmed':
                raise UserError(_('Only confirmed agreements can be started!'))
            if record.start_date > today:
                raise UserError(
                    _('This agreement starts on %s and cannot be started earlier.', record.start_date)
                )
            record.state = 'running'

    def action_terminate(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.state != 'running':
                raise UserError(_('Only running agreements can be terminated!'))
            record.write({
                'state': 'terminated',
                'termination_date': today,
            })
            record.property_id._refresh_status()

    def action_expire(self):
        for record in self:
            if record.state != 'running':
                raise UserError(_('Only running agreements can expire!'))
            record.state = 'expired'
            record.property_id._refresh_status()

    def action_cancel(self):
        for record in self:
            if record.state not in ('draft', 'confirmed'):
                raise UserError(
                    _('Only draft or confirmed agreements can be cancelled. '
                      'Use Terminate for a running agreement.')
                )
            if any(p.amount_paid > 0 for p in record.payment_ids):
                raise UserError(
                    _('Rent has already been received for this agreement, so it cannot be cancelled.')
                )
            record.payment_ids.filtered(
                lambda p: p.state != 'cancelled'
            ).write({'state': 'cancelled'})
            record.state = 'cancelled'
            record.property_id._refresh_status()

    def action_renew(self):
        self.ensure_one()
        if self.state not in ('running', 'expired'):
            raise UserError(
                _('Only running or expired agreements can be renewed!')
            )

        length = relativedelta(self.end_date, self.start_date)
        new_start = self.end_date + relativedelta(days=1)
        new_end = new_start + length

        renewal = self.copy({
            'start_date': new_start,
            'end_date': new_end,
            'previous_agreement_id': self.id,
            'deposit_state': self.deposit_state if self.deposit_state == 'received' else 'pending',
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Renewed Agreement'),
            'res_model': self._name,
            'res_id': renewal.id,
            'view_mode': 'form',
        }

    def action_receive_deposit(self):
        for record in self:
            if record.state not in ('confirmed', 'running'):
                raise UserError(
                    _('The deposit can only be received on a confirmed or running agreement.')
                )
            if record.deposit_state != 'pending':
                raise UserError(_('The deposit has already been received.'))
            record.deposit_state = 'received'

    def action_refund_deposit(self):
        for record in self:
            if record.state not in ('expired', 'terminated', 'cancelled'):
                raise UserError(
                    _('The deposit can only be refunded after the agreement has ended.')
                )
            if record.deposit_state != 'received':
                raise UserError(_('There is no deposit to refund.'))
            record.deposit_state = 'refunded'

    def action_generate_schedule(self):
        """Create one rent instalment per month of the agreement.

        The first instalment falls due on the start date, the following ones
        on the payment day of each later month. Existing instalments are kept.
        """
        Payment = self.env['real.estate.rent.payment']
        for record in self:
            if record.state not in ('confirmed', 'running'):
                raise UserError(
                    _('Confirm the agreement before generating its rent schedule.')
                )

            if record.monthly_rent <= 0:
                raise UserError(
                    _('Enter a monthly rent greater than zero before generating the rent schedule.')
                )

            existing = set(
                record.payment_ids.filtered(lambda p: p.state != 'cancelled').mapped('due_date')
            )
            vals_list = []
            for index in range(record.duration_months):
                month = record.start_date + relativedelta(months=index)
                if index == 0:
                    due = record.start_date
                else:
                    last_day = calendar.monthrange(month.year, month.month)[1]
                    due = month.replace(day=min(record.payment_day, last_day))
                if due > record.end_date or due in existing:
                    continue
                vals_list.append({
                    'agreement_id': record.id,
                    'due_date': due,
                    'amount_due': record.monthly_rent,
                })

            if vals_list:
                Payment.create(vals_list)

    # ------------------------------------------------------------------
    # Smart buttons
    # ------------------------------------------------------------------

    def action_view_payments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rent of %s', self.name),
            'res_model': 'real.estate.rent.payment',
            'view_mode': 'list,form',
            'domain': [('agreement_id', '=', self.id)],
            'context': {'default_agreement_id': self.id},
        }

    # ------------------------------------------------------------------
    # Scheduled actions
    # ------------------------------------------------------------------

    @api.model
    def _cron_update_agreements(self):
        """Start agreements that have begun and expire those that have ended."""
        today = fields.Date.context_today(self)

        to_start = self.search([
            ('state', '=', 'confirmed'),
            ('start_date', '<=', today),
        ])
        to_start.write({'state': 'running'})

        to_expire = self.search([
            ('state', '=', 'running'),
            ('end_date', '<', today),
        ])
        to_expire.write({'state': 'expired'})

        (to_start | to_expire).mapped('property_id')._refresh_status()
