/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

const MOVIE = "movie.ticket.movie";
const CINEMA = "movie.ticket.cinema";
const SCREEN = "movie.ticket.screen";
const SHOWTIME = "movie.ticket.showtime";
const BOOKING = "movie.ticket.booking";
const TICKET = "movie.ticket.ticket";

const PERIODS = [7, 30, 90];
const BOOKING_LIMIT = 3000;
const UPCOMING_LIMIT = 6;

const STATUS_COLORS = {
    confirmed: "#38e1ff",
    draft: "#a98bff",
    cancelled: "#ff5470",
};

/* ------------------------------------------------------------------ */
/* Pure helpers                                                        */
/* ------------------------------------------------------------------ */

const pad = (n) => String(n).padStart(2, "0");

const localDateKey = (date) =>
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

// Odoo stores and serves datetimes in UTC as "YYYY-MM-DD HH:mm:ss".
const toServerDatetime = (date) =>
    date.toISOString().slice(0, 19).replace("T", " ");

const parseServerDatetime = (value) =>
    new Date(value.replace(" ", "T") + "Z");

const formatFloatTime = (value) => {
    let hours = Math.floor(value);
    let minutes = Math.round((value - hours) * 60);
    if (minutes === 60) {
        hours += 1;
        minutes = 0;
    }
    return `${pad(hours)}:${pad(minutes)}`;
};

const amountFormat = new Intl.NumberFormat(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
});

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

function buildChart(days) {
    const width = 720;
    const height = 240;
    const padLeft = 48;
    const padRight = 8;
    const padTop = 12;
    const padBottom = 28;
    const innerWidth = width - padLeft - padRight;
    const innerHeight = height - padTop - padBottom;

    const max = niceMax(Math.max(0, ...days.map((d) => d.paid + d.pending)));
    const slot = innerWidth / days.length;
    const barWidth = Math.max(2, slot * 0.68);
    const labelStep = days.length <= 7 ? 1 : days.length <= 30 ? 5 : 10;
    const baseline = padTop + innerHeight;

    const bars = [];
    const labels = [];

    days.forEach((day, index) => {
        const slotX = padLeft + index * slot;
        const x = slotX + (slot - barWidth) / 2;
        const paidHeight = (day.paid / max) * innerHeight;
        const pendingHeight = (day.pending / max) * innerHeight;
        const dateLabel = day.date.toLocaleDateString(undefined, {
            day: "numeric",
            month: "short",
        });

        bars.push({
            x,
            w: barWidth,
            slotX,
            slotW: slot,
            yPaid: baseline - paidHeight,
            hPaid: paidHeight,
            yPending: baseline - paidHeight - pendingHeight,
            hPending: pendingHeight,
            title: _t("%(date)s: %(paid)s paid, %(pending)s pending", {
                date: dateLabel,
                paid: amountFormat.format(day.paid),
                pending: amountFormat.format(day.pending),
            }),
        });

        if (index % labelStep === 0) {
            labels.push({ x: slotX + slot / 2, text: dateLabel });
        }
    });

    const ticks = [];
    for (let k = 0; k <= 4; k++) {
        ticks.push({
            y: baseline - (innerHeight * k) / 4,
            label: compactFormat.format((max * k) / 4),
        });
    }

    return { bars, labels, ticks, baseline, plotHeight: innerHeight, plotTop: padTop };
}

function buildDonut(status) {
    const radius = 52;
    const circumference = 2 * Math.PI * radius;
    const total = status.confirmed + status.draft + status.cancelled;
    const labels = {
        confirmed: _t("Confirmed"),
        draft: _t("Draft"),
        cancelled: _t("Cancelled"),
    };

    let accumulated = 0;
    return ["confirmed", "draft", "cancelled"].map((key) => {
        const value = status[key];
        const length = total ? (value / total) * circumference : 0;
        const segment = {
            key,
            label: labels[key],
            value,
            color: STATUS_COLORS[key],
            dasharray: `${length} ${circumference - length}`,
            offset: -accumulated,
        };
        accumulated += length;
        return segment;
    });
}

function describeShowDate(dateKey) {
    const [year, month, day] = dateKey.split("-").map(Number);
    const date = new Date(year, month - 1, day);
    const now = new Date();
    const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const diff = Math.round((date - todayStart) / 86400000);

    let weekday = date.toLocaleDateString(undefined, { weekday: "short" });
    if (diff === 0) {
        weekday = _t("Today");
    } else if (diff === 1) {
        weekday = _t("Tomorrow");
    }

    return {
        day,
        month: date.toLocaleDateString(undefined, { month: "short" }),
        weekday,
    };
}

/* ------------------------------------------------------------------ */
/* Component                                                           */
/* ------------------------------------------------------------------ */

