/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

const PROJECT = "anr.construction.project";
const SITE = "anr.construction.site";
const CONTRACTOR = "anr.construction.contractor";
const MATERIAL = "anr.construction.material";
const EXPENSE = "anr.construction.expense";
const PROGRESS = "anr.construction.progress";

const PERIODS = [3, 6, 12];

const CATEGORY_COLORS = {
    material: "#cf1020",
    labor: "#1c1b1d",
    equipment: "#f2a900",
    transport: "#6b6b73",
    utility: "#ec7a84",
    other: "#b9b9c0",
};

/* ------------------------------------------------------------------ */
/* Pure helpers                                                        */
/* ------------------------------------------------------------------ */

const pad = (n) => String(n).padStart(2, "0");

const parseDay = (key) => {
    const [year, month, day] = key.split("-").map(Number);
    return new Date(year, month - 1, day);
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

    const max = niceMax(Math.max(0, ...series.map((d) => d.paid + d.approved)));
    const slot = innerWidth / Math.max(series.length, 1);
    const barWidth = Math.max(8, Math.min(46, slot * 0.5));

    const bars = [];
    const labels = [];

    series.forEach((month, index) => {
        const slotX = padLeft + index * slot;
        const paidHeight = (month.paid / max) * innerHeight;
        const approvedHeight = (month.approved / max) * innerHeight;
        const [year, monthNumber] = month.label.split("-").map(Number);
        const date = new Date(year, monthNumber - 1, 1);
        const label = date.toLocaleDateString(
            undefined,
            months > 6 ? { month: "short", year: "2-digit" } : { month: "short" }
        );

        bars.push({
            slotX,
            slotW: slot,
            x: slotX + (slot - barWidth) / 2,
            w: barWidth,
            yPaid: baseline - paidHeight,
            hPaid: paidHeight,
            yApproved: baseline - paidHeight - approvedHeight,
            hApproved: approvedHeight,
            title: _t("%(month)s: %(paid)s paid, %(approved)s approved and unpaid", {
                month: label,
                paid: formatFull(month.paid),
                approved: formatFull(month.approved),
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

function buildDonut(categories, labelOf) {
    const radius = 52;
    const circumference = 2 * Math.PI * radius;
    const total = categories.reduce((sum, c) => sum + c.amount, 0);

    let accumulated = 0;
    return categories.map((category) => {
        const length = total ? (category.amount / total) * circumference : 0;
        const segment = {
            key: category.key,
            label: labelOf(category.key),
            amount: category.amount,
            share: total ? Math.round((category.amount / total) * 100) : 0,
            color: CATEGORY_COLORS[category.key] || CATEGORY_COLORS.other,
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

export class ConstructionDashboard extends Component {
    static template = "anr_construction_management.ConstructionDashboard";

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
            contractors: [],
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
            const data = await this.orm.call("anr.construction.dashboard", "get_dashboard_data", [], {
                months: this.state.months,
            });

            if (requestId !== this.requestId) {
                return;
            }

            this.state.data = data;
            this.state.chart = buildChart(data.series, data.months, (value) => this.formatMoney(value));
            this.state.donut = buildDonut(data.categories, (key) => this.categoryLabel(key));
            this.state.contractors = data.contractors.map((contractor) => ({
                ...contractor,
                pct: Math.min(100, Math.round(contractor.used_pct)),
                over: contractor.balance < 0,
            }));
            this.state.lastUpdated = new Date().toLocaleTimeString(undefined, {
                hour: "2-digit",
                minute: "2-digit",
            });
        } catch (error) {
            console.error("Construction Dashboard Error:", error);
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

    formatPercent(value) {
        return `${Math.round(value || 0)}%`;
    }

    formatDate(key) {
        return shortDate(key);
    }

    barWidth(value) {
        return `width:${Math.max(0, Math.min(100, Math.round(value || 0)))}%`;
    }

    categoryLabel(key) {
        const labels = {
            material: _t("Material"),
            labor: _t("Labor"),
            equipment: _t("Equipment"),
            transport: _t("Transportation"),
            utility: _t("Utilities"),
            other: _t("Other"),
        };
        return labels[key] || key;
    }

    materialLabel(key) {
        const labels = {
            cement: _t("Cement"),
            steel: _t("Steel"),
            bricks: _t("Bricks"),
            sand: _t("Sand"),
            gravel: _t("Gravel"),
            wood: _t("Wood"),
            electrical: _t("Electrical Items"),
            plumbing: _t("Plumbing Items"),
            other: _t("Other"),
        };
        return labels[key] || key;
    }

    unitLabel(key) {
        const labels = {
            kg: _t("kg"),
            ton: _t("tons"),
            bag: _t("bags"),
            piece: _t("pieces"),
            cft: _t("cu ft"),
            sqft: _t("sq ft"),
            meter: _t("m"),
            liter: _t("L"),
        };
        return labels[key] || key;
    }

    projectStateLabel(state) {
        return state === "on_hold" ? _t("On hold") : _t("In progress");
    }

    reportStateLabel(state) {
        return state === "approved" ? _t("Approved") : _t("Awaiting approval");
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

    openProjects() {
        this.action.doAction("anr_construction_management.action_construction_projects");
    }

    openSites() {
        this.action.doAction("anr_construction_management.action_construction_sites");
    }

    openContractors() {
        this.action.doAction("anr_construction_management.action_construction_contractors");
    }

    openMaterials() {
        this.action.doAction("anr_construction_management.action_construction_materials");
    }

    openExpenses() {
        this.action.doAction("anr_construction_management.action_construction_expenses");
    }

    openReports() {
        this.action.doAction("anr_construction_management.action_construction_progress");
    }

    openRunning() {
        this.openList(_t("Projects in progress"), PROJECT, [["state", "=", "in_progress"]]);
    }

    openOpenProjects() {
        this.openList(_t("Open projects"), PROJECT, [["state", "in", ["in_progress", "on_hold"]]]);
    }

    openDelayed() {
        this.openList(_t("Delayed projects"), PROJECT, [
            ["state", "in", ["in_progress", "on_hold"]],
            ["expected_end_date", "<", this.state.data.today],
        ]);
    }

    openOverBudget() {
        this.openList(_t("Projects over budget"), PROJECT, [
            ["state", "in", ["in_progress", "on_hold"]],
            ["is_over_budget", "=", true],
        ]);
    }

    openPendingExpenses() {
        this.openList(_t("Expenses to approve"), EXPENSE, [["state", "=", "draft"]]);
    }

    openUnpaidExpenses() {
        this.openList(_t("Approved expenses awaiting payment"), EXPENSE, [["state", "=", "approved"]]);
    }

    openOpenMaterials() {
        this.openList(_t("Materials awaiting delivery"), MATERIAL, [
            ["state", "in", ["requested", "partially_received"]],
        ]);
    }

    openAwaitingReports() {
        this.openList(_t("Reports awaiting approval"), PROGRESS, [["state", "=", "submitted"]]);
    }

    newProject() {
        this.openForm(PROJECT, _t("New Project"));
    }

    newExpense() {
        this.openForm(EXPENSE, _t("New Expense"));
    }

    newReport() {
        this.openForm(PROGRESS, _t("New Progress Report"));
    }

    openProject(id) {
        this.openForm(PROJECT, _t("Project"), id);
    }

    openExpense(id) {
        this.openForm(EXPENSE, _t("Expense"), id);
    }

    openMaterial(id) {
        this.openForm(MATERIAL, _t("Material Requirement"), id);
    }

    openReport(id) {
        this.openForm(PROGRESS, _t("Progress Report"), id);
    }

    openContractor(id) {
        this.openForm(CONTRACTOR, _t("Contractor"), id);
    }

    onRowKeydown(ev, callback) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            callback();
        }
    }
}

registry.category("actions").add("construction_dashboard", ConstructionDashboard);
