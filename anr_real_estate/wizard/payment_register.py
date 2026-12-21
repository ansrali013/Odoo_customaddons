from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PaymentRegister(models.TransientModel):
    _name = 'real.estate.payment.register'
    _description = 'Register Rent Payment'

    payment_id = fields.Many2one(
        'real.estate.rent.payment',
        string='Rent Payment',
        required=True,
        readonly=True
    )

    currency_id = fields.Many2one(
        related='payment_id.currency_id'
    )

    remaining_amount = fields.Monetary(
        string='Remaining Amount',
        currency_field='currency_id',
        related='payment_id.remaining_amount'
    )

    amount = fields.Monetary(
        string='Amount Received',
        currency_field='currency_id',
        required=True
    )

    payment_date = fields.Date(
        string='Payment Date',
        required=True,
        default=fields.Date.context_today
    )

    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('cheque', 'Cheque'),
        ('online', 'Online Payment'),
    ], string='Payment Method', required=True, default='cash')

    note = fields.Char(string='Note')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        payment = self.env['real.estate.rent.payment'].browse(values.get('payment_id'))
        if payment.exists() and 'amount' in fields_list:
            values['amount'] = payment.remaining_amount
        return values

    def action_confirm(self):
        self.ensure_one()
        payment = self.payment_id

        if payment.state not in ('draft', 'partial'):
            raise UserError(_('This rent can no longer receive a payment.'))
        if self.amount <= 0:
            raise UserError(_('The amount received must be greater than zero.'))
        if self.amount > payment.remaining_amount:
            raise UserError(
                _('The amount cannot be more than the remaining %.2f.', payment.remaining_amount)
            )

        payment._apply_payment(
            self.amount,
            self.payment_date,
            self.payment_method,
            self.note,
        )
        return {'type': 'ir.actions.act_window_close'}
