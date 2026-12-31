"use strict";
const $ = (id) => document.getElementById(id);
const data = JSON.parse($("payload").textContent);
const { days, machines, services } = data;
const colors = [
  "#54e3bb",
  "#83a9ff",
  "#c19bff",
  "#ffb268",
  "#6bd7ef",
  "#f19cac",
  "#bfda6e",
];
const esc = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const money = (n) =>
  n.toLocaleString("en-US", { style: "currency", currency: "USD" });
const signed = (n) => (n > 0 ? "+" : "") + money(n);
const date = (d) =>
  new Date(d + "T00:00:00Z").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
const pct = (x) => (x === null ? "—" : x.toFixed(1) + "%");
const sum = (a) => a.reduce((x, y) => x + y, 0);
const view = () =>
  ["instances", "alerts"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "overview";
let budget = data.budget,
  range = 30,
  selected = 0,
  activeMachine = 0;
const watch = machines.filter((m) => m.status !== "Normal");
const hints = {
  "High CPU":
    "Inspect request volume, latency and queued work over the last three hours. Check deployment changes before scaling.",
  "Low CPU":
    "Check memory use, network traffic, scheduled work and owner requirements before considering a smaller instance.",
  Normal:
    "No configured CPU rule fired. Check memory, disk and response time separately.",
  "Data gap":
    "Verify the region, instance ID and running hours. Missing samples are excluded from the mean.",
};
const icons = [
  "M12 2v20M17 6H9a3 3 0 0 0 0 6h6a3 3 0 0 1 0 6H6",
  "M3 18l7-8 4 4 7-9m-7 0h7v7",
  "M3 17l5-6 4 3 5-10 4 13M3 21h18",
  "M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
];
function card(i, title, value, caption) {
  return (
    '<article class="panel card"><div class="cardtop">' +
    title +
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    icons[i] +
    '"/></svg></div><div class="value">' +
    value +
    '</div><div class="caption">' +
    caption +
    "</div></article>"
  );
}
function show(title, html) {
  $("dialogTitle").textContent = title;
  $("dialogBody").innerHTML = html;
  if (!$("dialog").open) $("dialog").showModal();
}
function setBudget() {
  show(
    "Set a 30-day budget",
    '<p>Compare your spending pace with a USD target. This change lasts until you reload the page. It has no effect on AWS.</p><form id="budgetForm"><label>Target in USD<input id="amount" type="number" min="0.01" max="1000000000000" step="0.01" required value="' +
      budget +
      '"></label><button class="primary">Apply budget</button></form>',
  );
  $("budgetForm").onsubmit = (e) => {
    e.preventDefault();
    budget = $("amount").valueAsNumber;
    $("dialog").close();
    render();
  };
}
function methods() {
  show(
    "Data & methods",
    "<p>" +
      esc(data.source) +
      " · Captured " +
      esc(data.captured) +
      "</p><h3>Cost history</h3><p>Daily unblended USD across the billing scope. Selecting a range changes the chart, spend total, service mix, cost alerts and cost export. Recent AWS figures may be estimates.</p><h3>Forecast & budget</h3><p>The mean of the latest seven days × 30 gives the next 30-day projection. Short-lived spikes can inflate it. The local budget only changes the warning.</p><h3>Spending spikes</h3><p>Positive daily spend must reach both 1.5 × the previous seven-day median and at least $5 above that median. The first seven days have no baseline. Compare service changes against their own previous seven-day means.</p><h3>EC2 monitoring</h3><p>Seven days ending at " +
      esc(data.cpu_end) +
      " (exclusive) in " +
      esc(data.region) +
      ". Fewer than 152 of 168 hourly averages means a data gap. Otherwise, three latest hours ≥ 80% take priority over a weekly mean below 10%. No automatic infrastructure changes.</p>",
  );
}
function inspect(index) {
  let d = days[index],
    rows = Object.keys(d.baseline === null ? d.costs : d.changes).map((s) => [
      s,
      d.costs[s] || 0,
      d.changes[s],
    ]);
  rows.sort((a, b) => (d.baseline === null ? b[1] - a[1] : b[2] - a[2]));
  show(
    date(d.day) + " · " + money(d.total),
    "<p>" +
      (d.estimated ? "Estimated cost. " : "") +
      (d.baseline === null
        ? "The first week builds the baseline."
        : (d.spike ? "Spike detected. " : "") +
          "Previous 7-day median " +
          money(d.baseline) +
          ". Difference " +
          signed(d.total - d.baseline) +
          ".") +
      "</p><table><thead><tr><th>Service</th><th>Spend</th><th>vs. 7-day mean</th></tr></thead><tbody>" +
      rows
        .map(
          ([s, c, v]) =>
            "<tr><td>" +
            esc(s) +
            "</td><td>" +
            money(c) +
            '</td><td class="' +
            (v > 0 ? "orange" : "") +
            '">' +
            (v === undefined ? "—" : signed(v)) +
            "</td></tr>",
        )
        .join("") +
      "</tbody></table><p>Check the leading service in Cost Explorer by usage type and region. Check usage records to confirm the cause.</p>",
  );
}
function selectDay(i) {
  selected = i;
  let d = days[i];
  $("dayinfo").innerHTML =
    "<span><b>" +
    date(d.day) +
    "</b> &nbsp; " +
    money(d.total) +
    ' &nbsp; <span class="' +
    (d.spike ? "orange" : "muted") +
    '">' +
    (d.spike ? "Spike · " : "") +
    (d.baseline === null
      ? "Building baseline"
      : signed(d.total - d.baseline) + " vs median") +
    '</span></span><button class="link" id="inspect">Inspect day →</button>';
  $("inspect").onclick = () => inspect(i);
  let point = $("p" + i);
  if (point) {
    let cx = point.getAttribute("cx");
    $("marker").setAttribute("cx", cx);
    $("marker").setAttribute("cy", point.getAttribute("cy"));
    $("marker").setAttribute("stroke", d.spike ? colors[3] : colors[0]);
    $("guide").setAttribute("x1", cx);
    $("guide").setAttribute("x2", cx);
  }
}
function drawChart() {
  if (view() !== "overview" || $("chart").clientWidth < 100) return;
  const el = $("chart"),
    w = el.clientWidth,
    h = el.clientHeight,
    items = days.slice(-range);
  let values = items.flatMap((d) => [d.total, d.baseline || 0]),
    hi = Math.max(...values, 1),
    lo = Math.min(...values, 0);
  let step = Math.pow(10, Math.floor(Math.log10((hi - lo) / 4)));
  step *= [1, 2, 2.5, 5, 10].find((k) => k * step >= (hi - lo) / 4);
  hi = Math.ceil(hi / step) * step;
  lo = Math.floor(lo / step) * step;
  const left = 52,
    right = w - 23,
    bottom = h - 29,
    dx = (right - left) / (range - 1);
  const x = (i) => left + i * dx,
    y = (v) => bottom - ((v - lo) / (hi - lo)) * (bottom - 14);
  let html =
    '<svg role="group" aria-label="Daily cost and prior median" viewBox="0 0 ' +
    w +
    " " +
    h +
    '"><defs><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#54e3bb" stop-opacity=".25"/><stop offset="100%" stop-color="#54e3bb" stop-opacity=".005"/></linearGradient></defs>';
  const tick = new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    notation: "compact",
    maximumFractionDigits: 2,
    minimumFractionDigits: 0,
  });
  for (let a = 0; a <= Math.round((hi - lo) / step); a++) {
    const t = lo + a * step;
    html +=
      '<path stroke="#29394e" d="M' +
      left +
      " " +
      y(t) +
      "H" +
      right +
      '"/><text x="' +
      (left - 9) +
      '" y="' +
      (y(t) + 4) +
      '" text-anchor="end">' +
      tick.format(t) +
      "</text>";
  }
  const ticks = w < 440 ? 3 : w < 590 ? 4 : 6;
  for (let a = 0; a <= ticks; a++) {
    let i = Math.round((a * (range - 1)) / ticks);
    html +=
      '<text text-anchor="middle" x="' +
      x(i) +
      '" y="' +
      (h - 5) +
      '">' +
      date(items[i].day) +
      "</text>";
  }
  let line = items.map((d, i) => x(i) + "," + y(d.total)).join(" ");
  let base = items
    .map((d, i) => (d.baseline === null ? "" : x(i) + "," + y(d.baseline)))
    .join(" ");
  html +=
    '<polygon fill="url(#wash)" points="' +
    left +
    "," +
    y(0) +
    " " +
    line +
    " " +
    right +
    "," +
    y(0) +
    '"/><polyline points="' +
    base +
    '" fill="none" stroke="#849abe" stroke-width="1.6" stroke-dasharray="5 5"/><polyline points="' +
    line +
    '" fill="none" stroke="' +
    colors[0] +
    '" stroke-width="2.5" stroke-linejoin="round"/><line id="guide" y1="10" y2="' +
    bottom +
    '" stroke="#99b4cb" stroke-dasharray="3 5"/>';
  let hits = "";
  items.forEach((d, i) => {
    let idx = days.length - range + i;
    html +=
      '<circle id="p' +
      idx +
      '" cx="' +
      x(i) +
      '" cy="' +
      y(d.total) +
      '" r="' +
      (d.spike ? 5 : 0) +
      '" fill="' +
      colors[3] +
      '" stroke="#121e2e" stroke-width="1.5"/>';
    hits +=
      '<rect class="hit" data-i="' +
      idx +
      '" role="button" tabindex="0" aria-label="' +
      date(d.day) +
      " " +
      money(d.total) +
      (d.spike ? " spike" : "") +
      '" x="' +
      (x(i) - Math.min(dx / 2, i === 0 ? 12 : dx / 2)) +
      '" y="0" width="' +
      (dx - (i === 0 || i === range - 1 ? Math.max(0, dx / 2 - 12) : 0)) +
      '" height="' +
      bottom +
      '" fill="transparent"/>';
  });
  el.innerHTML =
    html +
    '<circle id="marker" r="6" stroke-width="3" fill="#121e2e"/>' +
    hits +
    "</svg>";
  for (let rect of el.querySelectorAll(".hit")) {
    let i = +rect.dataset.i;
    rect.onmouseenter = rect.onfocus = () => selectDay(i);
    rect.onclick = () => {
      selectDay(i);
      inspect(i);
    };
    rect.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        inspect(i);
      }
    };
  }
  selectDay(selected);
}
function mix(items, total) {
  let sorted = services
    .map((s) => [s, sum(items.map((d) => d.costs[s] || 0))])
    .sort((a, b) => b[1] - a[1]);
  let gross = sum(sorted.map((v) => Math.max(v[1], 0))),
    offset = 0,
    arcs = "",
    rows = "";
  sorted.forEach(([s, v], i) => {
    let share = gross ? (100 * Math.max(0, v)) / gross : 0,
      c = colors[i % colors.length];
    if (share)
      arcs +=
        '<circle cx="60" cy="60" r="52" pathLength="100" fill="none" stroke="' +
        c +
        '" stroke-width="13" stroke-dasharray="' +
        Math.max(0.01, share - 0.6) +
        ' 100" stroke-dashoffset="-' +
        offset +
        '"/>';
    offset += share;
    rows +=
      '<div class="service"><span class="swatch" style="background:' +
      c +
      '"></span><span title="' +
      esc(s) +
      '" class="name">' +
      esc(s) +
      '</span><b class="push">' +
      money(v) +
      '</b><span class="muted share">' +
      (v < 0 ? "credit" : pct(share)) +
      "</span></div>";
  });
  $("services").innerHTML =
    '<div class="donut"><svg viewBox="0 0 120 120" aria-label="Share of positive service totals">' +
    arcs +
    "</svg><div><b>" +
    sorted.length +
    '</b><span class="muted small">Services</span></div></div><div class="serviceList">' +
    (rows || "No charges recorded.") +
    (gross > total + 0.005
      ? '<p class="small muted">Shares exclude credits.</p>'
      : "") +
    "</div>";
}
function cpuGraph(m, large = false) {
  let width = large
      ? Math.max(250, Math.min(window.innerWidth * 0.87 - 40, 1100))
      : 160,
    height = large ? 180 : 34,
    lines = "",
    path = "",
    pen = false;
  for (let pct of [0, 25, 50, 75, 100])
    if (large) {
      let y = height - ((height - 10) * pct) / 100;
      lines +=
        '<path d="M35 ' +
        y +
        " H" +
        width +
        '" stroke="#304259"/><text x="0" y="' +
        (y + 3) +
        '">' +
        pct +
        "%</text>";
    }
  m.values.forEach((v, i) => {
    if (v === null) {
      pen = false;
      return;
    }
    path +=
      (pen ? "L" : "M") +
      ((large ? 35 : 0) + ((width - (large ? 35 : 0)) * i) / 167) +
      " " +
      (height - ((height - (large ? 10 : 3)) * v) / 100).toFixed(2);
    pen = true;
  });
  return (
    '<svg aria-label="Seven days of hourly CPU" class="' +
    (large ? "largecpu" : "spark") +
    '" viewBox="0 0 ' +
    width +
    " " +
    (height + 5) +
    '" preserveAspectRatio="none">' +
    lines +
    '<path d="' +
    path +
    '" fill="none" stroke="' +
    colors[["Normal", "Data gap", "Low CPU", "High CPU"].indexOf(m.status)] +
    '" stroke-width="1.7" vector-effect="non-scaling-stroke"/></svg>'
  );
}
const tag = (s) =>
  '<span class="tag ' + s.split(" ")[0].toLowerCase() + '">' + s + "</span>";
