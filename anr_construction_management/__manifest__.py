{
    'name': 'ANR Construction Project Management',
    'version': '20.0.1.1.0',
    'category': 'Construction',
    'summary': 'Complete Construction Project Management System',
    'description': """
        ANR Construction Project Management System

        Features:
        - Construction Projects with budget and progress tracking
        - Construction Site Management
        - Contractor Management with contract balances
        - Material Requirements with delivery receipts
        - Project Expenses with approval and budget control
        - Progress Reports with manager approval
        - Responsive dashboard
    """,
    'author': 'ANR',
    'license': 'LGPL-3',

    'depends': [
        'base',
        'mail',
        'web',
    ],

    'data': [
        'security/construction_security.xml',
        'security/ir.access.csv',

        'data/construction_sequence.xml',

        'views/construction_project_views.xml',
        'views/construction_site_views.xml',
        'views/contractor_views.xml',
        'views/material_requirement_views.xml',
        'views/project_expense_views.xml',
        'views/progress_report_views.xml',
        'views/construction_dashboard_views.xml',

        'reports/construction_reports.xml',

        'views/construction_menus.xml',
    ],

    'assets': {
        'web.assets_backend': [
            'anr_construction_management/static/src/scss/dashboard.scss',
            'anr_construction_management/static/src/js/dashboard.js',
            'anr_construction_management/static/src/xml/dashboard.xml',
        ],
    },

    'application': True,
    'installable': True,
}
