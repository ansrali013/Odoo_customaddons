from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models

PRIORITY_ORDER = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}


class HospitalDashboard(models.AbstractModel):
    _name = 'hospital.dashboard'
    _description = 'Hospital Dashboard Data Provider'

    # ------------------------------------------------------------------ helpers
    def _user_tz(self):
        return pytz.timezone(self.env.context.get('tz') or self.env.user.tz or 'UTC')

    def _day_range(self, local_date):
        """UTC naive [start, end) boundaries of a local calendar day."""
        tz = self._user_tz()
        start = tz.localize(datetime.combine(local_date, time.min))
        end = tz.localize(datetime.combine(local_date + timedelta(days=1), time.min))
        return (start.astimezone(pytz.utc).replace(tzinfo=None),
                end.astimezone(pytz.utc).replace(tzinfo=None))

    def _local(self, value):
        return fields.Datetime.context_timestamp(self, value) if value else None

    def _can_read(self, model):
        return self.env[model].has_access('read')

    def _count(self, model, domain):
        if not self._can_read(model):
            return None
        return self.env[model].search_count(domain)

    def _rows(self, model, domain, order, limit=6):
        if not self._can_read(model):
            return None
        return self.env[model].search(domain, order=order, limit=limit)

    def _kpi(self, key, label, model, domain, name, icon, tone, hint=''):
        value = self._count(model, domain)
        return {
            'key': key, 'label': label, 'value': value, 'icon': icon, 'tone': tone, 'hint': hint,
            'model': model, 'domain': domain, 'name': name,
        } if value is not None else None

    # --------------------------------------------------------------------- data
    @api.model
    def get_data(self):
        today = fields.Date.context_today(self)
        today_start, today_end = self._day_range(today)
        now = fields.Datetime.now()
        company = self.env.company
        currency = company.currency_id

        kpis = []

        def add(kpi):
            if kpi:
                kpis.append(kpi)

        todays_domain = [('appointment_date', '>=', today_start), ('appointment_date', '<', today_end),
                         ('state', '!=', 'cancelled')]
        add(self._kpi('appointments_today', 'Appointments today', 'hospital.appointment',
                      todays_domain, 'Appointments today', 'fa-calendar-check-o', 'primary'))
        add(self._kpi('admitted', 'Admitted patients', 'hospital.admission',
                      [('state', '=', 'admitted')], 'Admitted patients', 'fa-bed', 'primary'))
        emergency_open = [('state', 'in', ('waiting', 'in_treatment'))]
        add(self._kpi('emergency_open', 'Open emergency cases', 'hospital.emergency',
                      emergency_open, 'Open emergency cases', 'fa-ambulance', 'alert'))
        add(self._kpi('patients', 'Patients', 'hospital.patient', [], 'Patients', 'fa-users', 'plain'))
        add(self._kpi('doctors', 'Doctors', 'hospital.doctor', [], 'Doctors', 'fa-user-md', 'plain'))
        add(self._kpi('beds_free', 'Beds available', 'hospital.bed',
                      [('state', '=', 'available')], 'Available beds', 'fa-check-square-o', 'plain'))
        add(self._kpi('labs_pending', 'Lab tests pending', 'hospital.lab.test',
                      [('state', 'in', ('requested', 'in_progress'))], 'Pending lab tests',
                      'fa-flask', 'plain'))
        add(self._kpi('bills_due', 'Bills awaiting payment', 'hospital.bill',
                      [('state', '=', 'confirmed')], 'Bills awaiting payment', 'fa-file-text-o', 'plain'))
        add(self._kpi('low_stock', 'Low-stock medicines', 'hospital.medicine',
                      [('is_low_stock', '=', True)], 'Low-stock medicines', 'fa-medkit', 'plain'))
        add(self._kpi('vitals_alert', 'Vital signs to review (24h)', 'hospital.vital.signs',
                      [('is_abnormal', '=', True), ('recorded_at', '>=', now - timedelta(hours=24))],
                      'Vital signs to review', 'fa-heartbeat', 'plain'))

        # ---- appointments, last 7 days (local days, oldest first)
        week = []
        if self._can_read('hospital.appointment'):
            first = today - timedelta(days=6)
            start, _end = self._day_range(first)
            appts = self.env['hospital.appointment'].search_read(
                [('appointment_date', '>=', start), ('appointment_date', '<', today_end),
                 ('state', '!=', 'cancelled')], ['appointment_date'])
            buckets = {}
            for appt in appts:
                local_day = self._local(appt['appointment_date']).date()
                buckets[local_day] = buckets.get(local_day, 0) + 1
            for offset in range(7):
                day = first + timedelta(days=offset)
                week.append({'label': day.strftime('%a'), 'date': day.isoformat(),
                             'count': buckets.get(day, 0), 'is_today': day == today})

        # ---- beds
        beds = None
        if self._can_read('hospital.bed'):
            groups = self.env['hospital.bed']._read_group([], ['state'], ['__count'])
            counts = {state: count for state, count in groups}
            total = sum(counts.values())
            usable = total - counts.get('maintenance', 0)
            occupied = counts.get('occupied', 0)
            beds = {
                'total': total, 'occupied': occupied, 'available': counts.get('available', 0),
                'maintenance': counts.get('maintenance', 0),
                'rate': round(occupied / usable * 100) if usable else 0,
            }

        # ---- emergency by priority
        priority = []
        if self._can_read('hospital.emergency'):
            groups = self.env['hospital.emergency']._read_group(emergency_open, ['priority'], ['__count'])
            counts = {p: c for p, c in groups}
            for key, label in (('critical', 'Critical'), ('high', 'High'),
                               ('medium', 'Medium'), ('low', 'Low')):
                priority.append({'key': key, 'label': label, 'count': counts.get(key, 0)})

        # ---- revenue, last 6 months (paid bills)
        revenue = []
        if self._can_read('hospital.bill'):
            first_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
            months = []
            cursor = today.replace(day=1)
            for _i in range(6):
                months.append(cursor)
                cursor = (cursor - timedelta(days=1)).replace(day=1)
            months.reverse()
            bills = self.env['hospital.bill'].search_read(
                [('state', '=', 'paid'), ('bill_date', '>=', months[0])], ['bill_date', 'amount'])
            sums = {}
            for bill in bills:
                key = bill['bill_date'].replace(day=1)
                sums[key] = sums.get(key, 0.0) + bill['amount']
            revenue = [{'label': m.strftime('%b'), 'amount': round(sums.get(m, 0.0), 2),
                        'is_current': m == today.replace(day=1)} for m in months]

        # ---- lists
        lists = {}
        rows = self._rows('hospital.appointment', todays_domain, 'appointment_date asc', 8)
        if rows is not None:
            lists['appointments'] = [{
                'id': r.id, 'title': r.patient_id.name, 'sub': r.doctor_id.name,
                'time': self._local(r.appointment_date).strftime('%H:%M'),
                'state': r.state, 'state_label': dict(r._fields['state'].selection)[r.state],
                'model': 'hospital.appointment',
            } for r in rows]

        rows = self._rows('hospital.emergency', emergency_open, 'arrival_date asc', 30)
        if rows is not None:
            ordered = sorted(rows, key=lambda r: (PRIORITY_ORDER.get(r.priority, 9), r.arrival_date))[:6]
            lists['emergency'] = [{
                'id': r.id, 'title': r.patient_name, 'sub': (r.symptoms or '').split('\n')[0][:60],
                'time': self._local(r.arrival_date).strftime('%H:%M'),
                'state': r.priority, 'state_label': dict(r._fields['priority'].selection)[r.priority],
                'model': 'hospital.emergency',
            } for r in ordered]

        rows = self._rows('hospital.admission', [('state', '=', 'admitted')], 'admission_date desc', 6)
        if rows is not None:
            lists['admissions'] = [{
                'id': r.id, 'title': r.patient_id.name,
                'sub': '%s - %s' % (r.ward_id.name, r.bed_id.name),
                'time': self._local(r.admission_date).strftime('%d %b'),
                'state': 'admitted', 'state_label': self.env._('Admitted'),
                'model': 'hospital.admission',
            } for r in rows]

        rows = self._rows('hospital.lab.test', [('state', 'in', ('requested', 'in_progress'))],
                          'priority desc, test_date asc', 6)
        if rows is not None:
            lists['labs'] = [{
                'id': r.id, 'title': r.test_name, 'sub': r.patient_id.name,
                'time': self._local(r.test_date).strftime('%d %b'),
                'state': r.priority, 'state_label': dict(r._fields['priority'].selection)[r.priority],
                'model': 'hospital.lab.test',
            } for r in rows]

        rows = self._rows('hospital.medicine', [('is_low_stock', '=', True)], 'stock_qty asc', 6)
        if rows is not None:
            lists['stock'] = [{
                'id': r.id, 'title': r.name, 'sub': r.medicine_code or '',
                'time': '%g' % r.stock_qty,
                'state': 'critical' if r.stock_qty <= 0 else 'high',
                'state_label': self.env._('Out of stock') if r.stock_qty <= 0 else self.env._('Low'),
                'model': 'hospital.medicine',
            } for r in rows]

        month_start = today.replace(day=1)
        revenue_month = None
        if self._can_read('hospital.bill'):
            groups = self.env['hospital.bill']._read_group(
                [('state', '=', 'paid'), ('bill_date', '>=', month_start)], [], ['amount:sum'])
            revenue_month = groups[0][0] if groups else 0.0

        return {
            'user': self.env.user.name,
            'company': company.name,
            'today': today.isoformat(),
            'currency': {'symbol': currency.symbol or '', 'position': currency.position or 'after',
                         'decimals': currency.decimal_places},
            'kpis': kpis,
            'week': week,
            'beds': beds,
            'priority': priority,
            'revenue': revenue,
            'revenue_month': revenue_month,
            'lists': lists,
            'quick': [q for q in (
                self._quick('hospital.patient', 'New patient', 'fa-user-plus'),
                self._quick('hospital.appointment', 'Book appointment', 'fa-calendar-plus-o'),
                self._quick('hospital.emergency', 'Register emergency', 'fa-ambulance'),
                self._quick('hospital.admission', 'Admit patient', 'fa-bed'),
            ) if q],
        }

    def _quick(self, model, label, icon):
        if self.env[model].has_access('create'):
            return {'model': model, 'label': label, 'icon': icon}
        return None
