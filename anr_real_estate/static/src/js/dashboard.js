/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

const PROPERTY = "real.estate.property";
const OWNER = "real.estate.owner";
const TENANT = "real.estate.tenant";
const AGENT = "real.estate.agent";
const AGREEMENT = "real.estate.rental.agreement";
const PAYMENT = "real.estate.rent.payment";
const MAINTENANCE = "real.estate.maintenance";

const PERIODS = [3, 6, 12];

const STATUS_COLORS = {
    available: "#179a6b",
    rented: "#1b5fc9",
    maintenance: "#d98a0b",
    sold: "#64748b",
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

const monthEnd = (key) => {
    const date = parseDay(key);
    return toDayKey(new Date(date.getFullYear(), date.getMonth() + 1, 0));
};

const shortDate = (key) =>
    key ? parseDay(key).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "";

const compactFormat = new Intl.NumberFormat(undefined, {
    notation: "compact",
    maximumFractionDigits: 1,
});

function niceMax(value) {
    if (value <= 0) {
        return 1;
    }
    const magnitude = 10 ** Math.floor(Math.log10(value));
    const normalized = value / magnitude;
    const nice = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
    return nice * magnitude;
}

function buildChart(series, months, formatFull) {
    const width = 720;
    const height = 240;
    const padLeft = 48;
    const padRight = 8;
    const padTop = 12;
    const padBottom = 28;
    const innerWidth = width - padLeft - padRight;
    const innerHeight = height - padTop - padBottom;
    const baseline = padTop + innerHeight;

    const max = niceMax(Math.max(0, ...series.map((d) => Math.max(d.due, d.collected))));
    const slot = innerWidth / Math.max(series.length, 1);
    const barWidth = Math.max(4, Math.min(34, slot * 0.34));

    const bars = [];
    const labels = [];

    series.forEach((month, index) => {
        const slotX = padLeft + index * slot;
        const dueHeight = (month.due / max) * innerHeight;
        const collectedHeight = (month.collected / max) * innerHeight;
        const [year, monthNumber] = month.label.split("-").map(Number);
        const date = new Date(year, monthNumber - 1, 1);
        const label = date.toLocaleDateString(
            undefined,
            months > 6 ? { month: "short", year: "2-digit" } : { month: "short" }
        );

        bars.push({
            slotX,
            slotW: slot,
            xDue: slotX + slot / 2 - barWidth - 1,
            xCollected: slotX + slot / 2 + 1,
            w: barWidth,
            yDue: baseline - dueHeight,
            hDue: dueHeight,
            yCollected: baseline - collectedHeight,
            hCollected: collectedHeight,
            title: _t("%(month)s: %(collected)s collected of %(due)s due", {
                month: label,
                collected: formatFull(month.collected),
                due: formatFull(month.due),
            }),
        });
        labels.push({ x: slotX + slot / 2, text: label });
    });

    const ticks = [];
    for (let k = 0; k <= 4; k++) {
        ticks.push({
            y: baseline - (innerHeight * k) / 4,
            label: compactFormat.format((max * k) / 4),
        });
    }

    return { bars, labels, ticks, plotTop: padTop, plotHeight: innerHeight };
}

function buildDonut(totals) {
    const radius = 52;
    const circumference = 2 * Math.PI * radius;
    const parts = [
        { key: "available", label: _t("Available"), value: totals.available },
        { key: "rented", label: _t("Rented"), value: totals.rented },
        { key: "maintenance", label: _t("Under maintenance"), value: totals.maintenance },
        { key: "sold", label: _t("Sold"), value: totals.sold },
    ];
    const total = parts.reduce((sum, part) => sum + part.value, 0);

    let accumulated = 0;
    return parts.map((part) => {
        const length = total ? (part.value / total) * circumference : 0;
        const segment = {
            ...part,
            color: STATUS_COLORS[part.key],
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

export class RealEstateDashboard extends Component {
    static template = "anr_real_estate.RealEstateDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.periods = PERIODS;
        this.requestId = 0;

        this.state = proxy({
            loading: true,
            refreshing: false,
            error: false,
            months: 6,
            lastUpdated: "",
            data: null,
            chart: { bars: [], labels: [], ticks: [], plotTop: 0, plotHeight: 0 },
            donut: [],
            types: [],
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
            const data = await this.orm.call("real.estate.dashboard", "get_dashboard_data", [], {
                months: this.state.months,
            });

            if (requestId !== this.requestId) {
                return;
            }

            const topType = data.types.length ? data.types[0].count : 0;

            this.state.data = data;
            this.state.chart = buildChart(data.series, data.months, (value) => this.formatMoney(value));
            this.state.donut = buildDonut(data.totals);
            this.state.types = data.types.map((type) => ({
                ...type,
                pct: topType ? Math.max(6, Math.round((type.count / topType) * 100)) : 0,
            }));
            this.state.lastUpdated = new Date().toLocaleTimeString(undefined, {
                hour: "2-digit",
                minute: "2-digit",
            });
        } catch (error) {
            console.error("Real Estate Dashboard Error:", error);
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

    async setMonths(months) {
        if (months === this.state.months) {
            return;
        }
        this.state.months = months;
        await this.loadDashboardData();
    }

    /* ---------------------------- formatting -------------------------- */

    formatMoney(value) {
        const currency = this.state.data
            ? this.state.data.currency
            : { symbol: "", position: "before", decimals: 2 };
        const number = new Intl.NumberFormat(undefined, {
            minimumFractionDigits: currency.decimals,
            maximumFractionDigits: currency.decimals,
        }).format(value || 0);
        if (!currency.symbol) {
            return number;
        }
        return currency.position === "after"
            ? `${number} ${currency.symbol}`
            : `${currency.symbol} ${number}`;
    }

    formatDate(key) {
        return shortDate(key);
    }

    typeLabel(type) {
        const labels = {
            electrical: _t("Electrical"),
            plumbing: _t("Plumbing"),
            painting: _t("Painting"),
            cleaning: _t("Cleaning"),
            structural: _t("Structural"),
            other: _t("Other"),
        };
        return labels[type] || type;
    }

    priorityLabel(priority) {
        const labels = {
            urgent: _t("Urgent"),
            high: _t("High"),
            normal: _t("Normal"),
            low: _t("Low"),
        };
        return labels[priority] || priority;
    }

    paymentLabel(state) {
        return state === "paid" ? _t("Paid") : _t("Partial");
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

    openProperties() {
        this.action.doAction("anr_real_estate.action_real_estate_property");
    }

    openOwners() {
        this.action.doAction("anr_real_estate.action_real_estate_owner");
    }

    openTenants() {
        this.action.doAction("anr_real_estate.action_real_estate_tenant");
    }

    openAgents() {
        this.action.doAction("anr_real_estate.action_real_estate_agent");
    }

    openAgreements() {
        this.action.doAction("anr_real_estate.action_real_estate_agreement");
    }

    openPayments() {
        this.action.doAction("anr_real_estate.action_real_estate_payment");
    }

    openMaintenanceList() {
        this.action.doAction("anr_real_estate.action_real_estate_maintenance");
    }

    openRented() {
        this.openList(_t("Rented properties"), PROPERTY, [["property_status", "=", "rented"]]);
    }

    openRunningAgreements() {
        this.openList(_t("Running agreements"), AGREEMENT, [["state", "=", "running"]]);
    }

    openCollected() {
        this.openList(_t("Rent received"), PAYMENT, [["state", "in", ["paid", "partial"]]]);
    }

    openOverdue() {
        this.openList(_t("Overdue rent"), PAYMENT, [
            ["state", "in", ["draft", "partial"]],
            ["due_date", "<", this.state.data.today],
        ]);
    }

    openDueThisMonth() {
        const today = this.state.data.today;
        this.openList(_t("Rent due this month"), PAYMENT, [
            ["state", "in", ["draft", "partial"]],
            ["due_date", ">=", today],
            ["due_date", "<=", monthEnd(today)],
        ]);
    }

    openExpiring() {
        const today = this.state.data.today;
        this.openList(_t("Agreements ending within 60 days"), AGREEMENT, [
            ["state", "in", ["confirmed", "running"]],
            ["end_date", ">=", today],
            ["end_date", "<=", addDays(today, 60)],
        ]);
    }

    openOpenMaintenance() {
        this.openList(_t("Open maintenance requests"), MAINTENANCE, [
            ["state", "in", ["draft", "in_progress"]],
        ]);
    }

    openSold() {
        this.openList(_t("Sold properties"), PROPERTY, [["property_status", "=", "sold"]]);
    }

    newAgreement() {
        this.openForm(AGREEMENT, _t("New Agreement"));
    }

    newProperty() {
        this.openForm(PROPERTY, _t("New Property"));
    }

    newTenant() {
        this.openForm(TENANT, _t("New Tenant"));
    }

    openPayment(id) {
        this.openForm(PAYMENT, _t("Rent Payment"), id);
    }

    openAgreement(id) {
        this.openForm(AGREEMENT, _t("Rental Agreement"), id);
    }

    openMaintenance(id) {
        this.openForm(MAINTENANCE, _t("Maintenance"), id);
    }

    onRowKeydown(ev, callback) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            callback();
        }
    }
}

registry.category("actions").add("real_estate_dashboard", RealEstateDashboard);
