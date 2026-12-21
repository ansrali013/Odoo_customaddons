from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class MovieTicketShowtime(models.Model):
    _name = 'movie.ticket.showtime'
    _description = 'Movie Showtime'
    _order = 'show_date, start_time'

    _sql_constraints = [
        (
            'showtime_name_unique',
            'UNIQUE(name)',
            'Show reference must be unique.'
        ),
    ]

    name = fields.Char(
        string='Show Reference',
        required=True,
        copy=False,
        readonly=True,
        default='New'
    )

    movie_id = fields.Many2one(
        'movie.ticket.movie',
        string='Movie',
        required=True,
        ondelete='restrict'
    )

    screen_id = fields.Many2one(
        'movie.ticket.screen',
        string='Screen',
        required=True,
        ondelete='restrict'
    )

    product_id = fields.Many2one(
        'product.product',
        string='Ticket Product',
        domain=[('sale_ok', '=', True)],
        help='Select the product used for Sales Orders.'
    )

    show_date = fields.Date(
        string='Show Date',
        required=True
    )

    start_time = fields.Float(
        string='Start Time',
        required=True
    )

    end_time = fields.Float(
        string='End Time',
        required=True
    )

    ticket_price = fields.Monetary(
        string='Ticket Price',
        required=True,
        currency_field='currency_id'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True
    )

    state = fields.Selection(
        [
            ('scheduled', 'Scheduled'),
            ('ongoing', 'Ongoing'),
            ('completed', 'Completed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='scheduled',
        required=True
    )

    active = fields.Boolean(
        default=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code(
                        'movie.ticket.showtime'
                    ) or 'New'
                )

        return super().create(vals_list)

    @api.constrains('start_time', 'end_time', 'ticket_price')
    def _check_showtime_values(self):
        for show in self:
            if not (0 <= show.start_time < 24):
                raise ValidationError(
                    _('Start time must be between 00:00 and 23:59.')
                )

            if not (0 <= show.end_time < 24):
                raise ValidationError(
                    _('End time must be between 00:00 and 23:59.')
                )

            if show.end_time <= show.start_time:
                raise ValidationError(
                    _('End time must be later than start time.')
                )

            if show.ticket_price <= 0:
                raise ValidationError(
                    _('Ticket price must be greater than zero.')
                )

    @api.constrains('screen_id', 'show_date', 'start_time', 'end_time')
    def _check_screen_schedule(self):
        for show in self:
            if not show.screen_id or not show.show_date:
                continue

            overlapping = self.search([
                ('id', '!=', show.id),
                ('screen_id', '=', show.screen_id.id),
                ('show_date', '=', show.show_date),
                ('state', '!=', 'cancelled'),
                ('active', '=', True),
                ('start_time', '<', show.end_time),
                ('end_time', '>', show.start_time),
            ], limit=1)

            if overlapping:
                raise ValidationError(
                    _(
                        'This screen already has another show scheduled '
                        'during the selected time.'
                    )
                )
