from odoo import fields, models

ABSENT_PARAM = 'student_management.absent_streak_days'   # default 3
LATE_PARAM = 'student_management.late_per_month'          # default 5


def _threshold(param, default):
    """SQL snippet that reads a number from System Parameters, falling back to a default."""
    return (
        "COALESCE((SELECT CASE WHEN value ~ '^[0-9]+$' THEN value::int END "
        "FROM ir_config_parameter WHERE key = '%s' LIMIT 1), %s)" % (param, default)
    )


class StudentAbsenceAlert(models.Model):
    """Students whose latest attendance records are all 'absent' (3 or more in a row)."""
    _name = 'student.absence.alert'
    _description = 'Consecutive Absence Alert'
    _auto = False
    _rec_name = 'student_id'
    _order = 'days_absent desc, last_absent_date desc, student_id'

    student_id = fields.Many2one('student.student', string='Student', readonly=True)
    class_id = fields.Many2one('student.class', string='Class', readonly=True)
    days_absent = fields.Integer(string='Absences in a Row', readonly=True)
    since_date = fields.Date(string='Absent Since', readonly=True)
    last_absent_date = fields.Date(string='Last Absence', readonly=True)

    def init(self):
        cr = self.env.cr
        cr.execute("DROP VIEW IF EXISTS student_absence_alert CASCADE")
        cr.execute("""
            CREATE VIEW student_absence_alert AS (
                WITH ranked AS (
                    SELECT l.student_id, l.date, l.status,
                           ROW_NUMBER() OVER (
                               PARTITION BY l.student_id ORDER BY l.date DESC, l.id DESC
                           ) AS rn
                      FROM student_attendance_line l
                     WHERE l.attendance_state = 'done'
                ), stop AS (
                    SELECT student_id, MIN(rn) AS stop_rn
                      FROM ranked
                     WHERE status <> 'absent'
                     GROUP BY student_id
                ), streak AS (
                    SELECT r.student_id,
                           COUNT(*) AS days_absent,
                           MIN(r.date) AS since_date,
                           MAX(r.date) AS last_absent_date
                      FROM ranked r
                      LEFT JOIN stop s ON s.student_id = r.student_id
                     WHERE r.status = 'absent' AND (s.stop_rn IS NULL OR r.rn < s.stop_rn)
                     GROUP BY r.student_id
                )
                SELECT st.student_id AS id,
                       st.student_id,
                       s.class_id,
                       st.days_absent,
                       st.since_date,
                       st.last_absent_date
                  FROM streak st
                  JOIN student_student s ON s.id = st.student_id
                 WHERE s.active AND st.days_absent >= %s
            )
        """ % _threshold(ABSENT_PARAM, 3))

    def action_open_student(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'student.student',
            'res_id': self.student_id.id,
            'view_mode': 'form',
            'target': 'current',
        }


class StudentLateReport(models.Model):
    """Students who came late 5 or more times in one calendar month."""
    _name = 'student.late.report'
    _description = 'Frequently Late Students'
    _auto = False
    _rec_name = 'student_id'
    _order = 'month desc, late_count desc, student_id'

    student_id = fields.Many2one('student.student', string='Student', readonly=True)
    class_id = fields.Many2one('student.class', string='Class', readonly=True)
    month = fields.Date(string='Month', readonly=True)
    late_count = fields.Integer(string='Times Late', readonly=True)

    def init(self):
        cr = self.env.cr
        cr.execute("DROP VIEW IF EXISTS student_late_report CASCADE")
        cr.execute("""
            CREATE VIEW student_late_report AS (
                SELECT ROW_NUMBER() OVER (
                           ORDER BY x.month DESC, x.late_count DESC, x.student_id
                       ) AS id,
                       x.student_id, x.class_id, x.month, x.late_count
                  FROM (
                        SELECT l.student_id,
                               s.class_id,
                               date_trunc('month', l.date)::date AS month,
                               COUNT(*) AS late_count
                          FROM student_attendance_line l
                          JOIN student_student s ON s.id = l.student_id
                         WHERE l.attendance_state = 'done'
                           AND l.status = 'late'
                           AND s.active
                         GROUP BY l.student_id, s.class_id, date_trunc('month', l.date)::date
                        HAVING COUNT(*) >= %s
                       ) x
            )
        """ % _threshold(LATE_PARAM, 5))

    def action_open_student(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'student.student',
            'res_id': self.student_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
