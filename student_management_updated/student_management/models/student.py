from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StudentStudent(models.Model):
    _name = 'student.student'
    _description = 'Student'
    _order = 'class_id, roll_no, name'
    _rec_names_search = ['name', 'admission_no', 'roll_no']

    # Student Information
    name = fields.Char(string='Name', required=True)
    admission_no = fields.Char(
        string='Admission No',
        default='New',
        copy=False,
        readonly=True,
    )
    roll_no = fields.Char(string='Roll No')
    class_id = fields.Many2one(
        'student.class',
        string='Class',
        required=True,
    )
    gender = fields.Selection(
        [
            ('male', 'Male'),
            ('female', 'Female'),
            ('other', 'Other'),
        ],
        string='Gender',
    )
    birth_date = fields.Date(string='Date of Birth')
    guardian_name = fields.Char(string="Guardian's Name")
    mother_name = fields.Char(string="Mother Name")
    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')
    address = fields.Text(string='Address')
    image_1920 = fields.Image(string='Photo')
    image_128 = fields.Image(
        string='Photo (small)', related='image_1920', max_width=128, max_height=128, store=True)
    active = fields.Boolean(default=True)

    # Agreed Student Fee
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id,
        required=True,
    )
    agreed_fee = fields.Monetary(
        string='Agreed Fee',
        currency_field='currency_id',
        default=0.0,
        help='Fee agreed upon for this student.',
    )

    # Attendance and Marksheets
    attendance_percentage = fields.Float(
        string='Attendance %',
        compute='_compute_attendance',
    )
    marksheet_count = fields.Integer(
        compute='_compute_marksheet_count',
    )

    # Profile card
    age = fields.Integer(compute='_compute_age')
    academic_average = fields.Float(
        string='Academic Average %', compute='_compute_academic_average')
    fee_due = fields.Monetary(
        string='Fee Due', currency_field='currency_id', compute='_compute_fee_summary')
    fee_status = fields.Selection(
        [('none', 'No fees yet'), ('due', 'Fee due'), ('paid', 'Paid')],
        string='Fee Status', compute='_compute_fee_summary')
    absence_streak = fields.Integer(
        string='Absences in a Row', compute='_compute_attendance_alerts',
        help='Shown only when the latest attendance records are all absences and reach the alert limit.')
    late_alert_count = fields.Integer(
        string='Late This Month', compute='_compute_attendance_alerts',
        help='Times late this month, shown only when it reaches the alert limit.')
    attendance_line_ids = fields.One2many(
        'student.attendance.line', 'student_id', string='Attendance History',
        domain=[('attendance_state', '=', 'done')])
    marksheet_ids = fields.One2many('student.marksheet', 'student_id', string='Marksheets')
    fee_ids = fields.One2many('student.fee', 'student_id', string='Fees')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('admission_no', 'New') == 'New':
                vals['admission_no'] = (
                    self.env['ir.sequence'].next_by_code(
                        'student.student'
                    ) or 'New'
                )
        return super().create(vals_list)

    @api.constrains('roll_no', 'class_id')
    def _check_roll_no(self):
        for rec in self:
            if rec.roll_no and rec.class_id and self.search_count([
                ('class_id', '=', rec.class_id.id),
                ('roll_no', '=', rec.roll_no),
                ('id', '!=', rec.id),
            ]):
                raise ValidationError(
                    _("Roll number %s is already used in this class.",
                      rec.roll_no)
                )

    @api.depends('attendance_line_ids.status', 'attendance_line_ids.attendance_state')
    def _compute_attendance(self):
        data = self.env['student.attendance.line']._read_group(
            [
                ('student_id', 'in', self.ids),
                ('attendance_state', '=', 'done'),
            ],
            ['student_id', 'status'],
            ['__count'],
        )
        stats = {}
        for student, status, count in data:
            stats.setdefault(student.id, {})[status] = count

        for rec in self:
            counts = stats.get(rec.id, {})
            total = sum(counts.values())
            attended = counts.get('present', 0) + counts.get('late', 0)
            rec.attendance_percentage = (
                attended / total * 100.0
            ) if total else 0.0

    def _compute_attendance_alerts(self):
        streaks = {
            alert.student_id.id: alert.days_absent
            for alert in self.env['student.absence.alert'].search([('student_id', 'in', self.ids)])
        }
        month_start = fields.Date.context_today(self).replace(day=1)
        lates = {
            row.student_id.id: row.late_count
            for row in self.env['student.late.report'].search(
                [('student_id', 'in', self.ids), ('month', '=', month_start)])
        }
        for rec in self:
            rec.absence_streak = streaks.get(rec.id, 0)
            rec.late_alert_count = lates.get(rec.id, 0)

    @api.depends('birth_date')
    def _compute_age(self):
        today = fields.Date.context_today(self)
        for rec in self:
            born = rec.birth_date
            rec.age = (
                today.year - born.year - ((today.month, today.day) < (born.month, born.day))
            ) if born else 0

    @api.depends('marksheet_ids.percentage', 'marksheet_ids.result')
    def _compute_academic_average(self):
        data = self.env['student.marksheet']._read_group(
            [('student_id', 'in', self.ids), ('result', '!=', 'pending')], ['student_id'], ['percentage:avg'])
        averages = {student.id: avg for student, avg in data}
        for rec in self:
            rec.academic_average = averages.get(rec.id, 0.0)

    @api.depends('fee_ids.amount_due', 'fee_ids.state', 'fee_ids.currency_id')
    def _compute_fee_summary(self):
        """Only issued (invoiced) fees count; amounts are converted to the student's currency."""
        today = fields.Date.context_today(self)
        company = self.env.company
        data = self.env['student.fee']._read_group(
            [('student_id', 'in', self.ids), ('state', '=', 'invoiced')],
            ['student_id', 'currency_id'], ['__count', 'amount_due:sum'])
        stats = {}
        for student, currency, count, due in data:
            target = student.currency_id or company.currency_id
            counted, total = stats.get(student.id, (0, 0.0))
            stats[student.id] = (counted + count, total + currency._convert(due, target, company, today))
        for rec in self:
            count, due = stats.get(rec.id, (0, 0.0))
            rec.fee_due = due
            rec.fee_status = 'none' if not count else ('due' if due > 0 else 'paid')

    @api.depends('marksheet_ids')
    def _compute_marksheet_count(self):
        for rec in self:
            rec.marksheet_count = self.env[
                'student.marksheet'
            ].search_count([
                ('student_id', '=', rec.id),
            ])

    def action_view_attendance(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Attendance - %s', self.name),
            'res_model': 'student.attendance.line',
            'view_mode': 'list,pivot',
            'domain': [
                ('student_id', '=', self.id),
                ('attendance_state', '=', 'done'),
            ],
        }

    def action_view_marksheets(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Marksheets - %s', self.name),
            'res_model': 'student.marksheet',
            'view_mode': 'list,form',
            'domain': [('student_id', '=', self.id)],
        }


