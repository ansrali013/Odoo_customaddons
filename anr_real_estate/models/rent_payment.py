from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class RentPayment(models.Model):
    _name = 'real.estate.rent.payment'
    _description = 'Rent Payment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'due_date desc, id desc'

    name = fields.Char(
        string='Payment Reference',
        readonly=True,
        copy=False,
        default='New'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id'
    )

    agreement_id = fields.Many2one(
        'real.estate.rental.agreement',
        string='Rental Agreement',
        required=True,
        tracking=True
    )

    property_id = fields.Many2one(
        related='agreement_id.property_id',
        string='Property',
        store=True
    )

    tenant_id = fields.Many2one(
        related='agreement_id.tenant_id',
        string='Tenant',
        store=True
    )

    due_date = fields.Date(
        string='Due Date',
        required=True
    )

    payment_date = fields.Date(
        string='Last Payment Date',
        readonly=True,
        copy=False
    )

    amount_due = fields.Monetary(
        string='Amount Due',
        currency_field='currency_id',
        required=True
    )

    amount_paid = fields.Monetary(
        string='Amount Paid',
        currency_field='currency_id',
        readonly=True,
        copy=False
    )

    remaining_amount = fields.Monetary(
        string='Remaining Amount',
        currency_field='currency_id',
        compute='_compute_remaining_amount',
        store=True
    )

    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('cheque', 'Cheque'),
        ('online', 'Online Payment'),
    ], string='Payment Method', readonly=True, copy=False)

    state = fields.Selection([
        ('draft', 'Pending'),
        ('partial', 'Partially Paid'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    ], string='Payment Status', default='draft', tracking=True, copy=False)

    is_overdue = fields.Boolean(
        string='Overdue',
        compute='_compute_is_overdue',
        search='_search_is_overdue'
    )

    days_overdue = fields.Integer(
        string='Days Overdue',
        compute='_compute_is_overdue'
    )

    last_reminder_date = fields.Date(
        string='Last Reminder',
        readonly=True,
        copy=False
    )

    notes = fields.Text(string='Notes')

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.depends('amount_due', 'amount_paid')
    def _compute_remaining_amount(self):
        for record in self:
            record.remaining_amount = record.amount_due - record.amount_paid

    @api.depends('due_date', 'state')
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for record in self:
            overdue = bool(
                record.state in ('draft', 'partial')
                and record.due_date
                and record.due_date < today
            )
            record.is_overdue = overdue
            record.days_overdue = (today - record.due_date).days if overdue else 0

    def _search_is_overdue(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise UserError(_('Unsupported search on the Overdue field.'))
        today = fields.Date.context_today(self)
        wants_overdue = (operator == '=') == value
        if wants_overdue:
            return [('state', 'in', ('draft', 'partial')), ('due_date', '<', today)]
        return ['|', ('state', 'not in', ('draft', 'partial')), ('due_date', '>=', today)]

    # ------------------------------------------------------------------
    # Constraints and ORM
    # ------------------------------------------------------------------

    @api.constrains('amount_due', 'amount_paid')
    def _check_payment_amounts(self):
        for record in self:
            if record.amount_due <= 0:
                raise ValidationError(
                    _('Amount due must be greater than zero!')
                )

            if record.amount_paid < 0:
                raise ValidationError(
                    _('Amount paid cannot be negative!')
                )

            if record.amount_paid > record.amount_due:
                raise ValidationError(
                    _('Amount paid cannot exceed amount due!')
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'real.estate.rent.payment'
                ) or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_paid(self):
        if any(record.amount_paid > 0 for record in self):
            raise UserError(
                _('A payment that has received money cannot be deleted.')
            )

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------

    def action_register_payment(self):
        self.ensure_one()
        if self.state not in ('draft', 'partial'):
            raise UserError(
                _('Only pending or partially paid rent can receive a payment.')
            )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Register Payment'),
            'res_model': 'real.estate.payment.register',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payment_id': self.id},
        }

    def _apply_payment(self, amount, payment_date, method, note=False):
        """Add a received amount and move the record to the right state."""
        self.ensure_one()
        new_paid = self.amount_paid + amount
        self.write({
            'amount_paid': new_paid,
            'payment_date': payment_date,
            'payment_method': method,
            'state': 'paid' if new_paid >= self.amount_due else 'partial',
        })
        method_label = dict(self._fields['payment_method'].selection).get(method, method)
        body = _(
            'Payment of %(amount).2f received by %(method)s on %(date)s.',
            amount=amount,
            method=method_label,
            date=payment_date,
        )
        if note:
            body = f'{body} {note}'
        self.message_post(body=body)

    def action_cancel(self):
        for record in self:
            if record.amount_paid > 0:
                raise UserError(
                    _('Money has already been received for this rent, so it cannot be cancelled.')
                )
            if record.state == 'cancelled':
                raise UserError(_('This payment is already cancelled.'))
            record.state = 'cancelled'

    def action_set_pending(self):
        for record in self:
            if record.state != 'cancelled':
                raise UserError(_('Only cancelled payments can be set back to pending.'))
            record.state = 'draft'

    # ------------------------------------------------------------------
    # Scheduled actions
    # ------------------------------------------------------------------

    @api.model
    def _cron_send_rent_reminders(self):
        """Email tenants about overdue rent, at most once a week per instalment."""
        template = self.env.ref(
            'anr_real_estate.mail_template_rent_overdue',
            raise_if_not_found=False,
        )
        if not template:
            return

        today = fields.Date.context_today(self)
        overdue = self.search([
            ('state', 'in', ('draft', 'partial')),
            ('due_date', '<', today),
            ('tenant_id.email', '!=', False),
        ])
        for record in overdue:
            last = record.last_reminder_date
            if last and (today - last).days < 7:
                continue
            template.send_mail(record.id, force_send=False)
            record.last_reminder_date = today
