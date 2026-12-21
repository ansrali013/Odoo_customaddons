{
    'name': 'Movie Ticket Management',
    'version': '20.0.1.0.0',
    'summary': 'Manage movies, cinemas, screens, showtimes and ticket bookings',

    'description': """
        Movie Ticket Management System for Odoo 20.

        Features:
        - Movie management
        - Cinema and screen management
        - Seat management
        - Showtime scheduling
        - Ticket booking
        - Sales and accounting integration
        - Website ticket booking
        - POS integration
        - Dark Cinematic Dashboard
    """,

    'category': 'Services',
    'author': 'ANSR',
    'license': 'LGPL-3',

    'depends': [
        'base',
        'contacts',
        'product',
        'sale_management',
        'account',
        'website',
        'website_sale',
        'point_of_sale',
        'stock',
    ],

    'data': [
        'security/ir.access.csv',
        'data/sequence.xml',

        'views/movie_views.xml',
        'views/cinema_views.xml',
        'views/screen_views.xml',
        'views/seat_views.xml',
        'views/showtime_views.xml',
        'views/booking_views.xml',
        'views/ticket_views.xml',
        'views/menu_views.xml',
        'views/dashboard_menu.xml',
    ],

    'assets': {
        'web.assets_backend': [
            'movie_ticket_management/static/src/js/dashboard.js',
            'movie_ticket_management/static/src/xml/dashboard.xml',
            'movie_ticket_management/static/src/scss/dashboard.scss',
        ],
    },

    'installable': True,
    'application': True,
}
