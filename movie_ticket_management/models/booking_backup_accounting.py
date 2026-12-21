from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class MovieTicketBooking(models.Model):
    _name = 'movie.ticket.booking'
    _description = 'Movie Ticket Booking'
    _order = 'booking_date desc'

    _sql_constraints = [
        (
            'booking_name_unique',
            'UNIQUE(name)',
            'Booking reference must be unique.'
        ),
    ]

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

    sale_order_id = fields.Many2one(
        'sale.order',
        string='Sales Order',
        readonly=True,
        copy=False,
        ondelete='restrict'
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

    ticket_ids = fields.One2many(
        'movie.ticket.ticket',
        'booking_id',
        string='Tickets'
    )

    @api.depends(
        'seat_ids',
        'showtime_id.ticket_price',
        'seat_ids.price_extra'
    )
    def _compute_total_amount(self):
        for booking in self:
            base_price = booking.showtime_id.ticket_price
            extra_price = sum(
                booking.seat_ids.mapped('price_extra')
            )

            booking.total_amount = (
                len(booking.seat_ids) * base_price
                + extra_price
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

    def _check_seat_availability(self):
        for booking in self:
            if not booking.showtime_id or not booking.seat_ids:
                raise ValidationError(
                    _('Please select a showtime and at least one seat.')
                )

            self.env.cr.execute(
                """
                SELECT id
                FROM movie_ticket_showtime
                WHERE id = %s
                FOR UPDATE
                """,
                [booking.showtime_id.id]
            )

            if not self.env.cr.fetchone():
                raise ValidationError(
                    _('The selected showtime no longer exists.')
                )

            self.env['movie.ticket.booking'].invalidate_model(
                ['state', 'showtime_id', 'seat_ids']
            )

            existing_bookings = self.search([
                ('id', '!=', booking.id),
                ('showtime_id', '=', booking.showtime_id.id),
                ('state', '=', 'confirmed'),
            ])

            reserved_seats = existing_bookings.mapped('seat_ids')
            unavailable_seats = booking.seat_ids & reserved_seats

            if unavailable_seats:
                seat_names = ', '.join(
                    unavailable_seats.mapped('name')
                )

                raise ValidationError(
                    _('These seats are already booked: %s') % seat_names
                )

            booking._check_seat_screen()

    def _create_sale_order(self):
        for booking in self:
            if booking.sale_order_id:
                continue

            showtime = booking.showtime_id
            product = showtime.product_id

            if not product:
                raise ValidationError(
                    _(
                        'Please select a Ticket Product in the Showtime '
                        'before confirming this booking.'
                    )
                )

            if not product.sale_ok:
                raise ValidationError(
                    _('The selected Ticket Product cannot be sold.')
                )

            seat_names = ', '.join(
                booking.seat_ids.mapped('name')
            )

            order = self.env['sale.order'].create({
                'partner_id': booking.partner_id.id,
                'origin': booking.name,
                'order_line': [
                    (0, 0, {
                        'product_id': product.id,
                        'name': (
                            '%s - %s - Seats: %s'
                            % (
                                showtime.movie_id.name,
                                showtime.name,
                                seat_names
                            )
                        ),
                        'product_uom_qty': len(booking.seat_ids),
                        'price_unit': showtime.ticket_price,
                    })
                ],
            })

            # Link the Sales Order while bypassing the custom write restriction.
            super(MovieTicketBooking, booking).write({
                'sale_order_id': order.id,
            })

    def action_confirm(self):
        for booking in self:
            if booking.state != 'draft':
                raise ValidationError(
                    _('Only draft bookings can be confirmed.')
                )

            booking._check_seat_availability()

            super(MovieTicketBooking, booking).write({
                'state': 'confirmed',
            })

            ticket_values = [
                {
                    'booking_id': booking.id,
                    'seat_id': seat.id,
                }
                for seat in booking.seat_ids
            ]

            if ticket_values:
                self.env['movie.ticket.ticket'].create(
                    ticket_values
                )

            booking._create_sale_order()

        return True

    def action_cancel(self):
        for booking in self:
            if booking.state == 'cancelled':
                continue

            if booking.state != 'confirmed':
                raise ValidationError(
                    _('Only confirmed bookings can be cancelled.')
                )

            used_tickets = booking.ticket_ids.filtered(
                lambda ticket: ticket.state == 'used'
            )

            if used_tickets:
                raise ValidationError(
                    _('A booking with checked-in tickets cannot be cancelled.')
                )

            valid_tickets = booking.ticket_ids.filtered(
                lambda ticket: ticket.state == 'valid'
            )

            valid_tickets.action_cancel()

            super(MovieTicketBooking, booking).write({
                'state': 'cancelled',
            })

        return True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(
                        'movie.ticket.booking'
                    ) or 'New'
                )

        return super().create(vals_list)

    def write(self, vals):
        if 'state' in vals:
            raise ValidationError(
                _('Please use the Confirm or Cancel button.')
            )

        if 'sale_order_id' in vals:
            raise ValidationError(
                _('Sales Order can only be linked through booking confirmation.')
            )

        if 'seat_ids' in vals or 'showtime_id' in vals:
            if any(
                booking.state in ('confirmed', 'cancelled')
                for booking in self
            ):
                raise ValidationError(
                    _(
                        'Seats and showtime cannot be changed '
                        'after confirmation or cancellation.'
                    )
                )

        return super().write(vals)

    def unlink(self):
        if any(
            booking.state in ('confirmed', 'cancelled')
            for booking in self
        ):
            raise ValidationError(
                _('Confirmed or cancelled bookings cannot be deleted.')
            )

        return super().unlink()
