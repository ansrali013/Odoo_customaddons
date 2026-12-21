from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class MovieTicketScreen(models.Model):
    _name = 'movie.ticket.screen'
    _description = 'Cinema Screen'
    _order = 'name'

    _sql_constraints = [
        (
            'screen_name_cinema_unique',
            'UNIQUE(name, cinema_id)',
            'Screen name must be unique within a cinema.'
        ),
    ]

    name = fields.Char(
        string='Screen Name',
        required=True
    )

    cinema_id = fields.Many2one(
        'movie.ticket.cinema',
        string='Cinema',
        required=True,
        ondelete='restrict'
    )

    screen_type = fields.Selection(
        [
            ('2d', '2D'),
            ('3d', '3D'),
            ('imax', 'IMAX'),
            ('4dx', '4DX'),
        ],
        string='Screen Type',
        default='2d',
        required=True
    )

    capacity = fields.Integer(
        string='Seating Capacity',
        required=True
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    @api.constrains('capacity')
    def _check_capacity(self):
        for screen in self:
            if screen.capacity <= 0:
                raise ValidationError(
                    _('Screen capacity must be greater than zero.')
                )

            active_seats = self.env['movie.ticket.seat'].search_count([
                ('screen_id', '=', screen.id),
                ('active', '=', True),
            ])

            if active_seats > screen.capacity:
                raise ValidationError(
                    _(
                        'Screen capacity cannot be less than '
                        'the number of active seats (%s).'
                    ) % active_seats
                )
