from odoo import models, fields, api


class LibraryCategory(models.Model):
    _name = 'library.category'
    _description = 'Library Book Category'
    _order = 'name'

    name = fields.Char(
        string='Category Name',
        required=True
    )

    description = fields.Text(
        string='Description'
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    book_ids = fields.One2many(
        'library.book',
        'category_id',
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
