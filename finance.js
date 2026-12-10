"use strict";

// 주가·재무 페이지. 데이터: data/market.json(주가), data/financials.json(재무, 없으면 "준비 중")
const PERIODS = [["1M", 31], ["3M", 92], ["6M", 183], ["1Y", 366], ["3Y", 1097], ["5Y", 1828]];
const COLORS = ["#0d5c6b", "#c2410c", "#2f5d9e", "#7a5a12", "#8a2f55", "#5b4bb0"];
const SVGNS = "http://www.w3.org/2000/svg";

const state = { market: null, fin: null, group: "전체", selected: null, detailPeriod: "1Y", finMode: "분기", comparePeriod: "3M", off: new Set() };

function el(tag, props = {}, children = []) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "text") n.textContent = v;
    else if (k === "class") n.className = v;
    else n.setAttribute(k, v);
  }
  for (const c of children) if (c) n.appendChild(c);
  return n;
}
function svg(tag, attrs = {}) {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
}
function isWebUrl(u) { return typeof u === "string" && /^https?:\/\//i.test(u); }
function link(url, text) {
  return isWebUrl(url) ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer", text }) : el("span", { text });
}

function fmtPrice(v, cur) {
  if (typeof v !== "number") return "—";
  const digits = cur === "KRW" ? 0 : 2;
  return v.toLocaleString("ko-KR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
function fmtPct(v) {
  if (typeof v !== "number") return "—";
  return (v > 0 ? "+" : "") + v.toFixed(2) + "%";
}
function sinceDays(history, days) {
  if (!history || !history.length) return [];
  const last = new Date(history[history.length - 1][0]);
  const from = new Date(last.getTime() - days * 86400000).toISOString().slice(0, 10);
  return history.filter(([d]) => d >= from);
}
function visibleCompanies() {
  const all = (state.market && state.market.companies) || [];
  return state.group === "전체" ? all : all.filter((c) => c.group === state.group);
}

// 선 그래프 (series: [{name, color, points:[[date, value]]}])
function lineChart(series, { width = 720, height = 220, baseline = null, fmt = (v) => v.toFixed(0) } = {}) {
  const pad = { l: 52, r: 12, t: 10, b: 24 };
  const pts = series.flatMap((s) => s.points);
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart-svg", role: "img" });
  if (!pts.length) return root;
  const dates = [...new Set(pts.map((p) => p[0]))].sort();
  const vals = pts.map((p) => p[1]).concat(baseline != null ? [baseline] : []);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (lo === hi) { lo -= 1; hi += 1; }
  const span = hi - lo; lo -= span * 0.05; hi += span * 0.05;
  // 가로축은 실제 날짜 간격 (1년보다 오래된 구간은 주 단위 데이터라 순번으로 놓으면 기간이 찌그러진다)
  const t0 = Date.parse(dates[0]), t1 = Math.max(Date.parse(dates[dates.length - 1]), t0 + 1);
  const x = (d) => pad.l + ((Date.parse(d) - t0) / (t1 - t0)) * (width - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - lo) / (hi - lo)) * (height - pad.t - pad.b);
  for (let i = 0; i <= 3; i++) {
    const v = lo + ((hi - lo) * i) / 3;
    root.appendChild(svg("line", { x1: pad.l, x2: width - pad.r, y1: y(v), y2: y(v), class: "grid" }));
    const t = svg("text", { x: pad.l - 6, y: y(v) + 4, "text-anchor": "end", class: "axis" });
    t.textContent = fmt(v); root.appendChild(t);
  }
  if (baseline != null) root.appendChild(svg("line", { x1: pad.l, x2: width - pad.r, y1: y(baseline), y2: y(baseline), class: "base" }));
  [dates[0], dates[dates.length - 1]].forEach((d, i) => {
    const t = svg("text", { x: i ? width - pad.r : pad.l, y: height - 6, "text-anchor": i ? "end" : "start", class: "axis" });
    t.textContent = d; root.appendChild(t);
  });
  for (const s of series) {
    if (s.points.length < 2) continue;
    root.appendChild(svg("polyline", {
      points: s.points.map(([d, v]) => `${x(d).toFixed(1)},${y(v).toFixed(1)}`).join(" "),
      fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "data-code": s.code || "",
      ...(s.dash ? { "stroke-dasharray": "6 3" } : {}),
    }));
  }
  root._scale = { x, y, dates, pad, width, height, t0, t1 };
  return root;
}

// 비교 그래프: 마우스(손가락)를 올리면 가장 가까운 선을 강조하고 회사명·날짜·등락률을 보여준다
function attachHover(box, chart, series) {
  const sc = chart._scale;
  if (!sc) return;
  const tip = el("div", { class: "chart-tip", hidden: "" });
  const guide = svg("line", { class: "hover-line", y1: sc.pad.t, y2: sc.height - sc.pad.b, visibility: "hidden" });
  const dot = svg("circle", { r: 4, class: "hover-dot", visibility: "hidden" });
  chart.append(guide, dot);
  box.appendChild(tip);
  const times = series.map((s) => ({ s, ts: s.points.map(([d]) => Date.parse(d)) }));
  const clear = () => {
    tip.hidden = true; guide.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden");
    chart.querySelectorAll("polyline").forEach((l) => l.classList.remove("dim", "hot"));
  };
  chart.addEventListener("pointerleave", clear);
  chart.addEventListener("pointermove", (e) => {
    const r = chart.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * sc.width, py = ((e.clientY - r.top) / r.height) * sc.height;
    const frac = (px - sc.pad.l) / (sc.width - sc.pad.l - sc.pad.r);
    if (frac < 0 || frac > 1) { clear(); return; }
    const tm = sc.t0 + frac * (sc.t1 - sc.t0);
    let best = null;
    for (const { s, ts } of times) {
      let j = -1, gap = Infinity;  // 이 회사에서 마우스 위치와 날짜가 가장 가까운 점 (8일 안쪽만)
      ts.forEach((t, k) => { const g = Math.abs(t - tm); if (g < gap) { gap = g; j = k; } });
      if (j < 0 || gap > 8 * 86400000) continue;
      const [pd, pv] = s.points[j];
      const dist = Math.abs(sc.y(pv) - py);
      if (!best || dist < best.dist) best = { s, d: pd, v: pv, dist };
    }
    if (!best) { clear(); return; }
    const d = best.d;
    const gx = sc.x(d), gy = sc.y(best.v);
    guide.setAttribute("x1", gx); guide.setAttribute("x2", gx); guide.setAttribute("visibility", "visible");
    dot.setAttribute("cx", gx); dot.setAttribute("cy", gy); dot.setAttribute("fill", best.s.color); dot.setAttribute("visibility", "visible");
    chart.querySelectorAll("polyline").forEach((l) => {
      const hot = l.dataset.code === best.s.code;
      l.classList.toggle("hot", hot); l.classList.toggle("dim", !hot);
    });
    const ch = best.v - 100;
    tip.replaceChildren(
      el("strong", { text: best.s.name }),
      el("span", { text: ` ${d} · ${ch > 0 ? "+" : ""}${ch.toFixed(1)}%` }));
    tip.hidden = false;
    const left = (gx / sc.width) * r.width, top = (gy / sc.height) * r.height;
    tip.style.left = Math.min(Math.max(left, 70), r.width - 70) + "px";
    tip.style.top = Math.max(top - 40, 0) + "px";
  });
}

function sparkline(history) {
  const pts = sinceDays(history, 92).map((p) => p[1]);
  const w = 120, h = 28, root = svg("svg", { viewBox: `0 0 ${w} ${h}`, class: "spark", "aria-hidden": "true" });
  if (pts.length < 2) return root;
  const lo = Math.min(...pts), hi = Math.max(...pts), r = hi - lo || 1;
  const up = pts[pts.length - 1] >= pts[0];
  root.appendChild(svg("polyline", {
    points: pts.map((v, i) => `${((i / (pts.length - 1)) * w).toFixed(1)},${(h - 2 - ((v - lo) / r) * (h - 4)).toFixed(1)}`).join(" "),
    fill: "none", "stroke-width": 1.5, class: up ? "up" : "down",
  }));
  return root;
}

function periodButtons(node, current, onPick) {
  node.replaceChildren(...PERIODS.map(([label]) => {
    const b = el("button", { type: "button", class: "chip", "aria-pressed": String(label === current), text: label });
    b.addEventListener("click", () => onPick(label));
    return b;
  }));
}

function renderFilter() {
  const node = document.getElementById("group-filter");
  node.replaceChildren(...["전체", "국내", "해외"].map((g) => {
    const b = el("button", { type: "button", class: "tab", "aria-pressed": String(state.group === g), text: g });
    b.addEventListener("click", () => { state.group = g; state.off.clear(); render(); });
    return b;
  }));
}

function renderRows() {
  const rows = visibleCompanies().map((c) => {
    const ch = c.change_pct;
    const tr = el("tr", { class: "row" + (state.selected === c.code ? " is-selected" : ""), tabindex: "0" }, [
      el("td", {}, [el("span", { class: "co", text: c.name }), el("span", { class: "muted", text: ` ${c.exchange} ${c.code}` })]),
      el("td", { class: "num" }, [el("span", { text: fmtPrice(c.close, c.currency) }), el("span", { class: "cur", text: ` ${c.currency}` })]),
      el("td", { class: "num " + (ch > 0 ? "up" : ch < 0 ? "down" : ""), text: fmtPct(ch) }),
      el("td", {}, [sparkline(c.history)]),
    ]);
    const pick = () => { state.selected = c.code; render(); document.getElementById("detail").scrollIntoView({ behavior: "smooth", block: "start" }); };
    tr.addEventListener("click", pick);
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
    return tr;
  });
  document.getElementById("price-rows").replaceChildren(...rows);
}

function finTable(c) {
  const entry = ((state.fin && state.fin.companies) || []).find((f) => f.code === c.code);
  const modeList = ["분기", ...(entry && entry.halves ? ["반기"] : []), "연간"];
  const mode = modeList.includes(state.finMode) ? state.finMode : "분기";
  const key = { "분기": "quarters", "반기": "halves", "연간": "annual" }[mode];
  const list = entry ? entry[key] || [] : [];
  const modes = el("div", { class: "fin-periods" }, modeList.map((m) => {
    const b = el("button", { type: "button", class: "chip", "aria-pressed": String(mode === m), text: m });
    b.addEventListener("click", () => { state.finMode = m; renderDetail(); });
    return b;
  }));
  if (!list.length) {
    const msg = mode === "분기" && entry && entry.quarter_note ? entry.quarter_note : "재무 데이터 준비 중입니다.";
    return el("div", {}, [modes, el("p", { class: "muted", text: msg })]);
  }
  const periods = list.slice(mode === "분기" ? -6 : -3);
  const ratio = (a, b) => (typeof a === "number" && typeof b === "number" && b) ? (a / b * 100).toFixed(1) + "%" : "—";
  const amount = (v) => typeof v === "number" ? v.toLocaleString("ko-KR", { maximumFractionDigits: 1 }) : "—";
  const label = (p) => p.period + (p.computed ? "*" : "");
  const head = el("tr", {}, [el("th", { text: entry.unit || "" }), ...periods.map((p) => el("th", { class: "num" }, [link(p.source_url, label(p))]))]);
  const row = (name, f) => el("tr", {}, [el("th", { text: name }), ...periods.map((p) => el("td", { class: "num", text: f(p) }))]);
  const notes = [`${entry.source_name || ""} ${entry.basis || ""} 기준. 기간을 누르면 원문 공시로 이동합니다.`];
  if (mode === "분기" && entry.quarter_note) notes.push(entry.quarter_note);
  if (periods.some((p) => p.computed)) notes.push("* 4분기는 연간 값에서 1~3분기 누적을 뺀 계산값입니다.");
  return el("div", {}, [
    modes,
    el("div", { class: "fin-table-wrap" }, [el("table", { class: "fin-table fin-num" }, [
      el("thead", {}, [head]),
      el("tbody", {}, [
        row("매출", (p) => amount(p.revenue)),
        row("매출원가율", (p) => ratio(p.cost_of_revenue, p.revenue)),
        row("영업이익", (p) => amount(p.operating_income)),
        row("영업이익률", (p) => ratio(p.operating_income, p.revenue)),
      ]),
    ])]),
    ...notes.map((t) => el("p", { class: "muted", text: t })),
  ]);
}

// 지역별·사업부별 매출 (data/segments.json — 분기마다 클라우드 작업이 회사 보고서에서 옮겨 적음)
function segTable(c) {
  const entry = ((state.seg && state.seg.companies) || []).find((f) => f.code === c.code);
  const kinds = [["region", "지역별"], ["business", "사업부별"]];
  const kind = kinds.some(([k]) => k === state.segKind) ? state.segKind : "region";
  const chips = el("div", { class: "fin-periods" }, kinds.map(([k, l]) => {
    const b = el("button", { type: "button", class: "chip", "aria-pressed": String(kind === k), text: l });
    b.addEventListener("click", () => { state.segKind = k; renderDetail(); });
    return b;
  }));
  // 저장 순서와 상관없이 시간순(연도 → Q1 < Q2 < H1 < Q3 < 1~3Q < Q4 < H2 < 연간)
  const ORDER = { Q1: 1, Q2: 2, H1: 2.5, Q3: 3, "1~2Q": 2.6, "1~3Q": 3.5, "1~4Q": 4.5, Q4: 4, H2: 4.6 };
  const key = (p) => { const [y, sub] = p.period.split(" "); return Number(y) * 10 + (sub ? ORDER[sub] || 0 : 5); };
  const all = (entry ? entry[kind] || [] : []).slice().sort((a, b) => key(a) - key(b));
  // 연간 보기: 연도·누적(1~3Q) / 분기 보기: 단일 분기(없으면 반기)
  const isQ = (p) => / Q[1-4]$/.test(p.period), isH = (p) => / H[12]$/.test(p.period);
  const qList = all.some(isQ) ? all.filter(isQ) : all.filter(isH);
  const views = [["연간", all.filter((p) => !isQ(p) && !isH(p))], [all.some(isQ) ? "분기" : "반기", qList]];
  const view = views.find(([l, ps]) => l === state.segView && ps.length) || views.find(([, ps]) => ps.length) || views[0];
  const viewChips = el("div", { class: "fin-periods" }, views.filter(([, ps]) => ps.length).map(([l]) => {
    const b = el("button", { type: "button", class: "chip", "aria-pressed": String(view[0] === l), text: l });
    b.addEventListener("click", () => { state.segView = l; renderDetail(); });
    return b;
  }));
  const list = view[1];
  if (!list.length) {
    const note = entry && entry.notes ? entry.notes[kind] : null;
    const msg = entry ? (note || "공개 자료 없음") : "자료 준비 중입니다(분기마다 회사 보고서에서 갱신).";
    return el("div", {}, [chips, el("p", { class: "muted", text: msg })]);
  }
  const periods = list.slice(view[0] === "연간" ? -4 : -8);
  const names = [];
  [...periods].reverse().forEach((p) => p.items.forEach((it) => { if (!names.includes(it.name)) names.push(it.name); }));
  const total = (p) => p.items.reduce((a, it) => a + it.revenue, 0);
  const amount = (v) => v.toLocaleString("ko-KR", { maximumFractionDigits: 1 });
  const cell = (p, name) => {
    const it = p.items.find((x) => x.name === name);
    if (!it) return "—";
    const t = total(p);
    return amount(it.revenue) + (t > 0 && it.revenue >= 0 ? ` (${(it.revenue / t * 100).toFixed(1)}%)` : "");
  };
  const head = el("tr", {}, [el("th", { text: entry.unit || "" }), ...periods.map((p) => el("th", { class: "num" }, [link(p.source_url, p.period + (p.computed ? "*" : ""))]))]);
  const rows = names.map((n) => el("tr", {}, [el("th", { text: n }), ...periods.map((p) => el("td", { class: "num", text: cell(p, n) }))]));
  rows.push(el("tr", { class: "seg-total" }, [el("th", { text: "합계" }), ...periods.map((p) => el("td", { class: "num", text: amount(total(p)) }))]));
  const notes = ["회사 보고서의 구분 그대로 옮겨 적은 값. 비중은 합계 대비. 기간을 누르면 원문 보고서로 이동합니다. 1~3Q는 누적."];
  if (periods.some((p) => p.computed)) notes.push("* 보고서의 누적 값끼리 뺀 계산값입니다(예: 4분기 = 연간 - 1~3분기 누적).");
  if (entry.notes && entry.notes[kind]) notes.push(entry.notes[kind]);
  return el("div", {}, [
    chips, viewChips,
    el("div", { class: "fin-table-wrap" }, [el("table", { class: "fin-table fin-num" }, [el("thead", {}, [head]), el("tbody", {}, rows)])]),
    ...notes.map((t) => el("p", { class: "muted", text: t })),
  ]);
}

function renderDetail() {
  const node = document.getElementById("detail");
  const c = ((state.market && state.market.companies) || []).find((x) => x.code === state.selected);
  if (!c) { node.replaceChildren(); return; }
  const days = PERIODS.find(([l]) => l === state.detailPeriod)[1];
  const periodsNode = el("div", { class: "fin-periods" });
  periodButtons(periodsNode, state.detailPeriod, (l) => { state.detailPeriod = l; renderDetail(); });
  node.replaceChildren(
    el("div", { class: "fin-detail-head" }, [
      el("h2", { class: "fin-h", text: c.name }),
      el("span", { class: "muted", text: `${c.exchange} ${c.code} · ${c.close_date || ""} 종가 ${fmtPrice(c.close, c.currency)} ${c.currency} · ` }),
      link(c.source_url, `${c.source_name}에서 보기 ↗`),
    ]),
    periodsNode,
    el("div", { class: "fin-chart" }, [lineChart([{ name: c.name, color: COLORS[0], points: sinceDays(c.history, days) }],
      { fmt: (v) => fmtPrice(v, c.currency) })]),
    el("h3", { class: "fin-h3", text: "재무 (매출 · 매출원가율 · 영업이익 · 영업이익률)" }),
    finTable(c),
    el("h3", { class: "fin-h3", text: "지역별 · 사업부별 매출" }),
    segTable(c),
  );
}

function renderCompare() {
  periodButtons(document.getElementById("compare-periods"), state.comparePeriod, (l) => { state.comparePeriod = l; renderCompare(); });
  const days = PERIODS.find(([l]) => l === state.comparePeriod)[1];
  const list = visibleCompanies();
  const series = list.map((c, i) => {
    const pts = sinceDays(c.history, days);
    const base = pts.length ? pts[0][1] : 1;
    // 상장한 지 얼마 안 돼 기간 첫날 데이터가 없는 회사는 범례에 "(시작일부터)"를 붙인다
    const late = pts.length > 0 && Date.parse(pts[0][0]) - (Date.parse(pts[pts.length - 1][0]) - days * 86400000) > 14 * 86400000;
    return { code: c.code, name: c.name, color: COLORS[i % COLORS.length], dash: i >= COLORS.length,
      since: late ? pts[0][0] : null,
      points: pts.map(([d, v]) => [d, (v / base) * 100]) };
  });
  const shown = series.filter((s) => !state.off.has(s.code));
  const chart = lineChart(shown, { baseline: 100, height: 260 });
  const box = document.getElementById("compare-chart");
  box.replaceChildren(chart);
  attachHover(box, chart, shown);
  document.getElementById("compare-legend").replaceChildren(...series.map((s) => {
    const last = s.points.length ? s.points[s.points.length - 1][1] - 100 : null;
    const b = el("button", { type: "button", class: "legend-item", "aria-pressed": String(!state.off.has(s.code)) }, [
      el("span", { class: "swatch" + (s.dash ? " dashed" : ""), style: `--sw:${s.color}` }),
      document.createTextNode(s.name + (s.since ? ` (${s.since}부터)` : "")),
      el("span", { class: "muted", text: " " + fmtPct(last == null ? null : Math.round(last * 100) / 100) }),
    ]);
    b.addEventListener("click", () => { state.off.has(s.code) ? state.off.delete(s.code) : state.off.add(s.code); renderCompare(); });
    const lines = () => document.querySelectorAll("#compare-chart polyline");
    b.addEventListener("mouseenter", () => lines().forEach((l) => { const hot = l.dataset.code === s.code; l.classList.toggle("hot", hot); l.classList.toggle("dim", !hot); }));
    b.addEventListener("mouseleave", () => lines().forEach((l) => l.classList.remove("hot", "dim")));
    return b;
  }));
}

function render() { renderFilter(); renderRows(); renderDetail(); renderCompare(); }

async function init() {
  const bust = `?v=${Date.now()}`;
  try {
    state.market = await fetch("data/market.json" + bust).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
    const t = state.market.updated_at || "";
    document.getElementById("updated").textContent = `주가 갱신 ${t.slice(0, 10)} ${t.slice(11, 16)}`;
  } catch (e) {
    document.getElementById("updated").textContent = "주가 데이터를 불러오지 못했습니다.";
    state.market = { companies: [] };
  }
  try { state.fin = await fetch("data/financials.json" + bust).then((r) => r.ok ? r.json() : null); } catch (e) { state.fin = null; }
  try { state.seg = await fetch("data/segments.json" + bust).then((r) => r.ok ? r.json() : null); } catch (e) { state.seg = null; }
  render();
}
init();
