{
    'name': 'ANR Real Estate Management',
    'version': '20.0.1.1.0',
    'category': 'Real Estate',
    'summary': 'Complete Real Estate and Property Management System',
    'description': """
        ANR Real Estate Management System

        Features:
        - Property Management with sales and agent commission
        - Property Types
        - Property Owners
        - Tenant Management
        - Real Estate Agents
        - Rental Agreements with automatic rent schedules
        - Rent Payments with partial payments and receipts
        - Property Maintenance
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
        # Security
        'security/real_estate_security.xml',
        'security/ir.access.csv',

        # Sequences and automation
        'data/real_estate_sequence.xml',
        'data/real_estate_mail_data.xml',
        'data/real_estate_cron.xml',

        # Views
        'views/property_type_views.xml',
        'views/property_views.xml',
        'views/owner_views.xml',
        'views/tenant_views.xml',
        'views/agent_views.xml',
        'views/rental_agreement_views.xml',
        'views/rent_payment_views.xml',
        'views/maintenance_views.xml',
        'views/real_estate_dashboard_views.xml',

        # Reports
        'reports/real_estate_reports.xml',

        # Menus
        'views/real_estate_menus.xml',
    ],

    'assets': {
        'web.assets_backend': [
            'anr_real_estate/static/src/scss/dashboard.scss',
            'anr_real_estate/static/src/js/dashboard.js',
            'anr_real_estate/static/src/xml/dashboard.xml',
        ],
    },

    'application': True,
    'installable': True,
}
