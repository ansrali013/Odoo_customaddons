from odoo import _, api, fields, models


class StudentDashboard(models.TransientModel):
    _name = 'student.dashboard'
    _description = 'Student Management Dashboard'

    @api.depends_context('uid')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = _('Dashboard')

    # Welcome header
    greeting = fields.Char(compute='_compute_statistics')
    today_label = fields.Char(compute='_compute_statistics')

    # Counters
    total_students = fields.Integer(string='Total Students', compute='_compute_statistics')
    total_classes = fields.Integer(string='Total Classes', compute='_compute_statistics')
    total_subjects = fields.Integer(string='Total Subjects', compute='_compute_statistics')
    total_attendance = fields.Integer(string='Confirmed Attendance Sheets', compute='_compute_statistics')

    # Today
    sheets_today = fields.Integer(string='Sheets Today', compute='_compute_statistics')
    pending_sheets = fields.Integer(string='Draft Sheets', compute='_compute_statistics')
    absent_today = fields.Integer(string='Absent Today', compute='_compute_statistics')
    attendance_rate_today = fields.Float(string='Attendance Today %', compute='_compute_statistics')

    # Results and fees
    pass_rate = fields.Float(string='Pass Rate %', compute='_compute_statistics')
    currency_id = fields.Many2one('res.currency', compute='_compute_statistics')
    fee_billed = fields.Monetary(string='Billed', currency_field='currency_id', compute='_compute_statistics')
    fee_collected = fields.Monetary(string='Collected', currency_field='currency_id', compute='_compute_statistics')
    fee_due = fields.Monetary(string='Fee Due', currency_field='currency_id', compute='_compute_statistics')

    # Spotlight student card (hero)
    spotlight_student_id = fields.Many2one('student.student', compute='_compute_statistics')
    spotlight_initials = fields.Char(compute='_compute_statistics')
    spotlight_days_present = fields.Integer(compute='_compute_statistics')
    spotlight_days_total = fields.Integer(compute='_compute_statistics')
    spotlight_rank = fields.Integer(compute='_compute_statistics')
    spotlight_class_size = fields.Integer(compute='_compute_statistics')
    spotlight_name = fields.Char(related='spotlight_student_id.name')
    spotlight_class_id = fields.Many2one(
    string='Spotlight Class',
    related='spotlight_student_id.class_id'
    )
    spotlight_roll_no = fields.Char(related='spotlight_student_id.roll_no')
    spotlight_admission_no = fields.Char(related='spotlight_student_id.admission_no')
    spotlight_attendance = fields.Float(related='spotlight_student_id.attendance_percentage')
    spotlight_average = fields.Float(related='spotlight_student_id.academic_average')
    spotlight_fee_status = fields.Selection(related='spotlight_student_id.fee_status')
    spotlight_marksheets = fields.Integer(related='spotlight_student_id.marksheet_count')

    # Attendance alerts
    absence_alert_count = fields.Integer(compute='_compute_statistics')
    late_alert_count = fields.Integer(compute='_compute_statistics')
    absence_alert_ids = fields.Many2many('student.absence.alert', compute='_compute_statistics')
    late_report_ids = fields.Many2many('student.late.report', compute='_compute_statistics')

    # Panels
    absent_line_ids = fields.Many2many('student.attendance.line', compute='_compute_statistics')
    due_fee_ids = fields.Many2many('student.fee', compute='_compute_statistics')
    class_ids = fields.Many2many('student.class', compute='_compute_statistics')

    def _compute_statistics(self):
        env = self.env
        today = fields.Date.context_today(self)
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        if now.hour < 12:
            part = _('Good morning')
        elif now.hour < 17:
            part = _('Good afternoon')
        else:
            part = _('Good evening')

        students = env['student.student'].search_count([('active', '=', True)])
        classes = env['student.class'].search_count([('active', '=', True)])
        subjects = env['student.subject'].search_count([('active', '=', True)])
        confirmed = env['student.attendance'].search_count([('state', '=', 'done')])
        draft = env['student.attendance'].search_count([('state', '=', 'draft')])
        sheets_today = env['student.attendance'].search_count([('date', '=', today)])

        Line = env['student.attendance.line']
        today_counts = dict(Line._read_group([('date', '=', today)], ['status'], ['__count']))
        today_total = sum(today_counts.values())
        today_present = today_counts.get('present', 0) + today_counts.get('late', 0)
        absent_lines = Line.search([('date', '=', today), ('status', '=', 'absent')], limit=10)

        results = dict(env['student.marksheet']._read_group([], ['result'], ['__count']))
        graded = results.get('pass', 0) + results.get('fail', 0)  # pending marksheets are not counted

        # Issued fees only (drafts are not billed yet), converted to the company currency
        company = env.company
        billed = collected = due = 0.0
        fee_rows = env['student.fee']._read_group(
            [('state', '=', 'invoiced')], ['currency_id'], ['amount:sum', 'amount_paid:sum', 'amount_due:sum'])
        for currency, amount, paid, owed in fee_rows:
            billed += currency._convert(amount, company.currency_id, company, today)
            collected += currency._convert(paid, company.currency_id, company, today)
            due += currency._convert(owed, company.currency_id, company, today)
        due_fees = env['student.fee'].search(
            [('amount_due', '>', 0), ('state', '=', 'invoiced')], order='due_date asc, id', limit=6)
        class_list = env['student.class'].search([('active', '=', True)], order='name', limit=8)

        Alert = env['student.absence.alert']
        month_start = today.replace(day=1)
        LateReport = env['student.late.report']
        late_domain = [('month', '=', month_start)]
        absence_alerts = Alert.search([], limit=8)
        late_rows = LateReport.search(late_domain, limit=8)

        # Spotlight: the student with the best academic average (or the first student)
        Student = env['student.student']
        Marksheet = env['student.marksheet']
        top = Marksheet._read_group([('result', '!=', 'pending')], ['student_id'], ['percentage:avg'], order='percentage:avg desc', limit=1)
        spot = top[0][0] if top else Student.search([('active', '=', True)], limit=1)
        days_present = days_total = rank = class_size = 0
        initials = ''
        if spot:
            counts = dict(Line._read_group(
                [('student_id', '=', spot.id), ('attendance_state', '=', 'done')], ['status'], ['__count']))
            days_total = sum(counts.values())
            days_present = counts.get('present', 0) + counts.get('late', 0)
            classmates = Student.search([('class_id', '=', spot.class_id.id), ('active', '=', True)])
            class_size = len(classmates)
            averages = dict(Marksheet._read_group(
                [('student_id', 'in', classmates.ids), ('result', '!=', 'pending')], ['student_id'], ['percentage:avg']))
            if spot in averages:
                rank = 1 + sum(1 for avg in averages.values() if avg > averages[spot])
            initials = ''.join(word[0] for word in (spot.name or '').split()[:2]).upper()

        for rec in self:
            rec.spotlight_student_id = spot
            rec.spotlight_initials = initials
            rec.spotlight_days_present = days_present
            rec.spotlight_days_total = days_total
            rec.spotlight_rank = rank
            rec.spotlight_class_size = class_size
            rec.greeting = _('%(part)s, %(name)s', part=part, name=env.user.name)
            rec.today_label = now.strftime('%A, %d %B %Y')
            rec.total_students = students
            rec.total_classes = classes
            rec.total_subjects = subjects
            rec.total_attendance = confirmed
            rec.pending_sheets = draft
            rec.sheets_today = sheets_today
            rec.absent_today = today_counts.get('absent', 0)
            rec.attendance_rate_today = (today_present / today_total * 100.0) if today_total else 0.0
            rec.pass_rate = (results.get('pass', 0) / graded * 100.0) if graded else 0.0
            rec.currency_id = company.currency_id
            rec.fee_billed = billed
            rec.fee_collected = collected
            rec.fee_due = due
            rec.absent_line_ids = absent_lines
            rec.due_fee_ids = due_fees
            rec.class_ids = class_list
            rec.absence_alert_count = Alert.search_count([])
            rec.late_alert_count = LateReport.search_count(late_domain)
            rec.absence_alert_ids = absence_alerts
            rec.late_report_ids = late_rows

    # ---- navigation ----
    def _open(self, name, model, mode='list,form', **extra):
        action = {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': model,
            'view_mode': mode,
            'target': 'current',
        }
        action.update(extra)
        return action

    def action_view_students(self):
        return self._open(_('Students'), 'student.student', 'kanban,list,form')

    def action_view_classes(self):
        return self._open(_('Classes'), 'student.class', 'kanban,list,form')

    def action_view_subjects(self):
        return self._open(_('Subjects'), 'student.subject')

    def action_view_attendance(self):
        return self._open(_('Attendance'), 'student.attendance')

    def action_view_fees_due(self):
        return self._open(
            _('Fees Due'), 'student.fee',
            domain=[('amount_due', '>', 0), ('state', '=', 'invoiced')])

    def action_view_results(self):
        return self._open(_('Marksheets'), 'student.marksheet')

    def action_view_absence_alerts(self):
        return self._open(_('Attendance Alerts'), 'student.absence.alert', 'list')

    def action_view_late_report(self):
        return self._open(_('Frequently Late Students'), 'student.late.report', 'list,pivot,graph')

    # ---- quick actions (open an empty form) ----
    def action_new_attendance(self):
        return self._open(_('New Attendance Sheet'), 'student.attendance', 'form')

    def action_new_student(self):
        return self._open(_('New Student'), 'student.student', 'form')

    def action_new_exam(self):
        return self._open(_('New Exam'), 'student.exam', 'form')

    def action_new_fee(self):
        return self._open(_('Register Fee'), 'student.fee', 'form')
