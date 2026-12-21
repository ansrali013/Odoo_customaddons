from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class MovieTicketSeat(models.Model):
    _name = 'movie.ticket.seat'
    _description = 'Cinema Seat'
    _order = 'screen_id, row, name'

    _sql_constraints = [
        (
            'seat_name_screen_unique',
            'UNIQUE(name, screen_id)',
            'Seat number must be unique within a screen.'
        ),
    ]

    name = fields.Char(
        string='Seat Number',
        required=True
    )

    screen_id = fields.Many2one(
        'movie.ticket.screen',
        string='Screen',
        required=True,
        ondelete='restrict'
    )

    row = fields.Char(
        string='Row',
        required=True
    )

    seat_type = fields.Selection(
        [
            ('standard', 'Standard'),
            ('premium', 'Premium'),
            ('vip', 'VIP'),
        ],
        string='Seat Category',
        default='standard',
        required=True
    )

    price_extra = fields.Monetary(
        string='Extra Price',
        currency_field='currency_id',
        default=0.0
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    @api.constrains('price_extra')
    def _check_price_extra(self):
        for seat in self:
            if seat.price_extra < 0:
                raise ValidationError(
                    _('Seat extra price cannot be negative.')
                )

    @api.constrains('screen_id', 'active')
    def _check_screen_capacity(self):
        for seat in self:
            if not seat.screen_id or not seat.active:
                continue

            active_seats = self.search_count([
                ('screen_id', '=', seat.screen_id.id),
                ('active', '=', True),
            ])

            if active_seats > seat.screen_id.capacity:
                raise ValidationError(
                    _(
                        'Screen capacity exceeded! '
                        'Maximum capacity is %s seats.'
                    ) % seat.screen_id.capacity
                )
