from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class LibraryBook(models.Model):
    _name = 'library.book'
    _description = 'Library Book'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_names_search = ['name', 'isbn']

    _isbn_unique = models.Constraint(
        'unique(isbn)',
        'ISBN must be unique!',
    )

    name = fields.Char(
        string='Book Title',
        required=True,
        tracking=True
    )

    isbn = fields.Char(
        string='ISBN',
        tracking=True
    )

    category_id = fields.Many2one(
        'library.category',
        string='Category',
        required=True,
        tracking=True
    )

    author_id = fields.Many2one(
        'library.author',
        string='Author',
        tracking=True
    )

    publisher_id = fields.Many2one(
        'library.publisher',
        string='Publisher'
    )

    publication_date = fields.Date(
        string='Publication Date'
    )

    edition = fields.Char(
        string='Edition'
    )

    language = fields.Char(
        string='Language'
    )

    pages = fields.Integer(
        string='Number of Pages'
    )

    shelf_location = fields.Char(
        string='Shelf Location',
        help='Where the book is kept, for example "Rack B, Shelf 3".',
    )

    description = fields.Text(
        string='Book Description'
    )

    book_image = fields.Image(
        string='Book Cover',
        max_width=1920,
        max_height=1920
    )

    purchase_price = fields.Float(
        string='Purchase Price',
        tracking=True
    )

    total_copies = fields.Integer(
        string='Total Copies',
        default=1,
        required=True,
        tracking=True
    )

    issue_ids = fields.One2many(
        'library.issue',
        'book_id',
        string='Issues'
    )

    # Stock is derived from the issues, so it can never drift out of sync.
    available_copies = fields.Integer(
        string='Available Copies',
        compute='_compute_copy_counts',
        store=True
    )

    issued_copies = fields.Integer(
        string='Issued Copies',
        compute='_compute_copy_counts',
        store=True
    )

    issue_count = fields.Integer(
        string='Total Issues',
        compute='_compute_issue_count'
    )

    active = fields.Boolean(
        string='Active',
        default=True
    )

    @api.depends('total_copies', 'issue_ids.state')
    def _compute_copy_counts(self):
        Issue = self.env['library.issue']
        for book in self:
            origin_id = book._origin.id
            issued = 0
            if origin_id:
                issued = Issue.search_count([
                    ('book_id', '=', origin_id),
                    ('state', '=', 'issued'),
                ])
            book.issued_copies = issued
            book.available_copies = book.total_copies - issued

    def _compute_issue_count(self):
        Issue = self.env['library.issue']
        for book in self:
            book.issue_count = Issue.search_count([
                ('book_id', '=', book.id),
            ]) if book.id else 0

    @api.constrains('total_copies', 'available_copies')
    def _check_copies(self):
        for record in self:
            if record.total_copies < 0:
                raise ValidationError(
                    _('Total copies cannot be negative!')
                )

            if record.available_copies < 0:
                raise ValidationError(
                    _(
                        'Total copies cannot be lower than the %s copies '
                        'currently on loan!',
                        record.issued_copies,
                    )
                )

    def action_view_issues(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Issues of %s', self.name),
            'res_model': 'library.issue',
            'view_mode': 'list,form',
            'domain': [('book_id', '=', self.id)],
            'context': {'default_book_id': self.id},
        }

    def action_view_active_issues(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Copies on loan: %s', self.name),
            'res_model': 'library.issue',
            'view_mode': 'list,form',
            'domain': [
                ('book_id', '=', self.id),
                ('state', '=', 'issued'),
            ],
            'context': {'default_book_id': self.id},
        }
