from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class MaterialRequirement(models.Model):
    _name = 'anr.construction.material'
    _description = 'Construction Material Requirement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _rec_names_search = ['name', 'material_code']

    name = fields.Char(
        string='Material Name',
        required=True,
        tracking=True
    )

    material_code = fields.Char(
        string='Material Code',
        readonly=True,
        copy=False,
        default='New'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id'
    )

    project_id = fields.Many2one(
        'anr.construction.project',
        string='Construction Project',
        required=True,
        ondelete='restrict'
    )

    site_id = fields.Many2one(
        'anr.construction.site',
        string='Construction Site',
        domain="[('project_id', '=', project_id)]"
    )

    material_category = fields.Selection([
        ('cement', 'Cement'),
        ('steel', 'Steel'),
        ('bricks', 'Bricks'),
        ('sand', 'Sand'),
        ('gravel', 'Gravel'),
        ('wood', 'Wood'),
        ('electrical', 'Electrical Items'),
        ('plumbing', 'Plumbing Items'),
        ('other', 'Other'),
    ], string='Material Category', required=True)

    quantity_required = fields.Float(
        string='Required Quantity',
        required=True
    )

    quantity_received = fields.Float(
        string='Received Quantity',
        default=0.0,
        readonly=True,
        copy=False
    )

    quantity_pending = fields.Float(
        string='Pending Quantity',
        compute='_compute_quantities',
        store=True
    )

    unit = fields.Selection([
        ('kg', 'Kilogram'),
        ('ton', 'Ton'),
        ('bag', 'Bag'),
        ('piece', 'Piece'),
        ('cft', 'Cubic Feet'),
        ('sqft', 'Square Feet'),
        ('meter', 'Meter'),
        ('liter', 'Liter'),
    ], string='Unit of Measurement', required=True)

    unit_price = fields.Monetary(
        string='Unit Price',
        currency_field='currency_id'
    )

    total_cost = fields.Monetary(
        string='Total Estimated Cost',
        currency_field='currency_id',
        compute='_compute_total_cost',
        store=True
    )

    received_cost = fields.Monetary(
        string='Cost of Received Quantity',
        currency_field='currency_id',
        compute='_compute_total_cost',
        store=True
    )

    supplier_name = fields.Char(
        string='Supplier Name'
    )

    request_date = fields.Date(
        string='Requirement Date',
        default=fields.Date.context_today
    )

    expected_date = fields.Date(
        string='Expected Delivery',
        tracking=True
    )

    last_receipt_date = fields.Date(
        string='Last Receipt',
        readonly=True,
        copy=False
    )

    expense_id = fields.Many2one(
        'anr.construction.expense',
        string='Expense',
        readonly=True,
        copy=False
    )

    is_late = fields.Boolean(
        string='Late Delivery',
        compute='_compute_is_late',
        search='_search_is_late'
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('requested', 'Requested'),
        ('partially_received', 'Partially Received'),
        ('received', 'Received'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    notes = fields.Text(string='Notes')

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    def _compute_currency_id(self):
        currency = self.env.company.currency_id
        for record in self:
            record.currency_id = currency

    @api.depends('quantity_required', 'quantity_received')
    def _compute_quantities(self):
        for record in self:
            record.quantity_pending = max(
                record.quantity_required - record.quantity_received, 0.0
            )

    @api.depends('quantity_required', 'quantity_received', 'unit_price')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = record.quantity_required * record.unit_price
            record.received_cost = record.quantity_received * record.unit_price

    @api.depends('expected_date', 'state')
    def _compute_is_late(self):
        today = fields.Date.context_today(self)
        for record in self:
            record.is_late = bool(
                record.state in ('requested', 'partially_received')
                and record.expected_date
                and record.expected_date < today
            )

    def _search_is_late(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise UserError(_('Unsupported search on the Late Delivery field.'))
        today = fields.Date.context_today(self)
        wants_late = (operator == '=') == value
        if wants_late:
            return [
                ('state', 'in', ('requested', 'partially_received')),
                ('expected_date', '<', today),
            ]
        return [
            '|', '|',
            ('state', 'not in', ('requested', 'partially_received')),
            ('expected_date', '=', False),
            ('expected_date', '>=', today),
        ]

    # ------------------------------------------------------------------
    # Constraints and ORM
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('material_code', 'New') == 'New':
                vals['material_code'] = self.env['ir.sequence'].next_by_code(
                    'anr.construction.material'
                ) or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_received(self):
        if any(record.quantity_received > 0 for record in self):
            raise UserError(
                _('Material that has been received cannot be deleted.')
            )

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.site_id and self.site_id.project_id != self.project_id:
            self.site_id = False

    @api.constrains(
        'quantity_required',
        'quantity_received',
        'unit_price'
    )
    def _check_material_values(self):
        for record in self:
            if record.quantity_required < 0:
                raise ValidationError(
                    _('Required quantity cannot be negative!')
                )

            if record.quantity_received < 0:
                raise ValidationError(
                    _('Received quantity cannot be negative!')
                )

            if record.quantity_received > record.quantity_required:
                raise ValidationError(
                    _('Received quantity cannot exceed required quantity!')
                )

            if record.unit_price < 0:
                raise ValidationError(
                    _('Unit price cannot be negative!')
                )

    @api.constrains('project_id', 'site_id')
    def _check_site_project(self):
        for record in self:
            if record.site_id and record.site_id.project_id != record.project_id:
                raise ValidationError(
                    _('The selected site does not belong to this project!')
                )

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------

    def action_request(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft requirements can be requested!'))
            if record.quantity_required <= 0:
                raise UserError(_('Enter the required quantity before requesting the material.'))
            record.state = 'requested'

    def action_receive(self):
        self.ensure_one()
        if self.state not in ('requested', 'partially_received'):
            raise UserError(
                _('Only requested materials can be received. Request it first.')
            )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Register Receipt'),
            'res_model': 'anr.construction.material.receive',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_material_id': self.id},
        }

    def _apply_receipt(self, quantity, receipt_date, note=False):
        self.ensure_one()
        received = self.quantity_received + quantity
        self.write({
            'quantity_received': received,
            'last_receipt_date': receipt_date,
            'state': 'received' if received >= self.quantity_required else 'partially_received',
        })
        unit_label = dict(self._fields['unit'].selection).get(self.unit, self.unit)
        body = _(
            '%(quantity).2f %(unit)s received on %(date)s.',
            quantity=quantity,
            unit=unit_label,
            date=receipt_date,
        )
        if note:
            body = f'{body} {note}'
        self.message_post(body=body)

    def action_create_expense(self):
        self.ensure_one()
        if self.expense_id:
            raise UserError(_('An expense has already been created for this material.'))
        if self.received_cost <= 0:
            raise UserError(
                _('Receive some material and set a unit price before creating an expense.')
            )
        expense = self.env['anr.construction.expense'].create({
            'name': _('Material: %s', self.name),
            'project_id': self.project_id.id,
            'site_id': self.site_id.id,
            'expense_category': 'material',
            'amount': self.received_cost,
            'description': self.supplier_name or False,
        })
        self.expense_id = expense
        return {
            'type': 'ir.actions.act_window',
            'name': _('Expense'),
            'res_model': 'anr.construction.expense',
            'res_id': expense.id,
            'view_mode': 'form',
        }

    def action_cancel(self):
        for record in self:
            if record.state not in ('draft', 'requested'):
                raise UserError(
                    _('Only draft or requested materials can be cancelled!')
                )
            record.state = 'cancelled'

    def action_set_draft(self):
        for record in self:
            if record.state != 'cancelled':
                raise UserError(_('Only cancelled requirements can be set back to draft!'))
            record.state = 'draft'
