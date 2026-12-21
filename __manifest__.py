{
    'name': 'Hospital Management System',
    'version': '20.0.2.0.0',
    'category': 'Healthcare',
    'summary': 'Patients, appointments, wards and beds, emergency, lab, pharmacy and billing with a live dashboard',
    'description': """
Hospital Management System
==========================
* Live, responsive dashboard with appointments, bed occupancy, emergency queue and revenue
* Patients, doctors, nurses and departments
* Appointments with calendar view and double-booking protection
* Wards, rooms and beds with automatic bed status
* Admissions and discharge workflow
* Emergency triage queue
* Prescriptions, medicine stock and dispensing
* Laboratory requests and results
* Vital signs with abnormal-value alerts
* Patient bills with line items and payments
* Role-based security: receptionist, doctor, nurse, lab technician, pharmacist, billing officer, manager
    """,
    'author': 'ANSR',
    'license': 'LGPL-3',
    'depends': ['base', 'mail'],
    'data': [
        'security/groups.xml',
        'security/ir.access.csv',
        'data/sequences.xml',
        'report/hospital_reports.xml',
        'views/patient_views.xml',
        'views/doctor_views.xml',
        'views/appointment_views.xml',
        'views/inpatient_views.xml',
        'views/clinical_views.xml',
        'views/pharmacy_views.xml',
        'views/billing_views.xml',
        'views/emergency_views.xml',
        'views/dashboard_views.xml',
        'views/menus.xml',
        'wizard/medicine_stock_wizard_views.xml',
    ],
    'demo': [
        'data/demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'hospital_management/static/src/dashboard/dashboard.scss',
            'hospital_management/static/src/dashboard/dashboard.js',
            'hospital_management/static/src/dashboard/dashboard.xml',
        ],
    },
    'icon': '/hospital_management/static/description/icon.png',
    'application': True,
    'installable': True,
}
