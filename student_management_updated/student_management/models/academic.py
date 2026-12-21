from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StudentSubject(models.Model):
    _name = 'student.subject'
    _description = 'Subject'
    _order = 'name'

    name = fields.Char(string='Subject', required=True)
    code = fields.Char(string='Code')
    max_marks = fields.Float(string='Maximum Marks', default=100.0)
    pass_marks = fields.Float(string='Passing Marks', default=40.0)
    active = fields.Boolean(default=True)

    @api.constrains('max_marks', 'pass_marks')
    def _check_marks(self):
        for rec in self:
            if rec.max_marks <= 0 or rec.pass_marks < 0 or rec.pass_marks > rec.max_marks:
                raise ValidationError(_(
                    "Maximum marks must be positive and passing marks must be between 0 and maximum marks."))


class StudentClass(models.Model):
    _name = 'student.class'
    _description = 'Class'
    _order = 'name'

    name = fields.Char(string='Class / Section', required=True)
    academic_year = fields.Char(string='Academic Year')
    teacher_id = fields.Many2one('res.users', string='Class Teacher')
    subject_ids = fields.Many2many(
        'student.subject', 'student_class_subject_rel', 'class_id', 'subject_id',
        string='Subjects')
    student_ids = fields.One2many('student.student', 'class_id', string='Students')
    student_count = fields.Integer(compute='_compute_student_count')
    attendance_rate = fields.Float(
        string='Attendance %', compute='_compute_attendance_rate',
        help='Share of present or late marks in confirmed attendance sheets.')
    active = fields.Boolean(default=True)

    @api.depends('student_ids')
    def _compute_student_count(self):
        for rec in self:
            rec.student_count = len(rec.student_ids)

    def _compute_attendance_rate(self):
        data = self.env['student.attendance.line']._read_group(
            [('class_id', 'in', self.ids), ('attendance_state', '=', 'done')],
            ['class_id', 'status'], ['__count'])
        stats = {}
        for class_, status, count in data:
            stats.setdefault(class_.id, {})[status] = count
        for rec in self:
            counts = stats.get(rec.id, {})
            total = sum(counts.values())
            attended = counts.get('present', 0) + counts.get('late', 0)
            rec.attendance_rate = (attended / total * 100.0) if total else 0.0
