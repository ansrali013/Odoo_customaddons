/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

const BOOK = "library.book";
const MEMBER = "library.member";
const ISSUE = "library.issue";

const PERIODS = [7, 30, 90];

const COLORS = {
    available: "#3ddc6b",
    onLoan: "#f2c53d",
    overdue: "#ff7a59",
};

/* ------------------------------------------------------------------ */
/* Pure helpers                                                        */
/* ------------------------------------------------------------------ */

const pad = (n) => String(n).padStart(2, "0");

const parseDay = (key) => {
    const [year, month, day] = key.split("-").map(Number);
    return new Date(year, month - 1, day);
};

const toDayKey = (date) =>
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

const addDays = (key, days) => {
    const date = parseDay(key);
    date.setDate(date.getDate() + days);
    return toDayKey(date);
};

const shortDate = (key) =>
    key ? parseDay(key).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "";

const roundedMax = (value) => {
    if (value <= 4) {
        return 4;
    }
    return Math.ceil(value / 4) * 4;
};

function buildChart(series) {
    const width = 720;
    const height = 240;
    const padLeft = 40;
    const padRight = 8;
    const padTop = 12;
    const padBottom = 28;
    const innerWidth = width - padLeft - padRight;
    const innerHeight = height - padTop - padBottom;
    const baseline = padTop + innerHeight;

    const max = roundedMax(Math.max(0, ...series.map((d) => Math.max(d.issued, d.returned))));
    const slot = innerWidth / Math.max(series.length, 1);
    const barWidth = Math.max(1.5, slot * 0.34);
    const labelStep = series.length <= 7 ? 1 : series.length <= 30 ? 5 : 10;

    const bars = [];
    const labels = [];

    series.forEach((day, index) => {
        const slotX = padLeft + index * slot;
        const issuedHeight = (day.issued / max) * innerHeight;
        const returnedHeight = (day.returned / max) * innerHeight;
        const label = shortDate(day.date);

        bars.push({
            slotX,
            slotW: slot,
            xIssued: slotX + slot / 2 - barWidth - 0.5,
            xReturned: slotX + slot / 2 + 0.5,
            w: barWidth,
            yIssued: baseline - issuedHeight,
            hIssued: issuedHeight,
            yReturned: baseline - returnedHeight,
            hReturned: returnedHeight,
            title: _t("%(date)s: %(issued)s issued, %(returned)s returned", {
                date: label,
                issued: day.issued,
                returned: day.returned,
            }),
        });

        if (index % labelStep === 0) {
            labels.push({ x: slotX + slot / 2, text: label });
        }
    });

    const ticks = [];
    for (let k = 0; k <= 4; k++) {
        ticks.push({
            y: baseline - (innerHeight * k) / 4,
            label: String(Math.round((max * k) / 4)),
        });
    }

    return { bars, labels, ticks, plotTop: padTop, plotHeight: innerHeight };
}

function buildDonut(totals) {
    const radius = 52;
    const circumference = 2 * Math.PI * radius;
    const onTime = Math.max(0, totals.on_loan - totals.overdue);
    const parts = [
        { key: "available", label: _t("Available"), value: totals.available, color: COLORS.available },
        { key: "onLoan", label: _t("On loan"), value: onTime, color: COLORS.onLoan },
        { key: "overdue", label: _t("Overdue"), value: totals.overdue, color: COLORS.overdue },
    ];
    const total = parts.reduce((sum, part) => sum + part.value, 0);

    let accumulated = 0;
    return parts.map((part) => {
        const length = total ? (part.value / total) * circumference : 0;
        const segment = {
            ...part,
            dasharray: `${length} ${circumference - length}`,
            offset: -accumulated,
        };
        accumulated += length;
        return segment;
    });
}

/* ------------------------------------------------------------------ */
/* Component                                                           */
/* ------------------------------------------------------------------ */

export class LibraryDashboard extends Component {
    static template = "ansr_library_management.LibraryDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.periods = PERIODS;
        this.requestId = 0;

        this.state = proxy({
            loading: true,
            refreshing: false,
            error: false,
            period: 30,
            lastUpdated: "",
            data: null,
            chart: { bars: [], labels: [], ticks: [], plotTop: 0, plotHeight: 0 },
            donut: [],
            categories: [],
            popular: [],
        });

