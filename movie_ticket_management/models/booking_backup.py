from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class MovieTicketBooking(models.Model):
    _name = 'movie.ticket.booking'
    _description = 'Movie Ticket Booking'
    _order = 'booking_date desc'

    name = fields.Char(
        string='Booking Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New'
    )

    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        ondelete='restrict'
    )

    showtime_id = fields.Many2one(
        'movie.ticket.showtime',
        string='Showtime',
        required=True,
        ondelete='restrict'
    )

    seat_ids = fields.Many2many(
        'movie.ticket.seat',
        string='Seats',
        required=True
    )

    booking_date = fields.Datetime(
        string='Booking Date',
        default=fields.Datetime.now,
        readonly=True
    )

    total_amount = fields.Monetary(
        string='Total Amount',
        compute='_compute_total_amount',
        store=True,
        currency_field='currency_id'
    )

    currency_id = fields.Many2one(
        'res.currency',
        related='showtime_id.currency_id',
        store=True
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Booking Status',
        default='draft',
        required=True
    )

    payment_state = fields.Selection(
        [
            ('unpaid', 'Unpaid'),
            ('paid', 'Paid'),
        ],
        string='Payment Status',
        default='unpaid',
        required=True
    )

    @api.depends('seat_ids', 'showtime_id.ticket_price')
    def _compute_total_amount(self):
        for booking in self:
            booking.total_amount = (
                len(booking.seat_ids) *
                booking.showtime_id.ticket_price
            )

    @api.constrains('seat_ids', 'showtime_id')
    def _check_seat_screen(self):
        for booking in self:
            if booking.showtime_id and booking.seat_ids:
                invalid_seats = booking.seat_ids.filtered(
                    lambda seat:
                    seat.screen_id != booking.showtime_id.screen_id
                )
                if invalid_seats:
                    raise ValidationError(
                        _('Selected seats must belong to the showtime screen.')
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'movie.ticket.booking'
                ) or 'New'
        return super().create(vals_list)