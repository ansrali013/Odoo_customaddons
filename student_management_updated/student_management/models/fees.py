from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class StudentFee(models.Model):
    _name = 'student.fee'
    _description = 'Student Fee'
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Fee Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New',
    )

    fee_type = fields.Selection(
        [
            ('regular', 'Regular Fee'),
            ('late_fine', 'Late Fine'),
        ],
        string='Fee Type',
        default='regular',
        required=True,
        copy=False,
    )

    late_fine_month = fields.Date(
        string='Late Fine Month',
        copy=False,
        index=True,
    )

    student_id = fields.Many2one(
        'student.student',
        string='Student',
        required=True,
        ondelete='restrict',
    )

    partner_id = fields.Many2one(
        'res.partner',
        string='Invoice Customer',
        required=True,
    )

    date = fields.Date(
        string='Fee Date',
        required=True,
        default=fields.Date.context_today,
    )

    due_date = fields.Date(
        string='Due Date',
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        required=True,
        default=lambda self: self.env.company.currency_id,
    )

    amount = fields.Monetary(
        string='Fee Amount',
        currency_field='currency_id',
        required=True,
    )

    invoice_id = fields.Many2one(
        'account.move',
        string='Invoice',
        readonly=True,
        copy=False,
    )

    payment_status = fields.Selection(
        [
            ('draft', 'Draft'),
            ('unpaid', 'Unpaid'),
            ('partial', 'Partial'),
            ('paid', 'Paid'),
        ],
        string='Payment Status',
        compute='_compute_payment_status',
        store=True,
    )

    amount_paid = fields.Monetary(
        string='Amount Paid',
        currency_field='currency_id',
        compute='_compute_payment_status',
        store=True,
    )

    amount_due = fields.Monetary(
        string='Amount Due',
        currency_field='currency_id',
        compute='_compute_payment_status',
        store=True,
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('invoiced', 'Invoice Created'),
            ('cancelled', 'Cancelled'),
        ],
        string='State',
        default='draft',
        required=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('student.fee')
                    or 'New'
                )

            if vals.get('student_id') and not vals.get('partner_id'):
                student = self.env['student.student'].browse(
                    vals['student_id']
                )
                vals['partner_id'] = self._get_student_partner(
                    student
                ).id

        return super().create(vals_list)

    @api.constrains('amount')
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(
                    _('Fee amount must be greater than zero.')
                )

    @api.onchange('student_id')
    def _onchange_student_id(self):
        if self.student_id:
            self.partner_id = self._get_student_partner(
                self.student_id
            )
            self.currency_id = self.env.company.currency_id

            if 'agreed_fee' in self.student_id._fields:
                self.amount = self.student_id.agreed_fee
                if self.student_id.currency_id:
                    self.currency_id = self.student_id.currency_id

    def _get_student_partner(self, student):
        """Find or create the contact used for the student invoice."""
        partner = self.env['res.partner']

        if student.email:
            partner = self.env['res.partner'].search(
                [('email', '=', student.email)],
                limit=1,
            )

        if not partner:
            partner = self.env['res.partner'].create({
                'name': student.name,
                'email': student.email or False,
                'phone': student.phone or False,
                'type': 'contact',
            })

        return partner

    @api.depends(
        'state',
        'amount',
        'invoice_id',
        'invoice_id.state',
        'invoice_id.payment_state',
        'invoice_id.amount_residual',
        'invoice_id.amount_total',
    )
    def _compute_payment_status(self):
        for rec in self:
            invoice = rec.invoice_id

            if (
                rec.state == 'draft'
                or not invoice
                or invoice.state == 'draft'
            ):
                rec.payment_status = 'draft'
                rec.amount_paid = 0.0
                rec.amount_due = rec.amount

            elif invoice.state == 'cancel':
                rec.payment_status = 'unpaid'
                rec.amount_paid = 0.0
                rec.amount_due = rec.amount

            else:
                rec.amount_due = invoice.amount_residual
                rec.amount_paid = (
                    invoice.amount_total - invoice.amount_residual
                )

                if invoice.payment_state == 'paid':
                    rec.payment_status = 'paid'
                elif rec.amount_paid > 0:
                    rec.payment_status = 'partial'
                else:
                    rec.payment_status = 'unpaid'

    def action_create_invoice(self):
        self.ensure_one()

        if self.state != 'draft':
            raise UserError(
                _('Only draft fee records can create an invoice.')
            )

        if self.invoice_id:
            raise UserError(
                _('An invoice already exists for this fee.')
            )

        if not self.partner_id:
            raise UserError(
                _('Please select an invoice customer first.')
            )

        income_account = self.env['account.account'].search([
            ('account_type', '=', 'income'),
            ('company_ids', 'in', [self.env.company.id]),
        ], limit=1)

        if not income_account:
            raise UserError(_(
                'No income account was found for this company. '
                'Please configure an income account in Invoicing '
                'or Accounting before creating the invoice.'
            ))

        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_id.id,
            'invoice_date': self.date,
            'invoice_date_due': self.due_date or self.date,
            'currency_id': self.currency_id.id,
            'invoice_line_ids': [
                (0, 0, {
                    'name': 'Student Fee - %s' % self.student_id.name,
                    'quantity': 1,
                    'price_unit': self.amount,
                    'account_id': income_account.id,
                })
            ],
        })

        self.write({
            'invoice_id': invoice.id,
            'state': 'invoiced',
        })

        return {
            'type': 'ir.actions.act_window',
            'name': _('Student Fee Invoice'),
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': invoice.id,
            'target': 'current',
        }

    def action_view_invoice(self):
        self.ensure_one()

        if not self.invoice_id:
            raise UserError(
                _('No invoice exists for this fee yet.')
            )

        return {
            'type': 'ir.actions.act_window',
            'name': _('Student Fee Invoice'),
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.invoice_id.id,
            'target': 'current',
        }