        onWillStart(async () => {
            await this.loadDashboardData();
        });
    }

    /* ---------------------------- loading ----------------------------- */

    async loadDashboardData() {
        const requestId = ++this.requestId;
        if (!this.state.loading) {
            this.state.refreshing = true;
        }
        this.state.error = false;

        try {
            const data = await this.orm.call("library.dashboard", "get_dashboard_data", [], {
                period: this.state.period,
            });

            if (requestId !== this.requestId) {
                return;
            }

            const topCategory = data.categories.length ? data.categories[0].copies : 0;
            const topPopular = data.popular.length ? data.popular[0].count : 0;

            this.state.data = data;
            this.state.chart = buildChart(data.series);
            this.state.donut = buildDonut(data.totals);
            this.state.categories = data.categories.map((category) => ({
                ...category,
                pct: topCategory ? Math.max(4, Math.round((category.copies / topCategory) * 100)) : 0,
            }));
            this.state.popular = data.popular.map((book) => ({
                ...book,
                pct: topPopular ? Math.max(6, Math.round((book.count / topPopular) * 100)) : 0,
            }));
            this.state.lastUpdated = new Date().toLocaleTimeString(undefined, {
                hour: "2-digit",
                minute: "2-digit",
            });
        } catch (error) {
            console.error("Library Dashboard Error:", error);
            if (requestId === this.requestId) {
                this.state.error = true;
            }
        } finally {
            if (requestId === this.requestId) {
                this.state.loading = false;
                this.state.refreshing = false;
            }
        }
    }

    async setPeriod(days) {
        if (days === this.state.period) {
            return;
        }
        this.state.period = days;
        await this.loadDashboardData();
    }

    /* ---------------------------- formatting -------------------------- */

    formatMoney(value) {
        const currency = this.state.data ? this.state.data.currency : { symbol: "", position: "before", decimals: 2 };
        const number = new Intl.NumberFormat(undefined, {
            minimumFractionDigits: currency.decimals,
            maximumFractionDigits: currency.decimals,
        }).format(value || 0);
        if (!currency.symbol) {
            return number;
        }
        return currency.position === "after" ? `${number} ${currency.symbol}` : `${currency.symbol} ${number}`;
    }

    formatDate(key) {
        return shortDate(key);
    }

    activityLabel(state) {
        return state === "returned" ? _t("Returned") : _t("Issued");
    }

    /* ---------------------------- navigation -------------------------- */

    openList(name, resModel, domain = []) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain,
            target: "current",
        });
    }

    openForm(resModel, name, resId = false) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openBooks() {
        this.action.doAction("ansr_library_management.action_library_book");
    }

    openMembers() {
        this.action.doAction("ansr_library_management.action_library_member");
    }

    openIssues() {
        this.action.doAction("ansr_library_management.action_library_issue");
    }

    openAvailableBooks() {
        this.openList(_t("Available books"), BOOK, [["available_copies", ">", 0]]);
    }

    openOnLoan() {
        this.openList(_t("Books on loan"), ISSUE, [["state", "=", "issued"]]);
    }

    openOverdue() {
        this.openList(_t("Overdue books"), ISSUE, [
            ["state", "=", "issued"],
            ["due_date", "<", this.state.data.today],
        ]);
    }

    openDueSoon() {
        const today = this.state.data.today;
        this.openList(_t("Due in the next 3 days"), ISSUE, [
            ["state", "=", "issued"],
            ["due_date", ">=", today],
            ["due_date", "<=", addDays(today, 3)],
        ]);
    }

    openUnpaidFines() {
        this.openList(_t("Unpaid fines"), ISSUE, [["fine_state", "=", "unpaid"]]);
    }

    newIssue() {
        this.openForm(ISSUE, _t("New Issue"));
    }

    newBook() {
        this.openForm(BOOK, _t("New Book"));
    }

    newMember() {
        this.openForm(MEMBER, _t("New Member"));
    }

    openIssue(id) {
        this.openForm(ISSUE, _t("Book Issue"), id);
    }

    onRowKeydown(ev, id) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.openIssue(id);
        }
    }
}

registry.category("actions").add("library_management_dashboard", LibraryDashboard);
