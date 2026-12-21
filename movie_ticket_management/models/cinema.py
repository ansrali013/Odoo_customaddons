from odoo import models, fields


class MovieTicketCinema(models.Model):
    _name = 'movie.ticket.cinema'
    _description = 'Cinema'
    _order = 'name'

    _sql_constraints = [
        (
            'cinema_name_unique',
            'UNIQUE(name)',
            'Cinema name must be unique.'
        ),
    ]

    name = fields.Char(
        string='Cinema Name',
        required=True
    )

    street = fields.Char(
        string='Street Address'
    )

    city = fields.Char(
        string='City'
    )

    phone = fields.Char(
        string='Contact Number'
    )

    email = fields.Char(
        string='Email'
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    description = fields.Text(
        string='Description'
    )
