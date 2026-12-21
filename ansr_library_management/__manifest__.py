{
    'name': 'ANR Library Management',
    'version': '20.0.1.1.0',
    'category': 'Services/Library',
    'summary': 'Complete Library Management System',
    'description': """
        Professional Library Management System.
        Manage Books, Categories, Authors, Publishers, Members,
        Issues, Returns, Renewals, Fines and Reports, with a
        responsive dashboard.
    """,
    'author': 'ANR',
    'license': 'LGPL-3',

    'depends': [
        'base',
        'mail',
        'web',
    ],

    'data': [
        # Security
        'security/library_security.xml',
        'security/ir.access.csv',

        # Sequences and default data
        'data/library_sequence.xml',
        'data/library_settings_data.xml',
        'data/library_mail_data.xml',
        'data/library_cron.xml',

        # Views
        'views/library_category_views.xml',
        'views/library_author_views.xml',
        'views/library_publisher_views.xml',
        'views/library_book_views.xml',
        'views/library_member_views.xml',
        'views/library_issue_views.xml',
        'views/library_settings_views.xml',
        'views/library_dashboard_views.xml',

        # Reports
        'reports/library_reports.xml',

        # Menus (Load after actions)
        'views/library_menus.xml',
    ],

    'assets': {
        'web.assets_backend': [
            'ansr_library_management/static/src/scss/dashboard.scss',
            'ansr_library_management/static/src/js/dashboard.js',
            'ansr_library_management/static/src/xml/dashboard.xml',
        ],
    },

    'application': True,
    'installable': True,
}
