from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class MovieTicket(models.Model):
    _name = 'movie.ticket.ticket'
    _description = 'Movie Ticket'
    _order = 'create_date desc'

    _sql_constraints = [
        (
            'ticket_name_unique',
            'UNIQUE(name)',
            'Ticket number must be unique.'
        ),
        (
            'booking_seat_unique',
            'UNIQUE(booking_id, seat_id)',
            'A seat can have only one ticket per booking.'
        ),
    ]

    name = fields.Char(
        string='Ticket Number',
        required=True,
        copy=False,
        readonly=True,
        default='New'
    )

    booking_id = fields.Many2one(
        'movie.ticket.booking',
        string='Booking',
        required=True,
        ondelete='restrict'
    )

    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        related='booking_id.partner_id',
        store=True
    )

    showtime_id = fields.Many2one(
        'movie.ticket.showtime',
        string='Showtime',
        related='booking_id.showtime_id',
        store=True
    )

    seat_id = fields.Many2one(
        'movie.ticket.seat',
        string='Seat',
        required=True,
        ondelete='restrict'
    )

    ticket_price = fields.Monetary(
        string='Ticket Price',
        compute='_compute_ticket_price',
        store=True,
        currency_field='currency_id'
    )

    currency_id = fields.Many2one(
        'res.currency',
        related='booking_id.currency_id',
        store=True
    )

    state = fields.Selection(
        [
            ('valid', 'Valid'),
            ('used', 'Used'),
            ('cancelled', 'Cancelled'),
        ],
        string='Ticket Status',
        default='valid',
        required=True,
        readonly=True
    )

    check_in_time = fields.Datetime(
        string='Check-in Time',
        readonly=True
    )

    @api.depends(
        'booking_id.showtime_id.ticket_price',
        'seat_id.price_extra'
    )
    def _compute_ticket_price(self):
        for ticket in self:
            ticket.ticket_price = (
                ticket.booking_id.showtime_id.ticket_price
                + ticket.seat_id.price_extra
            )

    @api.constrains('booking_id', 'seat_id')
    def _check_ticket_details(self):
        for ticket in self:
            if ticket.booking_id and ticket.seat_id:

                if ticket.booking_id.state != 'confirmed':
                    raise ValidationError(
                        _('Tickets can only be created for confirmed bookings.')
                    )

                if (
                    ticket.seat_id.screen_id
                    != ticket.booking_id.showtime_id.screen_id
                ):
                    raise ValidationError(
                        _('Ticket seat must belong to the showtime screen.')
                    )

                if ticket.seat_id not in ticket.booking_id.seat_ids:
                    raise ValidationError(
                        _('Ticket seat must be selected in the booking.')
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(
                        'movie.ticket.ticket'
                    ) or 'New'
                )

        return super().create(vals_list)

    def write(self, vals):
        protected_fields = {
            'state',
            'check_in_time',
            'booking_id',
            'seat_id',
            'name',
        }

        if protected_fields.intersection(vals):
            raise ValidationError(
                _(
                    'Ticket details can only be changed '
                    'through authorized actions.'
                )
            )

        return super().write(vals)

    def action_check_in(self):
        for ticket in self:
            if ticket.state != 'valid':
                raise ValidationError(
                    _('Only valid tickets can be checked in.')
                )

            super(MovieTicket, ticket).write({
                'state': 'used',
                'check_in_time': fields.Datetime.now(),
            })

        return True

    def action_cancel(self):
        for ticket in self:
            if ticket.state == 'used':
                raise ValidationError(
                    _('A checked-in ticket cannot be cancelled.')
                )

            if ticket.state == 'cancelled':
                continue

            super(MovieTicket, ticket).write({
                'state': 'cancelled',
            })

        return True

    def unlink(self):
        if any(ticket.state != 'cancelled' for ticket in self):
            raise ValidationError(
                _('Only cancelled tickets can be deleted.')
            )

        return super().unlink()