function instanceTable() {
  if (!machines.length)
    return '<p class="muted">No instances selected. Supply EC2 IDs during the optional AWS import to see CPU data.</p>';
  return (
    '<div class="scroll"><table><thead><tr><th>Instance</th><th>Region</th><th>CPU · 7 days</th><th>Mean CPU</th><th>Hours observed</th><th>Status</th></tr></thead><tbody>' +
    machines
      .map(
        (m, i) =>
          '<tr><td><button class="link" data-machine="' +
          i +
          '">' +
          esc(m.name) +
          "</button></td><td>" +
          esc(data.region) +
          "</td><td>" +
          cpuGraph(m) +
          "</td><td>" +
          pct(m.average) +
          "</td><td>" +
          m.observed +
          " / 168</td><td>" +
          tag(m.status) +
          "</td></tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function detail() {
  let m = machines[activeMachine];
  if (!m) return;
  $("detail").innerHTML =
    '<div class="panel"><div class="between"><h2>' +
    esc(m.name) +
    "</h2>" +
    tag(m.status) +
    "</div><p>" +
    hints[m.status] +
    "</p>" +
    cpuGraph(m, true) +
    '<div class="between small muted"><span>7 days earlier</span><span>End · ' +
    esc(data.cpu_end) +
    "</span></div><p>Latest three hourly means &nbsp; " +
    m.values.slice(-3).map(pct).join(" &nbsp; / &nbsp; ") +
    "</p></div>";
}
function alerts(spikes) {
  const issue = (type, title, text, control) =>
    '<div class="issue">' +
    tag(type) +
    "<div><h3>" +
    title +
    "</h3><p>" +
    text +
    "</p></div>" +
    control +
    "</div>";
  let rows =
    budget < data.forecast
      ? issue(
          "Budget",
          money(data.forecast - budget) + " above target",
          "Next 30 days at the current pace. Target " + money(budget) + ".",
          '<button class="push" data-budget>Edit budget</button>',
        )
      : "";
  for (let d of spikes.slice().reverse()) {
    let best = Object.entries(d.changes).sort((a, b) => b[1] - a[1])[0];
    rows += issue(
      "Spike",
      date(d.day) + " · " + money(d.total),
      best && best[1] > 0
        ? esc(best[0]) +
            " rose " +
            money(best[1]) +
            " above its previous 7-day mean."
        : "Review the service breakdown.",
      '<button class="push" data-day="' +
        days.indexOf(d) +
        '">Investigate</button>',
    );
  }
  for (let m of watch)
    rows += issue(
      m.status,
      esc(m.name),
      hints[m.status],
      '<button class="push" data-machine="' +
        machines.indexOf(m) +
        '">View CPU</button>',
    );
  $("queue").innerHTML = rows || "<p>No rules triggered.</p>";
}
function render() {
  let mode = view(),
    items = days.slice(-range),
    spikes = items.filter((d) => d.spike);
  let total = sum(items.map((d) => d.total)),
    delta = data.forecast - budget;
  $("source").textContent = data.source;
  $("title").textContent = {
    overview: "Cloud overview",
    instances: "EC2 instances",
    alerts: "Alerts",
  }[mode];
  $("count").textContent = watch.length + spikes.length + (delta > 0 ? 1 : 0);
  $("subtitle").textContent =
    mode === "instances"
      ? data.region + " · 7 days ending " + data.cpu_end + " (exclusive)"
      : date(items[0].day) +
        " – " +
        date(items.at(-1).day) +
        " " +
        items.at(-1).day.slice(0, 4) +
        "  ·  UTC  /  USD  ·  All services";
  $("foot").textContent = "Snapshot · " + data.captured + "   /   CloudGauge";
  $("rangeLabel").hidden = mode === "instances";
  $("export").lastChild.textContent =
    mode === "instances" ? "Export CPU" : "Export CSV";
  $("estimate").hidden = !days.some((d) => d.estimated) || mode === "instances";
  $("estimate").textContent =
    "Some AWS daily costs are estimates and can change, including the forecast and alerts.";
  for (let name of ["overview", "instances", "alerts"])
    $(name).hidden = mode !== name;
  document
    .querySelectorAll("nav a")
    .forEach((a) => a.classList.toggle("active", a.hash === "#" + mode));
  if (mode === "overview") {
    let diff =
      delta > 0
        ? '<span class="orange">' + money(delta) + " over</span>"
        : '<span class="mint">' + money(-delta) + " left</span>";
    $("cards").innerHTML =
      card(
        0,
        "Total spend",
        money(total),
        "Across " + range + " days · " + services.length + " services",
      ) +
      card(
        1,
        "Next 30 days",
        money(data.forecast),
        diff + '<button data-budget class="link">Edit budget</button>',
      ) +
      card(
        2,
        "Cost spikes",
        spikes.length,
        '<a href="#alerts">Review alerts →</a>',
      ) +
      card(
        3,
        "EC2 instances",
        machines.length,
        watch.length + " to review · Last 7 days",
      );
    selected = days.indexOf(spikes.at(-1) || items.at(-1));
    drawChart();
    mix(items, total);
    $("table").innerHTML = instanceTable();
  } else if (mode === "instances") {
    $("all").innerHTML = instanceTable();
    detail();
  } else alerts(spikes);
}
function download() {
  let cpu = view() === "instances";
  let rows = cpu
    ? [["machine", "hour_start_utc", "cpu_percent"]]
    : [["date_utc", "service", "unblended_usd", "day_estimated", "day_spike"]];
  if (cpu)
    for (let m of machines)
      m.values.forEach((v, i) =>
        rows.push([
          m.name,
          new Date(
            Date.parse(data.cpu_end) - (168 - i) * 3600000,
          ).toISOString(),
          v ?? "",
        ]),
      );
  else
    for (let d of days.slice(-range))
      for (let [s, v] of Object.entries(d.costs))
        rows.push([d.day, s, v, +d.estimated, +d.spike]);
  const cell = (v) =>
    '"' +
    (typeof v === "string" && /^\s*[=+@-]/.test(v) ? "'" : "") +
    String(v).replaceAll('"', '""') +
    '"';
  const url = URL.createObjectURL(
    new Blob([rows.map((r) => r.map(cell).join(",")).join("\r\n")], {
      type: "text/csv;charset=utf-8",
    }),
  );
  let a = document.createElement("a");
  a.href = url;
  a.download = cpu ? "cpu.csv" : "costs-" + range + "d.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if ("budget" in b.dataset) setBudget();
  if ("machine" in b.dataset) {
    activeMachine = +b.dataset.machine;
    if (view() !== "instances") location.hash = "instances";
    else {
      detail();
      $("detail").scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }
  if ("day" in b.dataset) inspect(+b.dataset.day);
});
$("close").onclick = () => $("dialog").close();
$("help").onclick = $("methods").onclick = methods;
$("range").onchange = (e) => {
  range = +e.target.value;
  render();
};
$("export").onclick = download;
window.addEventListener("resize", () => {
  if (view() === "instances") detail();
  else drawChart();
});
window.addEventListener("hashchange", () => {
  render();
  window.scrollTo(0, 0);
});
render();
