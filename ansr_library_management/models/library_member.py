from odoo import _, api, fields, models


class LibraryMember(models.Model):
    _name = 'library.member'
    _description = 'Library Member'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_names_search = ['name', 'member_code']

    _member_code_unique = models.Constraint(
        'unique(member_code)',
        'Member ID must be unique!',
    )

    name = fields.Char(
        string='Member Name',
        required=True,
        tracking=True
    )

    member_code = fields.Char(
        string='Member ID',
        readonly=True,
        copy=False,
        default='New'
    )

    image = fields.Image(
        string='Profile Picture'
    )

    email = fields.Char(
        string='Email',
        tracking=True
    )

    phone = fields.Char(
        string='Phone Number',
        tracking=True
    )

    mobile = fields.Char(
        string='Mobile Number'
    )

    street = fields.Char(
        string='Street'
    )

    city = fields.Char(
        string='City'
    )

    country_id = fields.Many2one(
        'res.country',
        string='Country'
    )

    join_date = fields.Date(
        string='Membership Date',
        default=fields.Date.today,
        required=True
    )

    membership_type = fields.Selection(
        [
            ('student', 'Student'),
            ('teacher', 'Teacher'),
            ('staff', 'Staff'),
            ('general', 'General')
        ],
        string='Membership Type',
        default='general',
        required=True,
        tracking=True
    )

    membership_status = fields.Selection(
        [
            ('active', 'Active'),
            ('inactive', 'Inactive'),
            ('suspended', 'Suspended')
        ],
        string='Membership Status',
        default='active',
        tracking=True
    )

    issue_ids = fields.One2many(
        'library.issue',
        'member_id',
        string='Issued Books'
    )

    total_issued = fields.Integer(
        string='Total Issues',
        compute='_compute_total_issued'
    )

    current_issue_count = fields.Integer(
        string='Books on Loan',
        compute='_compute_loan_stats'
    )

    overdue_count = fields.Integer(
        string='Overdue Books',
        compute='_compute_loan_stats'
    )

    unpaid_fine = fields.Float(
        string='Unpaid Fines',
        compute='_compute_loan_stats'
    )

    @api.depends('issue_ids')
    def _compute_total_issued(self):
        for record in self:
            record.total_issued = len(record.issue_ids)

    @api.depends(
        'issue_ids.state',
        'issue_ids.due_date',
        'issue_ids.return_date',
        'issue_ids.fine_state',
        'issue_ids.fine_per_day',
    )
    def _compute_loan_stats(self):
        today = fields.Date.context_today(self)
        for member in self:
            issues = member.issue_ids
            on_loan = issues.filtered(lambda i: i.state == 'issued')
            member.current_issue_count = len(on_loan)
            member.overdue_count = len(on_loan.filtered(
                lambda i: i.due_date and i.due_date < today
            ))
            member.unpaid_fine = sum(
                issues.filtered(lambda i: i.fine_state == 'unpaid')
                .mapped('fine_amount')
            )

    @api.depends('name', 'member_code')
    def _compute_display_name(self):
        for member in self:
            if member.member_code and member.member_code != 'New':
                member.display_name = f'[{member.member_code}] {member.name or ""}'
            else:
                member.display_name = member.name or ''

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('member_code', 'New') == 'New':
                vals['member_code'] = (
                    self.env['ir.sequence'].next_by_code(
                        'library.member'
                    ) or 'New'
                )

        return super().create(vals_list)

    def _action_view_issues(self, title, domain):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': 'library.issue',
            'view_mode': 'list,form',
            'domain': [('member_id', '=', self.id)] + domain,
            'context': {'default_member_id': self.id},
        }

    def action_view_current_issues(self):
        return self._action_view_issues(
            _('Books on loan'), [('state', '=', 'issued')]
        )

    def action_view_overdue_issues(self):
        return self._action_view_issues(
            _('Overdue books'), [('is_overdue', '=', True)]
        )

    def action_view_unpaid_fines(self):
        return self._action_view_issues(
            _('Unpaid fines'), [('fine_state', '=', 'unpaid')]
        )
