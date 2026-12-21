from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class LibrarySettings(models.Model):
    """Single record holding the library's lending rules."""

    _name = 'library.settings'
    _description = 'Library Rules'

    name = fields.Char(default='Library Rules', readonly=True)

    loan_days = fields.Integer(
        string='Loan Period (Days)',
        default=14,
        required=True,
        help='Default number of days a book can be borrowed.',
    )
    max_books_per_member = fields.Integer(
        string='Maximum Books per Member',
        default=3,
        required=True,
        help='How many books one member can hold at the same time.',
    )
    max_renewals = fields.Integer(
        string='Maximum Renewals per Loan',
        default=2,
        required=True,
    )
    fine_per_day = fields.Float(
        string='Fine per Overdue Day',
        default=10.0,
        required=True,
        help='Default fine charged for every day a book is overdue.',
    )
    block_unpaid_fines = fields.Boolean(
        string='Block Borrowing with Unpaid Fines',
        default=True,
        help='Members with unpaid fines cannot borrow more books.',
    )
    reminder_interval_days = fields.Integer(
        string='Days Between Overdue Reminders',
        default=7,
        required=True,
    )

    @api.constrains(
        'loan_days',
        'max_books_per_member',
        'max_renewals',
        'fine_per_day',
        'reminder_interval_days',
    )
    def _check_values(self):
        for record in self:
            if (
                record.loan_days < 1
                or record.max_books_per_member < 1
                or record.reminder_interval_days < 1
            ):
                raise ValidationError(
                    _('Loan period, maximum books and reminder interval must be at least 1.')
                )
            if record.max_renewals < 0 or record.fine_per_day < 0:
                raise ValidationError(
                    _('Renewals and fine per day cannot be negative.')
                )

    @api.model
    def get_settings(self):
        """Return the single settings record, creating it when missing."""
        settings = self.sudo().search([], limit=1)
        return settings or self.sudo().create({})
