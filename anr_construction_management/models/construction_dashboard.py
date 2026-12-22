from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

DASHBOARD_LIMIT = 20000


class ConstructionDashboard(models.AbstractModel):
    """Aggregates everything the dashboard needs in a single call."""

    _name = 'anr.construction.dashboard'
    _description = 'Construction Dashboard'

    @api.model
    def get_dashboard_data(self, months=6):
        months = months if months in (3, 6, 12) else 6

        Project = self.env['anr.construction.project']
        Site = self.env['anr.construction.site']
        Contractor = self.env['anr.construction.contractor']
        Material = self.env['anr.construction.material']
        Expense = self.env['anr.construction.expense']
        Progress = self.env['anr.construction.progress']

        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        window_start = month_start - relativedelta(months=months - 1)

        # ---- projects --------------------------------------------------
        all_projects = Project.search_read(
            [], ['state', 'is_delayed', 'is_over_budget']
        )
        state_counts = defaultdict(int)
        for project in all_projects:
            state_counts[project['state']] += 1

        open_projects = Project.search_read(
            [('state', 'in', ('in_progress', 'on_hold'))],
            [
                'name', 'project_code', 'client_name', 'state', 'budget',
                'spent_amount', 'budget_used_pct', 'is_over_budget', 'progress',
                'expected_end_date', 'is_delayed', 'days_remaining',
            ],
            order='expected_end_date asc, id desc',
        )
        running = [p for p in open_projects if p['state'] == 'in_progress']
        budget_total = sum(p['budget'] for p in open_projects)
        spent_total = sum(p['spent_amount'] for p in open_projects)
        average_progress = (
            sum(p['progress'] for p in running) / len(running) if running else 0.0
        )

        project_rows = [
            {
                'id': p['id'],
                'name': p['name'],
                'code': p['project_code'],
                'client': p['client_name'],
                'state': p['state'],
                'budget': p['budget'],
                'spent': p['spent_amount'],
                'used_pct': p['budget_used_pct'],
                'over_budget': p['is_over_budget'],
                'progress': p['progress'],
                'delayed': p['is_delayed'],
                'days_remaining': p['days_remaining'],
                'end_date': fields.Date.to_string(p['expected_end_date'])
                if p['expected_end_date'] else '',
            }
            for p in open_projects[:8]
        ]

        # ---- expenses --------------------------------------------------
        window_expenses = Expense.search_read(
            [
                ('expense_date', '>=', window_start),
                ('state', 'in', ('approved', 'paid')),
            ],
            ['expense_date', 'amount', 'state', 'expense_category'],
            limit=DASHBOARD_LIMIT,
        )
        series = {}
        for i in range(months):
            start = window_start + relativedelta(months=i)
            series[(start.year, start.month)] = {
                'label': start.strftime('%Y-%m'),
                'paid': 0.0,
                'approved': 0.0,
            }
        categories = defaultdict(float)
        for expense in window_expenses:
            key = (expense['expense_date'].year, expense['expense_date'].month)
            if key in series:
                bucket = 'paid' if expense['state'] == 'paid' else 'approved'
                series[key][bucket] += expense['amount']
            categories[expense['expense_category']] += expense['amount']

        draft_expenses = Expense.search_read(
            [('state', '=', 'draft')],
            ['name', 'project_id', 'amount', 'expense_category', 'expense_date'],
            order='expense_date asc, id asc',
        )
        pending_approvals = [
            {
                'id': e['id'],
                'name': e['name'],
                'project': e['project_id'][1] if e['project_id'] else '',
                'amount': e['amount'],
                'category': e['expense_category'],
                'date': fields.Date.to_string(e['expense_date']),
            }
            for e in draft_expenses[:6]
        ]

        approved_unpaid = Expense.search_read(
            [('state', '=', 'approved')], ['amount']
        )

        # ---- materials -------------------------------------------------
        open_materials = Material.search_read(
            [('state', 'in', ('requested', 'partially_received'))],
            ['name', 'project_id', 'material_category', 'quantity_pending',
             'unit', 'expected_date', 'is_late', 'state'],
        )
        open_materials.sort(
            key=lambda m: (m['expected_date'] is None, m['expected_date'] or today)
        )
        material_rows = [
            {
                'id': m['id'],
                'name': m['name'],
                'project': m['project_id'][1] if m['project_id'] else '',
                'category': m['material_category'],
                'pending': m['quantity_pending'],
                'unit': m['unit'],
                'expected': fields.Date.to_string(m['expected_date'])
                if m['expected_date'] else '',
                'late': m['is_late'],
                'state': m['state'],
            }
            for m in open_materials[:6]
        ]

        # ---- progress reports -----------------------------------------
        recent_reports = [
            {
                'id': r['id'],
                'name': r['name'],
                'project': r['project_id'][1] if r['project_id'] else '',
                'site': r['site_id'][1] if r['site_id'] else '',
                'progress': r['progress_percentage'],
                'state': r['state'],
                'date': fields.Date.to_string(r['report_date']),
            }
            for r in Progress.search_read(
                [('state', 'in', ('submitted', 'approved'))],
                ['name', 'project_id', 'site_id', 'progress_percentage',
                 'state', 'report_date'],
                order='report_date desc, id desc',
                limit=6,
            )
        ]

        # ---- contractors -----------------------------------------------
        contractors = [
            {
                'id': c['id'],
                'name': c['name'],
                'specialization': c['specialization'] or '',
                'contract': c['contract_amount'],
                'committed': c['committed_amount'],
                'balance': c['balance_amount'],
                'used_pct': (c['committed_amount'] * 100.0 / c['contract_amount'])
                if c['contract_amount'] else 0.0,
            }
            for c in Contractor.search_read(
                [('contract_amount', '>', 0)],
                ['name', 'specialization', 'contract_amount',
                 'committed_amount', 'balance_amount'],
                order='contract_amount desc',
                limit=5,
            )
        ]

        currency = self.env.company.currency_id

        return {
            'today': fields.Date.to_string(today),
            'currency': {
                'symbol': currency.symbol or '',
                'position': currency.position or 'before',
                'decimals': currency.decimal_places,
            },
            'totals': {
                'projects': len(all_projects),
                'sites': Site.search_count([]),
                'active_sites': Site.search_count([('state', '=', 'active')]),
                'contractors': Contractor.search_count([]),
                'materials': Material.search_count([]),
                'expenses': Expense.search_count([]),
                'reports': Progress.search_count([]),
            },
            'projects': {
                'running': state_counts['in_progress'],
                'on_hold': state_counts['on_hold'],
                'draft': state_counts['draft'],
                'completed': state_counts['completed'],
                'delayed': sum(1 for p in open_projects if p['is_delayed']),
                'over_budget': sum(1 for p in open_projects if p['is_over_budget']),
                'budget': budget_total,
                'spent': spent_total,
                'progress': average_progress,
            },
            'expenses': {
                'pending_count': len(draft_expenses),
                'pending_amount': sum(e['amount'] for e in draft_expenses),
                'unpaid_count': len(approved_unpaid),
                'unpaid_amount': sum(e['amount'] for e in approved_unpaid),
                'window_total': sum(e['amount'] for e in window_expenses),
            },
            'materials': {
                'open': len(open_materials),
                'late': sum(1 for m in open_materials if m['is_late']),
            },
            'reports': {
                'awaiting': Progress.search_count([('state', '=', 'submitted')]),
            },
            'months': months,
            'series': list(series.values()),
            'categories': sorted(
                [{'key': k, 'amount': v} for k, v in categories.items()],
                key=lambda c: c['amount'],
                reverse=True,
            ),
            'project_rows': project_rows,
            'pending_approvals': pending_approvals,
            'material_rows': material_rows,
            'recent_reports': recent_reports,
            'contractors': contractors,
        }
