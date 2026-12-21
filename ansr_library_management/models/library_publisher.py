from odoo import models, fields, api


class LibraryPublisher(models.Model):
    _name = 'library.publisher'
    _description = 'Library Book Publisher'
    _order = 'name'

    name = fields.Char(
        string='Publisher Name',
        required=True
    )

    email = fields.Char(
        string='Email'
    )

    phone = fields.Char(
        string='Phone'
    )

    website = fields.Char(
        string='Website'
    )

    address = fields.Text(
        string='Address'
    )

    book_ids = fields.One2many(
        'library.book',
        'publisher_id',
        string='Published Books'
    )

    book_count = fields.Integer(
        string='Total Books',
        compute='_compute_book_count'
    )

    @api.depends('book_ids')
    def _compute_book_count(self):
        for record in self:
            record.book_count = len(record.book_ids)
