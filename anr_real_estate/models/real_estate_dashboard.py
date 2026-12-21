from collections import Counter
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

DASHBOARD_LIMIT = 20000
PRIORITY_RANK = {'urgent': 3, 'high': 2, 'normal': 1, 'low': 0}


class RealEstateDashboard(models.AbstractModel):
    """Aggregates everything the dashboard needs in a single call."""

    _name = 'real.estate.dashboard'
    _description = 'Real Estate Dashboard'

    @api.model
    def get_dashboard_data(self, months=6):
        months = months if months in (3, 6, 12) else 6

        Property = self.env['real.estate.property']
        Agreement = self.env['real.estate.rental.agreement']
        Payment = self.env['real.estate.rent.payment']
        Maintenance = self.env['real.estate.maintenance']

        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        month_end = month_start + relativedelta(months=1) - timedelta(days=1)
        window_start = month_start - relativedelta(months=months - 1)

        # ---- properties ------------------------------------------------
        properties = Property.search_read(
            [], ['property_status', 'property_type_id', 'property_for']
        )
        status_counts = Counter(p['property_status'] for p in properties)
        type_counts = Counter(
            p['property_type_id'][1] if p['property_type_id'] else 'No type'
            for p in properties
        )
        total = len(properties)
        not_sold = total - status_counts.get('sold', 0)
        occupancy = round(status_counts.get('rented', 0) * 100 / not_sold) if not_sold else 0

        # ---- agreements ------------------------------------------------
        running = Agreement.search_read([('state', '=', 'running')], ['monthly_rent'])
        rent_roll = sum(a['monthly_rent'] for a in running)

        expiring_domain = [
            ('state', 'in', ('running', 'confirmed')),
            ('end_date', '>=', today),
            ('end_date', '<=', today + timedelta(days=60)),
        ]
        expiring_total = Agreement.search_count(expiring_domain)
        expiring = [
            {
                'id': a['id'],
                'name': a['name'],
                'property': a['property_id'][1] if a['property_id'] else '',
                'tenant': a['tenant_id'][1] if a['tenant_id'] else '',
                'end_date': fields.Date.to_string(a['end_date']),
                'days': (a['end_date'] - today).days,
                'rent': a['monthly_rent'],
            }
            for a in Agreement.search_read(
                expiring_domain,
                ['name', 'property_id', 'tenant_id', 'end_date', 'monthly_rent'],
                order='end_date asc',
                limit=6,
            )
        ]

        # ---- rent collection -------------------------------------------
        window_payments = Payment.search_read(
            [
                ('due_date', '>=', window_start),
                ('due_date', '<=', month_end),
                ('state', '!=', 'cancelled'),
            ],
            ['due_date', 'amount_due', 'amount_paid'],
            limit=DASHBOARD_LIMIT,
        )
        series = {}
        for i in range(months):
            start = window_start + relativedelta(months=i)
            series[(start.year, start.month)] = {
                'label': start.strftime('%Y-%m'),
                'due': 0.0,
                'collected': 0.0,
            }
        for payment in window_payments:
            key = (payment['due_date'].year, payment['due_date'].month)
            if key in series:
                series[key]['due'] += payment['amount_due']
                series[key]['collected'] += payment['amount_paid']

        overdue_records = Payment.search_read(
            [('state', 'in', ('draft', 'partial')), ('due_date', '<', today)],
            ['name', 'agreement_id', 'property_id', 'tenant_id', 'due_date',
             'amount_due', 'amount_paid'],
            order='due_date asc',
        )
        overdue_amount = 0.0
        overdue_list = []
        for record in overdue_records:
            remaining = record['amount_due'] - record['amount_paid']
            overdue_amount += remaining
            if len(overdue_list) < 8:
                overdue_list.append({
                    'id': record['id'],
                    'name': record['name'],
                    'property': record['property_id'][1] if record['property_id'] else '',
                    'tenant': record['tenant_id'][1] if record['tenant_id'] else '',
                    'due_date': fields.Date.to_string(record['due_date']),
                    'days': (today - record['due_date']).days,
                    'remaining': remaining,
                })

        due_this_month = sum(
            p['amount_due'] - p['amount_paid']
            for p in Payment.search_read(
                [
                    ('state', 'in', ('draft', 'partial')),
                    ('due_date', '>=', today),
                    ('due_date', '<=', month_end),
                ],
                ['amount_due', 'amount_paid'],
            )
        )

        recent_payments = [
            {
                'id': p['id'],
                'name': p['name'],
                'property': p['property_id'][1] if p['property_id'] else '',
                'tenant': p['tenant_id'][1] if p['tenant_id'] else '',
                'amount': p['amount_paid'],
                'state': p['state'],
                'date': fields.Date.to_string(p['payment_date']) if p['payment_date'] else '',
            }
            for p in Payment.search_read(
                [('state', 'in', ('paid', 'partial'))],
                ['name', 'property_id', 'tenant_id', 'amount_paid', 'state', 'payment_date'],
                order='write_date desc, id desc',
                limit=6,
            )
        ]

        # ---- maintenance -----------------------------------------------
        open_requests = Maintenance.search_read(
            [('state', 'in', ('draft', 'in_progress'))],
            ['name', 'property_id', 'maintenance_type', 'priority', 'state', 'request_date'],
        )
        open_requests.sort(
            key=lambda r: (-PRIORITY_RANK.get(r['priority'], 1), r['request_date'])
        )
        maintenance_list = [
            {
                'id': r['id'],
                'name': r['name'],
                'property': r['property_id'][1] if r['property_id'] else '',
                'type': r['maintenance_type'],
                'priority': r['priority'],
                'state': r['state'],
                'days': (today - r['request_date']).days,
            }
            for r in open_requests[:6]
        ]

        # ---- sales -----------------------------------------------------
        sales = Property.search_read(
            [('property_status', '=', 'sold'), ('sold_date', '>=', window_start)],
            ['sold_price', 'commission_amount'],
        )

        currency = self.env.company.currency_id

        return {
            'today': fields.Date.to_string(today),
            'currency': {
                'symbol': currency.symbol or '',
                'position': currency.position or 'before',
                'decimals': currency.decimal_places,
            },
            'totals': {
                'properties': total,
                'available': status_counts.get('available', 0),
                'rented': status_counts.get('rented', 0),
                'sold': status_counts.get('sold', 0),
                'maintenance': status_counts.get('maintenance', 0),
                'occupancy': occupancy,
                'owners': self.env['real.estate.owner'].search_count([]),
                'tenants': self.env['real.estate.tenant'].search_count([]),
                'agents': self.env['real.estate.agent'].search_count([]),
                'agreements': Agreement.search_count([]),
            },
            'rent': {
                'roll': rent_roll,
                'overdue': overdue_amount,
                'overdue_count': len(overdue_records),
                'due_this_month': due_this_month,
                'collected': sum(s['collected'] for s in series.values()),
                'due': sum(s['due'] for s in series.values()),
            },
            'agreements': {
                'running': len(running),
                'expiring': expiring_total,
            },
            'maintenance': {
                'open': len(open_requests),
                'urgent': sum(1 for r in open_requests if r['priority'] == 'urgent'),
            },
            'sales': {
                'count': len(sales),
                'value': sum(s['sold_price'] for s in sales),
                'commission': sum(s['commission_amount'] for s in sales),
            },
            'months': months,
            'series': list(series.values()),
            'types': [
                {'name': name, 'count': count}
                for name, count in type_counts.most_common(6)
            ],
            'expiring': expiring,
            'overdue': overdue_list,
            'recent_payments': recent_payments,
            'maintenance_list': maintenance_list,
        }
