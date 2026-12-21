from collections import Counter
from datetime import timedelta

from odoo import api, fields, models

DASHBOARD_LIMIT = 20000


class LibraryDashboard(models.AbstractModel):
    """Aggregates everything the dashboard needs in a single call."""

    _name = 'library.dashboard'
    _description = 'Library Dashboard'

    @api.model
    def get_dashboard_data(self, period=30):
        period = period if period in (7, 30, 90) else 30

        Book = self.env['library.book']
        Member = self.env['library.member']
        Issue = self.env['library.issue']

        today = fields.Date.context_today(self)
        start = today - timedelta(days=period - 1)
        soon = today + timedelta(days=3)

        # ---- collection ------------------------------------------------
        books = Book.search_read(
            [], ['category_id', 'total_copies', 'available_copies']
        )
        copies = sum(b['total_copies'] for b in books)
        available = sum(b['available_copies'] for b in books)

        categories = {}
        for book in books:
            name = book['category_id'][1] if book['category_id'] else 'Uncategorised'
            entry = categories.setdefault(name, {'name': name, 'copies': 0, 'titles': 0})
            entry['copies'] += book['total_copies']
            entry['titles'] += 1
        top_categories = sorted(
            categories.values(), key=lambda c: c['copies'], reverse=True
        )[:6]

        # ---- loans -----------------------------------------------------
        on_loan = Issue.search_count([('state', '=', 'issued')])
        overdue_records = Issue.search_read(
            [('state', '=', 'issued'), ('due_date', '<', today)],
            ['name', 'book_id', 'member_id', 'due_date', 'fine_per_day'],
            order='due_date asc',
        )
        due_soon = Issue.search_count([
            ('state', '=', 'issued'),
            ('due_date', '>=', today),
            ('due_date', '<=', soon),
        ])

        overdue_list = []
        accruing = 0.0
        for record in overdue_records:
            days = (today - record['due_date']).days
            fine = days * record['fine_per_day']
            accruing += fine
            if len(overdue_list) < 8:
                overdue_list.append({
                    'id': record['id'],
                    'name': record['name'],
                    'book': record['book_id'][1] if record['book_id'] else '',
                    'member': record['member_id'][1] if record['member_id'] else '',
                    'due_date': fields.Date.to_string(record['due_date']),
                    'days': days,
                    'fine': fine,
                })

        # ---- fines awaiting collection --------------------------------
        unpaid_records = Issue.search_read(
            [('fine_state', '=', 'unpaid')],
            ['due_date', 'return_date', 'fine_per_day'],
        )
        unpaid_amount = 0.0
        for record in unpaid_records:
            if record['return_date'] and record['return_date'] > record['due_date']:
                days = (record['return_date'] - record['due_date']).days
                unpaid_amount += days * record['fine_per_day']

        # ---- circulation in the period --------------------------------
        issued_in_period = Issue.search_read(
            [
                ('issue_date', '>=', start),
                ('state', 'in', ('issued', 'returned')),
            ],
            ['book_id', 'issue_date'],
            limit=DASHBOARD_LIMIT,
        )
        returned_in_period = Issue.search_read(
            [('return_date', '>=', start), ('state', '=', 'returned')],
            ['return_date'],
            limit=DASHBOARD_LIMIT,
        )

        series = {}
        for i in range(period):
            day = start + timedelta(days=i)
            series[day] = {'date': fields.Date.to_string(day), 'issued': 0, 'returned': 0}
        for record in issued_in_period:
            if record['issue_date'] in series:
                series[record['issue_date']]['issued'] += 1
        for record in returned_in_period:
            if record['return_date'] in series:
                series[record['return_date']]['returned'] += 1

        popular = Counter(
            record['book_id'][1] for record in issued_in_period if record['book_id']
        ).most_common(5)

        # ---- recent activity ------------------------------------------
        recent = []
        for record in Issue.search_read(
            [('state', 'in', ('issued', 'returned'))],
            ['name', 'book_id', 'member_id', 'state', 'issue_date', 'return_date'],
            order='write_date desc, id desc',
            limit=8,
        ):
            when = record['return_date'] if record['state'] == 'returned' else record['issue_date']
            recent.append({
                'id': record['id'],
                'name': record['name'],
                'book': record['book_id'][1] if record['book_id'] else '',
                'member': record['member_id'][1] if record['member_id'] else '',
                'state': record['state'],
                'date': fields.Date.to_string(when) if when else '',
            })

        currency = self.env.company.currency_id

        return {
            'today': fields.Date.to_string(today),
            'currency': {
                'symbol': currency.symbol or '',
                'position': currency.position or 'before',
                'decimals': currency.decimal_places,
            },
            'totals': {
                'titles': len(books),
                'copies': copies,
                'available': available,
                'on_loan': on_loan,
                'overdue': len(overdue_records),
                'due_soon': due_soon,
                'members': Member.search_count([]),
                'active_members': Member.search_count([('membership_status', '=', 'active')]),
                'issues': Issue.search_count([]),
            },
            'fines': {
                'unpaid': unpaid_amount,
                'accruing': accruing,
            },
            'period': {
                'days': period,
                'issued': len(issued_in_period),
                'returned': len(returned_in_period),
                'new_members': Member.search_count([('join_date', '>=', start)]),
            },
            'series': list(series.values()),
            'categories': top_categories,
            'popular': [{'name': name, 'count': count} for name, count in popular],
            'overdue': overdue_list,
            'recent': recent,
        }