export class MovieTicketDashboard extends Component {
    static template = "movie_ticket_management.MovieTicketDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.periods = PERIODS;
        this.requestId = 0;
        this.periodStart = "";
        this.pendingBookingIds = [];

        this.state = proxy({
            loading: true,
            refreshing: false,
            error: false,
            period: 30,
            cinemaId: 0,
            cinemas: [],
            lastUpdated: "",
            truncated: false,
            totals: { movies: 0, cinemas: 0, shows: 0, bookings: 0 },
            kpi: {
                paidRevenue: 0,
                pendingRevenue: 0,
                bookings: 0,
                tickets: 0,
                checkinsToday: 0,
                paidBookings: 0,
                unpaidBookings: 0,
                paidShare: 0,
            },
            donut: [],
            donutTotal: 0,
            chart: { bars: [], labels: [], ticks: [], baseline: 0, plotHeight: 0, plotTop: 0 },
            topMovies: [],
            upcomingShows: [],
            recentBookings: [],
        });

        onWillStart(async () => {
            await this.loadDashboardData();
        });
    }

    /* -------------------------- data loading ------------------------- */

    async loadDashboardData() {
        const requestId = ++this.requestId;
        if (!this.state.loading) {
            this.state.refreshing = true;
        }
        this.state.error = false;

        try {
            const days = this.state.period;
            const now = new Date();
            const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
            const periodStart = new Date(
                now.getFullYear(),
                now.getMonth(),
                now.getDate() - (days - 1)
            );
            const todayKey = localDateKey(now);
            const nowFloat = now.getHours() + now.getMinutes() / 60;
            this.periodStart = toServerDatetime(periodStart);

            const [
                totalMovies,
                totalCinemas,
                cinemaRecords,
                totalShows,
                totalBookings,
                bookingRecords,
                upcomingRecords,
                checkinsToday,
            ] = await Promise.all([
                this.orm.searchCount(MOVIE, []),
                this.orm.searchCount(CINEMA, []),
                this.orm.searchRead(CINEMA, [], ["name"], { order: "name" }),
                this.orm.searchCount(SHOWTIME, this.cinemaDomain("screen_id.")),
                this.orm.searchCount(BOOKING, this.cinemaDomain("showtime_id.screen_id.")),
                this.orm.searchRead(
                    BOOKING,
                    [
                        ["booking_date", ">=", this.periodStart],
                        ...this.cinemaDomain("showtime_id.screen_id."),
                    ],
                    [
                        "name",
                        "partner_id",
                        "showtime_id",
                        "booking_date",
                        "total_amount",
                        "state",
                        "payment_state",
                        "seat_ids",
                    ],
                    { order: "booking_date desc", limit: BOOKING_LIMIT }
                ),
                this.orm.searchRead(
                    SHOWTIME,
                    [
                        ["show_date", ">=", todayKey],
                        ["state", "in", ["scheduled", "ongoing"]],
                        ...this.cinemaDomain("screen_id."),
                    ],
                    ["movie_id", "screen_id", "show_date", "start_time", "end_time", "state"],
                    { order: "show_date asc, start_time asc", limit: UPCOMING_LIMIT * 2 }
                ),
                this.orm.searchCount(TICKET, [
                    ["state", "=", "used"],
                    ...this.cinemaDomain("showtime_id.screen_id."),
                    ["check_in_time", ">=", toServerDatetime(todayStart)],
                ]),
            ]);

            const upcoming = upcomingRecords
                .filter((show) => show.show_date !== todayKey || show.end_time > nowFloat)
                .slice(0, UPCOMING_LIMIT);

            // Second round: names for the bookings' movies, plus seat
            // occupancy for the upcoming shows.
            const bookedShowtimeIds = [
                ...new Set(
                    bookingRecords.map((b) => b.showtime_id && b.showtime_id[0]).filter(Boolean)
                ),
            ];
            const upcomingIds = upcoming.map((show) => show.id);
            const screenIds = [
                ...new Set(upcoming.map((show) => show.screen_id && show.screen_id[0]).filter(Boolean)),
            ];

            const [showtimeRecords, upcomingBookings, screenRecords] = await Promise.all([
                bookedShowtimeIds.length
                    ? this.orm.read(SHOWTIME, bookedShowtimeIds, ["movie_id"])
                    : [],
                upcomingIds.length
                    ? this.orm.searchRead(
                          BOOKING,
                          [
                              ["showtime_id", "in", upcomingIds],
                              ["state", "=", "confirmed"],
                          ],
                          ["showtime_id", "seat_ids"]
                      )
                    : [],
                screenIds.length ? this.orm.read(SCREEN, screenIds, ["capacity"]) : [],
            ]);

            if (requestId !== this.requestId) {
                return;
            }

            /* ---- bookings aggregation ---- */
            const movieByShowtime = {};
            for (const showtime of showtimeRecords) {
                movieByShowtime[showtime.id] = showtime.movie_id
                    ? showtime.movie_id[1]
                    : _t("Unknown movie");
            }

            const dayMap = new Map();
            for (let i = 0; i < days; i++) {
                const date = new Date(
                    periodStart.getFullYear(),
                    periodStart.getMonth(),
                    periodStart.getDate() + i
                );
                dayMap.set(localDateKey(date), { date, paid: 0, pending: 0 });
            }

            const status = { draft: 0, confirmed: 0, cancelled: 0 };
            const movieMap = new Map();
            const pendingIds = [];
            let paidRevenue = 0;
            let pendingRevenue = 0;
            let tickets = 0;
            let paidBookings = 0;
            let unpaidBookings = 0;

            for (const booking of bookingRecords) {
                status[booking.state] = (status[booking.state] || 0) + 1;
                if (booking.state !== "confirmed") {
                    continue;
                }

                const amount = booking.total_amount || 0;
                const seats = (booking.seat_ids || []).length;
                const isPaid = booking.payment_state === "paid";
                const day = booking.booking_date
                    ? dayMap.get(localDateKey(parseServerDatetime(booking.booking_date)))
                    : null;

                tickets += seats;
                if (isPaid) {
                    paidRevenue += amount;
                    paidBookings += 1;
                    if (day) {
                        day.paid += amount;
                    }
                } else {
                    pendingRevenue += amount;
                    unpaidBookings += 1;
                    pendingIds.push(booking.id);
                    if (day) {
                        day.pending += amount;
                    }
                }

                const movieName =
                    movieByShowtime[booking.showtime_id && booking.showtime_id[0]] ||
                    _t("Unknown movie");
                const entry = movieMap.get(movieName) || { name: movieName, tickets: 0, revenue: 0 };
                entry.tickets += seats;
                entry.revenue += amount;
                movieMap.set(movieName, entry);
            }

            this.pendingBookingIds = pendingIds;

            /* ---- top movies ---- */
            const ranked = [...movieMap.values()]
                .sort((a, b) => b.tickets - a.tickets)
                .slice(0, 5);
            const topTickets = ranked.length ? ranked[0].tickets : 0;
            const topMovies = ranked.map((entry) => ({
                name: entry.name,
                tickets: entry.tickets,
                revenue: amountFormat.format(entry.revenue),
                pct: topTickets ? Math.max(4, Math.round((entry.tickets / topTickets) * 100)) : 0,
            }));

            /* ---- upcoming shows ---- */
            const soldByShowtime = {};
            for (const booking of upcomingBookings) {
                const id = booking.showtime_id[0];
                soldByShowtime[id] = (soldByShowtime[id] || 0) + (booking.seat_ids || []).length;
            }
            const capacityByScreen = {};
            for (const screen of screenRecords) {
                capacityByScreen[screen.id] = screen.capacity || 0;
            }
            const showStateLabels = {
                scheduled: _t("Scheduled"),
                ongoing: _t("Ongoing"),
            };
            const upcomingShows = upcoming.map((show) => {
                const sold = soldByShowtime[show.id] || 0;
                const capacity = capacityByScreen[show.screen_id && show.screen_id[0]] || 0;
                return {
                    id: show.id,
                    movie: show.movie_id ? show.movie_id[1] : _t("Unknown movie"),
                    screen: show.screen_id ? show.screen_id[1] : "",
                    ...describeShowDate(show.show_date),
                    time: `${formatFloatTime(show.start_time)} to ${formatFloatTime(show.end_time)}`,
                    sold,
                    capacity,
                    pct: capacity ? Math.min(100, Math.round((sold / capacity) * 100)) : 0,
                    state: show.state,
                    stateLabel: showStateLabels[show.state] || show.state,
                };
            });

            /* ---- recent bookings ---- */
            const bookingStateLabels = {
                draft: _t("Draft"),
                confirmed: _t("Confirmed"),
                cancelled: _t("Cancelled"),
            };
            const recentBookings = bookingRecords.slice(0, 7).map((booking) => ({
                id: booking.id,
                name: booking.name,
                partner: booking.partner_id ? booking.partner_id[1] : "",
                movie:
                    movieByShowtime[booking.showtime_id && booking.showtime_id[0]] ||
                    (booking.showtime_id ? booking.showtime_id[1] : ""),
                seats: (booking.seat_ids || []).length,
                amount: amountFormat.format(booking.total_amount || 0),
                state: booking.state,
                stateLabel: bookingStateLabels[booking.state] || booking.state,
                isPaid: booking.payment_state === "paid",
                paymentLabel: booking.payment_state === "paid" ? _t("Paid") : _t("Unpaid"),
                when: booking.booking_date
                    ? parseServerDatetime(booking.booking_date).toLocaleString(undefined, {
                          day: "numeric",
                          month: "short",
                          hour: "2-digit",
                          minute: "2-digit",
                      })
                    : "",
            }));

            /* ---- commit to state ---- */
            this.state.cinemas = cinemaRecords.map((c) => ({ id: c.id, name: c.name }));
            this.state.totals = {
                movies: totalMovies,
                cinemas: totalCinemas,
                shows: totalShows,
                bookings: totalBookings,
            };
            this.state.kpi = {
                paidRevenue,
                pendingRevenue,
                bookings: bookingRecords.length,
                tickets,
                checkinsToday,
                paidBookings,
                unpaidBookings,
                paidShare: status.confirmed ? Math.round((paidBookings / status.confirmed) * 100) : 0,
            };
            this.state.donut = buildDonut(status);
            this.state.donutTotal = status.confirmed + status.draft + status.cancelled;
            this.state.chart = buildChart([...dayMap.values()]);
            this.state.topMovies = topMovies;
            this.state.upcomingShows = upcomingShows;
            this.state.recentBookings = recentBookings;
            this.state.truncated = bookingRecords.length >= BOOKING_LIMIT;
            this.state.lastUpdated = new Date().toLocaleTimeString(undefined, {
                hour: "2-digit",
                minute: "2-digit",
            });
        } catch (error) {
            console.error("Movie Dashboard Error:", error);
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

    get cinemaName() {
        const cinema = this.state.cinemas.find((c) => c.id === this.state.cinemaId);
        return cinema ? cinema.name : "";
    }

    /**
     * Domain fragment limiting records to the selected cinema. `prefix` is the
     * path from the record to its screen, e.g. "showtime_id.screen_id.".
     */
    cinemaDomain(prefix) {
        return this.state.cinemaId ? [[`${prefix}cinema_id`, "=", this.state.cinemaId]] : [];
    }

    async setCinema(value) {
        const id = Number(value) || 0;
        if (id === this.state.cinemaId) {
            return;
        }
        this.state.cinemaId = id;
        await this.loadDashboardData();
    }

    async setPeriod(days) {
        if (days === this.state.period) {
            return;
        }
        this.state.period = days;
        await this.loadDashboardData();
    }

    /* ---------------------------- formatting ------------------------- */

    formatAmount(amount) {
        return amountFormat.format(amount || 0);
    }

    /* ---------------------------- navigation ------------------------- */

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

    openMovies() {
        this.action.doAction("movie_ticket_management.action_movie_ticket_movie");
    }

    openCinemas() {
        this.action.doAction("movie_ticket_management.action_movie_ticket_cinema");
    }

    openShows() {
        if (this.state.cinemaId) {
            this.openList(_t("Showtimes"), SHOWTIME, this.cinemaDomain("screen_id."));
            return;
        }
        this.action.doAction("movie_ticket_management.action_movie_ticket_showtime");
    }

    openBookings() {
        if (this.state.cinemaId) {
            this.openList(_t("Bookings"), BOOKING, this.cinemaDomain("showtime_id.screen_id."));
            return;
        }
        this.action.doAction("movie_ticket_management.action_movie_ticket_booking");
    }

    openPeriodBookings() {
        this.openList(_t("Bookings in the last %s days", this.state.period), BOOKING, [
            ["booking_date", ">=", this.periodStart],
            ...this.cinemaDomain("showtime_id.screen_id."),
        ]);
    }

    openPendingPayments() {
        this.openList(_t("Bookings awaiting payment"), BOOKING, [
            ["id", "in", this.pendingBookingIds],
        ]);
    }

    openPeriodTickets() {
        this.openList(_t("Tickets"), TICKET, [
            ["create_date", ">=", this.periodStart],
            ...this.cinemaDomain("showtime_id.screen_id."),
        ]);
    }

    openCheckinsToday() {
        const now = new Date();
        const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        this.openList(_t("Checked in today"), TICKET, [
            ["state", "=", "used"],
            ["check_in_time", ">=", toServerDatetime(todayStart)],
            ...this.cinemaDomain("showtime_id.screen_id."),
        ]);
    }

    newBooking() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("New Booking"),
            res_model: BOOKING,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openBooking(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: BOOKING,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openShow(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: SHOWTIME,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    onRowKeydown(ev, id) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.openBooking(id);
        }
    }
}

registry.category("actions").add("movie_ticket_management_dashboard", MovieTicketDashboard);
