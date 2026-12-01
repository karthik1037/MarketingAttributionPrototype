document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("kpi-filters");
    if (!form) return;

    const byId = id => document.getElementById(id);
    const money = n => `${n < 0 ? "-" : ""}$${Math.abs(n).toLocaleString("en-US", {
        minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    const count = n => n.toLocaleString("en-US");
    const pct = n => n === null ? "—" : `${n.toFixed(2)}%`;
    const colors = ["#D9481F", "#F2B134", "#3E6B35", "#B8A99C", "#6B4A3A"];
    const charts = {};
    let latestRequest = 0;

    function card(name, value, working) {
        byId(`kpi-${name}-value`).textContent = value;
        byId(`kpi-${name}-working`).textContent = working;
    }

    function chart(id, type, labels, datasets, options = {}) {
        charts[id]?.destroy();
        delete charts[id];
        const canvas = byId(id);
        canvas.parentElement.hidden = !datasets;
        if (!datasets || typeof Chart === "undefined") return;
        charts[id] = new Chart(canvas, {
            type,
            data: { labels, datasets },
            options: { responsive: true, maintainAspectRatio: false, ...options }
        });
    }

    const axis = (title, extra = {}) =>
        ({ beginAtZero: true, title: { display: true, text: title }, ...extra });

    const slices = values => [{ data: values, backgroundColor: colors }];

    function render(d) {
        const unavailable = "Not available";
        const e = d.evidence, t = d.tracking, r = d.response,
              c = d.conversion, h = d.confidence;

        card("evidence", e ? pct(e.value) : unavailable, e
            ? `${e.tagged} tagged + ${e.responses} responses − ${e.both} with both = ${e.E}; (${e.E} ÷ ${e.P}) × 100. ${e.neither} purchases lack both.`
            : "The website does not record complete UTM tags yet.");
        chart("kpi-evidence-chart", "doughnut",
            ["Tags only", "Response only", "Both", "Neither"],
            e && slices([e.tagged - e.both, e.responses - e.both, e.both, e.neither]));

        card("tracking", t ? pct(t.value) : unavailable, t
            ? `(${count(t.C)} ÷ ${count(t.D)}) × 100 on Instagram, Facebook and TikTok journeys.`
            : "The website does not record platform, UTM medium or UTM campaign yet.");
        chart("kpi-tracking-chart", "bar", t && t.platforms.map(p => p.platform), t && [
            { label: "Complete", data: t.platforms.map(p => p.complete), backgroundColor: colors[2] },
            { label: "Incomplete", data: t.platforms.map(p => p.incomplete), backgroundColor: colors[0] }
        ], { scales: { x: { stacked: true }, y: axis("Journeys", { stacked: true }) } });

        card("response", pct(r.value),
            `(${r.V} ÷ ${r.P}) × 100. ${r.P - r.V} purchases lack a usable response.`);
        chart("kpi-response-chart", "bar", Object.keys(r.breakdown),
            [{ label: "Purchases", data: Object.values(r.breakdown), backgroundColor: colors[1] }],
            { scales: { y: axis("Purchases", { ticks: { precision: 0 } }) } });

        const channels = d.by_channel.map(x => x.channel);
        card("conversion", pct(c.value), `(${count(c.P)} ÷ ${count(c.J)}) × 100` +
            (d.source === "live" ? " (purchasing visitors ÷ all visitors)." : "."));
        chart("kpi-conversion-chart", "bar", channels,
            [{ label: "Conversion rate (%)", data: d.by_channel.map(x => x.conversion),
               backgroundColor: colors[0] }],
            { scales: { y: axis("%") } });

        card("revenue", money(d.revenue.value),
            `Sum of net revenue after discounts across ${d.revenue.orders} purchases.`);
        chart("kpi-revenue-chart", "bar", channels,
            [{ label: "Net revenue ($)", data: d.by_channel.map(x => x.revenue),
               backgroundColor: colors[2] }],
            { scales: { y: axis("USD") } });

        card("confidence", h ? pct(h.value) : unavailable, h
            ? `(${h.H} ÷ ${h.P}) × 100 purchases labeled High.`
            : "Live orders have no confidence label. The rule must be defined and validated first.");
        chart("kpi-confidence-chart", "doughnut", h && Object.keys(h.breakdown),
            h && slices(Object.values(h.breakdown)));

        const money_card = byId("kpi-balance");
        money_card.classList.remove("gain", "loss");
        if (d.cost) {
            const balance = d.cost.balance;
            if (balance !== 0) money_card.classList.add(balance < 0 ? "loss" : "gain");
            card("balance", money(balance),
                `${money(d.revenue.value)} net revenue − ${money(d.cost.value)} allocated marketing cost. ` +
                (balance < 0 ? "Marketing spend is higher than revenue."
                    : balance > 0 ? "Revenue is higher than marketing spend." : ""));
        } else {
            card("balance", unavailable, "The website does not record marketing cost, so gain or loss cannot be calculated.");
        }

        const monthly = [{ label: "Net revenue ($)", data: d.monthly.map(m => m.revenue),
                           backgroundColor: colors[2], borderColor: colors[2] }];
        if (d.cost) {
            monthly.push({ label: "Marketing cost ($)", data: d.monthly.map(m => m.cost),
                           backgroundColor: colors[0], borderColor: colors[0] });
        }
        chart("kpi-monthly-chart", "line", d.monthly.map(m => m.month), monthly,
            { scales: { y: axis("USD") } });

        const body = byId("kpi-channel-table");
        body.replaceChildren(...d.by_channel.map(x => {
            const tr = document.createElement("tr");
            const balance = x.cost === null ? null : x.revenue - x.cost;
            [x.channel, count(x.journeys), count(x.purchases), pct(x.conversion), money(x.revenue),
             x.cost === null ? "—" : money(x.cost),
             balance === null ? "—" : money(balance)
            ].forEach(value => {
                const td = document.createElement("td");
                td.textContent = value;
                tr.appendChild(td);
            });
            if (balance !== null) tr.lastChild.className = balance < 0 ? "loss" : "gain";
            return tr;
        }));
    }

    async function load() {
        const request = ++latestRequest;
        const error = byId("kpi-error");
        try {
            const query = new URLSearchParams(new FormData(form));
            const response = await fetch(`/api/kpis?${query}`, { cache: "no-store" });
            if (!response.ok) throw new Error("Could not load KPI data.");
            const data = await response.json();
            if (request !== latestRequest) return;
            error.textContent = "";
            render(data);
        } catch (problem) {
            error.textContent = problem.message;
            console.error(problem);
        }
    }

    form.addEventListener("change", load);
    form.addEventListener("submit", event => event.preventDefault());
    form.addEventListener("reset", () => setTimeout(load));
    load();
});
