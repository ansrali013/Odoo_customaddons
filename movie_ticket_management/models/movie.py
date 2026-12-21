from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class MovieTicketMovie(models.Model):
    _name = 'movie.ticket.movie'
    _description = 'Movie'
    _order = 'name'

    _sql_constraints = [
        (
            'movie_name_unique',
            'UNIQUE(name)',
            'Movie title must be unique.'
        ),
    ]

    name = fields.Char(
        string='Movie Title',
        required=True
    )

    genre = fields.Selection(
        [
            ('action', 'Action'),
            ('comedy', 'Comedy'),
            ('drama', 'Drama'),
            ('horror', 'Horror'),
            ('romance', 'Romance'),
            ('thriller', 'Thriller'),
            ('sci_fi', 'Science Fiction'),
            ('animation', 'Animation'),
            ('other', 'Other'),
        ],
        string='Genre',
        required=True
    )

    duration = fields.Integer(
        string='Duration (Minutes)',
        required=True
    )

    release_date = fields.Date(
        string='Release Date'
    )

    language = fields.Char(
        string='Language'
    )

    description = fields.Text(
        string='Movie Description'
    )

    poster = fields.Image(
        string='Movie Poster',
        max_width=1024,
        max_height=1024
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    @api.constrains('duration')
    def _check_duration(self):
        for movie in self:
            if movie.duration <= 0:
                raise ValidationError(
                    _('Movie duration must be greater than zero.')
                )
