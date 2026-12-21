{
    'name': 'Student Management',
    'version': '20.0.1.2.0',
    'category': 'Education',
    'summary': 'Students, classes, attendance, exams and fee management with an ANSR dashboard',
    'description': """
Student Management
==================
* Dashboard with live school figures and quick actions
* Student profiles (photo, attendance, academic average, fee status)
* Classes, subjects, daily attendance sheets (present / absent / late / leave)
* Exams, marks entry and printable marksheets
* Student fees linked to Odoo Invoicing
* ANSR branded login page
    """,
    'author': 'ANSR',
    'license': 'LGPL-3',
    'depends': ['base', 'survey', 'account'],
    'data': [
        'security/ir.access.csv',
        'data/sequence_data.xml',
        'data/dynamic_field_cron.xml',
        'report/marksheet_report.xml',
        'views/academic_views.xml',
        'views/student_views.xml',
        'views/attendance_views.xml',
        'views/exam_views.xml',
        'views/attendance_alert_views.xml',
        'views/dashboard_views.xml',
        'views/fees_views.xml',
        'views/kanban_views.xml',
        'views/menu_views.xml',
        'views/login_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'student_management/static/src/scss/ansr_ui.scss',
            'student_management/static/src/scss/dashboard.scss',
        ],
        'web.assets_frontend': [
            'student_management/static/src/css/login.css',
            'student_management/static/src/js/login.js',
        ],
    },
    'installable': True,
    'application': True,
}
