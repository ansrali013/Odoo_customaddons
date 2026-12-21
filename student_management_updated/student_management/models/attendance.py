from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class StudentAttendance(models.Model):
    _name = 'student.attendance'
    _description = 'Attendance Sheet'
    _order = 'date desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    class_id = fields.Many2one('student.class', string='Class', required=True)
    teacher_id = fields.Many2one(
        'res.users', string='Taken By', default=lambda self: self.env.user)
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Confirmed')],
        default='draft',
        required=True,
    )
    line_ids = fields.One2many(
        'student.attendance.line', 'attendance_id', string='Students')
    total_count = fields.Integer(compute='_compute_counts', string='Total')
    present_count = fields.Integer(compute='_compute_counts', string='Present')
    absent_count = fields.Integer(compute='_compute_counts', string='Absent')
    attendance_rate = fields.Float(
        compute='_compute_counts', string='Attendance %')

    @api.depends('class_id.name', 'date')
    def _compute_name(self):
        for rec in self:
            rec.name = "%s - %s" % (
                rec.class_id.name or '',
                rec.date or '',
            )

    @api.depends('line_ids.status')
    def _compute_counts(self):
        for rec in self:
            statuses = rec.line_ids.mapped('status')
            rec.total_count = len(statuses)
            rec.present_count = len([
                s for s in statuses if s in ('present', 'late')
            ])
            rec.absent_count = len([
                s for s in statuses if s == 'absent'
            ])
            rec.attendance_rate = (
                rec.present_count / rec.total_count * 100.0
                if rec.total_count else 0.0
            )

    @api.constrains('class_id', 'date')
    def _check_unique_sheet(self):
        for rec in self:
            if self.search_count([
                ('class_id', '=', rec.class_id.id),
                ('date', '=', rec.date),
                ('id', '!=', rec.id),
            ]):
                raise ValidationError(_(
                    "An attendance sheet already exists for this class on this date."
                ))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records.filtered(lambda r: not r.line_ids):
            rec.action_load_students()
        return records

    def action_load_students(self):
        for rec in self:
            if rec.state != 'draft':
                continue

            missing = rec.class_id.student_ids - rec.line_ids.student_id

            commands = [
                Command.create({
                    'student_id': student.id,
                    'status': 'present',
                })
                for student in missing
            ]

            if commands:
                rec.write({'line_ids': commands})

    def action_mark_all_present(self):
        for rec in self.filtered(lambda r: r.state == 'draft'):
            rec.line_ids.write({'status': 'present'})

    def action_confirm(self):
        for rec in self:
            if rec.state == 'done':
                continue

            if not rec.line_ids:
                raise UserError(_(
                    "Load the students before confirming the attendance."
                ))

            # Confirm attendance first.
            rec.state = 'done'

            # Generate monthly fine for students with 3 or more late records.
            rec._generate_monthly_late_fines()

    def _generate_monthly_late_fines(self):
        Fee = self.env['student.fee']
        AttendanceLine = self.env['student.attendance.line']

        for attendance in self:
            if attendance.state != 'done' or not attendance.date:
                continue

            # First and last date boundaries of this calendar month.
            month_start = attendance.date.replace(day=1)
            next_month_start = fields.Date.add(
                month_start, months=1
            )

            # Only students marked Late on this attendance sheet.
            late_students = attendance.line_ids.filtered(
                lambda line: line.status == 'late'
            ).mapped('student_id')

            for student in late_students:
                # Count this student's confirmed Late records in this month.
                late_count = AttendanceLine.search_count([
                    ('student_id', '=', student.id),
                    ('status', '=', 'late'),
                    ('attendance_state', '=', 'done'),
                    ('date', '>=', month_start),
                    ('date', '<', next_month_start),
                ])

                if late_count < 3:
                    continue

                # Check whether this student already has a fine this month.
                existing_fine = Fee.search([
                    ('student_id', '=', student.id),
                    ('fee_type', '=', 'late_fine'),
                    ('late_fine_month', '=', month_start),
                ], limit=1)

                if existing_fine:
                    continue

                # Use the student's configured currency.
                currency = (
                    student.currency_id
                    or self.env.company.currency_id
                )

                # Create one draft fee record; no invoice is posted.
                Fee.create({
                    'student_id': student.id,
                    'date': attendance.date,
                    'currency_id': currency.id,
                    'amount': 10.0,
                    'fee_type': 'late_fine',
                    'late_fine_month': month_start,
                })

    def action_draft(self):
        self.write({'state': 'draft'})


class StudentAttendanceLine(models.Model):
    _name = 'student.attendance.line'
    _description = 'Attendance Line'
    _order = 'date desc, roll_no, student_id'

    attendance_id = fields.Many2one(
        'student.attendance',
        string='Attendance Sheet',
        required=True,
        ondelete='cascade',
    )
    student_id = fields.Many2one(
        'student.student',
        string='Student',
        required=True,
    )
    roll_no = fields.Char(
        related='student_id.roll_no',
        string='Roll No',
        store=True,
    )
    status = fields.Selection(
        [
            ('present', 'Present'),
            ('absent', 'Absent'),
            ('late', 'Late'),
            ('leave', 'On Leave'),
        ],
        string='Status',
        default='present',
        required=True,
    )
    remarks = fields.Char(string='Remarks')
    date = fields.Date(
        related='attendance_id.date',
        store=True,
    )
    class_id = fields.Many2one(
        related='attendance_id.class_id',
        store=True,
    )
    attendance_state = fields.Selection(
        related='attendance_id.state',
        store=True,
    )

    @api.constrains('attendance_id', 'student_id')
    def _check_unique_student(self):
        for rec in self:
            if self.search_count([
                ('attendance_id', '=', rec.attendance_id.id),
                ('student_id', '=', rec.student_id.id),
                ('id', '!=', rec.id),
            ]):
                raise ValidationError(_(
                    "%s appears twice in the same attendance sheet.",
                    rec.student_id.name,
                ))
