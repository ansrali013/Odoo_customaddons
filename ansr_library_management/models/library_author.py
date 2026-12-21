from odoo import models, fields, api


class LibraryAuthor(models.Model):
    _name = 'library.author'
    _description = 'Library Book Author'
    _order = 'name'

    name = fields.Char(
        string='Author Name',
        required=True
    )

    biography = fields.Text(
        string='Biography'
    )

    email = fields.Char(
        string='Email'
    )

    country = fields.Char(
        string='Country'
    )

    book_ids = fields.One2many(
        'library.book',
        'author_id',
        string='Books'
    )

    book_count = fields.Integer(
        string='Total Books',
        compute='_compute_book_count'
    )

    @api.depends('book_ids')
    def _compute_book_count(self):
        for record in self:
            record.book_count = len(record.book_ids)
