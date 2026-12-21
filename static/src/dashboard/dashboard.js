import { Component, onMounted, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const REFRESH_MS = 60000;
const RING_RADIUS = 52;
const RING_LENGTH = 2 * Math.PI * RING_RADIUS;

export class HospitalDashboard extends Component {
    static template = "hospital_management.Dashboard";

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = proxy({
            data: null,
            loading: true,
            error: false,
            updatedAt: "",
        });
        this.timer = null;

        onWillStart(async () => {
            await this.load();
        });
        onMounted(() => {
            this.timer = setInterval(() => this.load(true), REFRESH_MS);
        });
        onWillUnmount(() => {
            clearInterval(this.timer);
        });
    }

    async load(silent = false) {
        if (!silent) {
            this.state.loading = true;
        }
        try {
            this.state.data = await this.orm.call("hospital.dashboard", "get_data", []);
            this.state.error = false;
            this.state.updatedAt = new Date().toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
            });
        } catch (error) {
            if (!silent) {
                this.state.error = true;
            }
        }
        this.state.loading = false;
    }

    // ---------------------------------------------------------------- display
    get greeting() {
        const hour = new Date().getHours();
        if (hour < 12) {
            return _t("Good morning");
        }
        if (hour < 18) {
            return _t("Good afternoon");
        }
        return _t("Good evening");
    }

    get todayLabel() {
        return new Date().toLocaleDateString(undefined, {
            weekday: "long",
            day: "numeric",
            month: "long",
            year: "numeric",
        });
    }

    get leadKpis() {
        return this.state.data.kpis.filter((k) => k.tone === "primary" || k.tone === "alert");
    }

    get plainKpis() {
        return this.state.data.kpis.filter((k) => k.tone === "plain");
    }

    get weekMax() {
        return Math.max(1, ...this.state.data.week.map((d) => d.count));
    }

    get revenueMax() {
        return Math.max(1, ...this.state.data.revenue.map((m) => m.amount));
    }

    get priorityMax() {
        return Math.max(1, ...this.state.data.priority.map((p) => p.count));
    }

    barStyle(value, max) {
        const pct = value ? Math.max((value / max) * 100, 6) : 0;
        return `height: ${pct}%`;
    }

    widthStyle(value, max) {
        const pct = value ? Math.max((value / max) * 100, 4) : 0;
        return `width: ${pct}%`;
    }

    get ringArray() {
        const rate = Math.min(this.state.data.beds.rate, 100);
        const filled = (rate / 100) * RING_LENGTH;
        return `${filled.toFixed(1)} ${(RING_LENGTH - filled).toFixed(1)}`;
    }

    get ringRadius() {
        return RING_RADIUS;
    }

    money(value) {
        const { symbol, position, decimals } = this.state.data.currency;
        const number = (value || 0).toLocaleString(undefined, {
            minimumFractionDigits: 0,
            maximumFractionDigits: decimals || 0,
        });
        return position === "before" ? `${symbol}${number}` : `${number} ${symbol}`.trim();
    }

    // ---------------------------------------------------------------- actions
    openKpi(kpi) {
        this.openList(kpi.model, kpi.name, kpi.domain);
    }

    openList(model, name, domain = []) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain,
        });
    }

    openRecord(model, resId) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
        });
    }

    createRecord(model) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("hospital_management.dashboard", HospitalDashboard);
