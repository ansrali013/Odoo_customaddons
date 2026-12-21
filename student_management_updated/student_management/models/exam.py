from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _grade_for(percentage):
    if percentage >= 90:
        return 'A+'
    if percentage >= 80:
        return 'A'
    if percentage >= 70:
        return 'B'
    if percentage >= 60:
        return 'C'
    if percentage >= 50:
        return 'D'
    if percentage >= 40:
        return 'E'
    return 'F'


class StudentExam(models.Model):
    _name = 'student.exam'
    _description = 'Exam'
    _order = 'date desc, id desc'

    name = fields.Char(string='Exam', required=True)
    class_id = fields.Many2one('student.class', string='Class', required=True)
    date = fields.Date(string='Date', default=fields.Date.context_today)
    subject_ids = fields.Many2many(
        'student.subject', 'student_exam_subject_rel', 'exam_id', 'subject_id',
        string='Subjects', compute='_compute_subjects', store=True, readonly=False)
    marksheet_ids = fields.One2many('student.marksheet', 'exam_id', string='Marksheets')
    marksheet_count = fields.Integer(compute='_compute_marksheet_count')

    @api.depends('class_id')
    def _compute_subjects(self):
        for rec in self:
            rec.subject_ids = rec.class_id.subject_ids

    @api.depends('marksheet_ids')
    def _compute_marksheet_count(self):
        for rec in self:
            rec.marksheet_count = len(rec.marksheet_ids)

    def action_generate_marksheets(self):
        Marksheet = self.env['student.marksheet']
        for exam in self:
            if not exam.subject_ids:
                raise UserError(_("Add at least one subject to the exam first."))
            missing = exam.class_id.student_ids - exam.marksheet_ids.student_id
            vals_list = [{
                'exam_id': exam.id,
                'student_id': student.id,
                'line_ids': [Command.create({
                    'subject_id': subject.id,
                    'max_marks': subject.max_marks,
                    'pass_marks': subject.pass_marks,
                }) for subject in exam.subject_ids],
            } for student in missing]
            if vals_list:
                Marksheet.create(vals_list)
        return True

    def action_print_marksheets(self):
        self.ensure_one()
        if not self.marksheet_ids:
            raise UserError(_("Generate the marksheets first."))
        return self.env.ref('student_management.action_report_marksheet').report_action(self.marksheet_ids)


class StudentMarksheet(models.Model):
    _name = 'student.marksheet'
    _description = 'Marksheet'
    _order = 'exam_id, percentage desc'

    name = fields.Char(compute='_compute_name', store=True)
    exam_id = fields.Many2one('student.exam', string='Exam', required=True, ondelete='cascade')
    student_id = fields.Many2one('student.student', string='Student', required=True)
    class_id = fields.Many2one(related='exam_id.class_id', store=True)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)
    line_ids = fields.One2many('student.marksheet.line', 'marksheet_id', string='Subject Marks')
    total_marks = fields.Float(compute='_compute_result', store=True, string='Total Marks')
    marks_obtained = fields.Float(compute='_compute_result', store=True, string='Marks Obtained')
    percentage = fields.Float(compute='_compute_result', store=True, string='Percentage')
    grade = fields.Char(compute='_compute_result', store=True)
    result = fields.Selection(
        [('pending', 'Pending'), ('pass', 'Pass'), ('fail', 'Fail')],
        compute='_compute_result', store=True,
        help='Pending until marks have been entered for every subject.')

    @api.depends('exam_id.name', 'student_id.name')
    def _compute_name(self):
        for rec in self:
            rec.name = "%s - %s" % (rec.exam_id.name or '', rec.student_id.name or '')

    @api.depends('line_ids.marks_obtained', 'line_ids.marks_entered', 'line_ids.max_marks', 'line_ids.pass_marks')
    def _compute_result(self):
        for rec in self:
            total = sum(rec.line_ids.mapped('max_marks'))
            obtained = sum(rec.line_ids.mapped('marks_obtained'))
            percentage = (obtained / total * 100.0) if total else 0.0
            rec.total_marks = total
            rec.marks_obtained = obtained
            rec.percentage = percentage
            rec.grade = _grade_for(percentage)
            if not rec.line_ids or not all(rec.line_ids.mapped('marks_entered')):
                rec.result = 'pending'
            elif all(line.marks_obtained >= line.pass_marks for line in rec.line_ids):
                rec.result = 'pass'
            else:
                rec.result = 'fail'

    @api.constrains('exam_id', 'student_id')
    def _check_unique(self):
        for rec in self:
            if self.search_count([
                ('exam_id', '=', rec.exam_id.id),
                ('student_id', '=', rec.student_id.id),
                ('id', '!=', rec.id),
            ]):
                raise ValidationError(_("%s already has a marksheet for this exam.", rec.student_id.name))

    def action_print(self):
        return self.env.ref('student_management.action_report_marksheet').report_action(self)


class StudentMarksheetLine(models.Model):
    _name = 'student.marksheet.line'
    _description = 'Marksheet Line'
    _order = 'exam_id, subject_id, student_id'

    marksheet_id = fields.Many2one(
        'student.marksheet', string='Marksheet', required=True, ondelete='cascade')
    exam_id = fields.Many2one(related='marksheet_id.exam_id', store=True)
    student_id = fields.Many2one(related='marksheet_id.student_id', store=True)
    subject_id = fields.Many2one('student.subject', string='Subject', required=True)
    max_marks = fields.Float(string='Max Marks', default=100.0)
    pass_marks = fields.Float(string='Pass Marks', default=40.0)
    marks_obtained = fields.Float(string='Marks Obtained')
    marks_entered = fields.Boolean(
        string='Entered', copy=False,
        help='Set automatically when marks are typed in. Tick it to record a genuine zero.')
    grade = fields.Char(compute='_compute_grade', store=True)
    is_pass = fields.Boolean(compute='_compute_grade', store=True, string='Passed')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('marks_obtained') and 'marks_entered' not in vals:
                vals['marks_entered'] = True
        return super().create(vals_list)

    def write(self, vals):
        if 'marks_obtained' in vals and 'marks_entered' not in vals:
            vals = dict(vals, marks_entered=True)
        return super().write(vals)

    @api.depends('marks_obtained', 'max_marks', 'pass_marks')
    def _compute_grade(self):
        for rec in self:
            percentage = (rec.marks_obtained / rec.max_marks * 100.0) if rec.max_marks else 0.0
            rec.grade = _grade_for(percentage)
            rec.is_pass = rec.marks_obtained >= rec.pass_marks

    @api.constrains('marks_obtained', 'max_marks')
    def _check_marks(self):
        for rec in self:
            if rec.marks_obtained < 0 or rec.marks_obtained > rec.max_marks:
                raise ValidationError(_(
                    "Marks for %(subject)s must be between 0 and %(max)s.",
                    subject=rec.subject_id.name, max=rec.max_marks))
