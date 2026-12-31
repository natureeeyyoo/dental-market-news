"use strict";

// 공시·IR 링크 페이지: 최근 공시 목록 (data/disclosures.json). 처음 확인한 지 3일 안이면 NEW.
const NEW_DAYS = 3;
const st = { items: [], filter: "전체", all: false };

function el(tag, props = {}, children = []) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "text") n.textContent = v; else if (k === "class") n.className = v; else n.setAttribute(k, v);
  }
  for (const c of children) if (c) n.appendChild(c);
  return n;
}
function isNew(i) {
  const t = new Date(i.first_seen.length === 10 ? i.first_seen + "T00:00:00+09:00" : i.first_seen).getTime();
  return Date.now() - t < NEW_DAYS * 86400000;
}
function render() {
  const filters = ["전체", "NEW", "국내경쟁사", "해외경쟁사"];
  document.getElementById("disc-filter").replaceChildren(...filters.map((f) => {
    const n = f === "NEW" ? st.items.filter(isNew).length : null;
    const b = el("button", { type: "button", class: "chip", "aria-pressed": String(st.filter === f),
      text: f === "NEW" ? `NEW ${n}` : f.replace("경쟁사", "") });
    b.addEventListener("click", () => { st.filter = f; render(); });
    return b;
  }));
  let list = st.items.filter((i) => st.filter === "전체" || (st.filter === "NEW" ? isNew(i) : i.group === st.filter));
  const cut = new Date(Date.now() - 30 * 86400000).toISOString().slice(0, 10);
  const hidden = st.all ? 0 : list.filter((i) => i.date < cut).length;
  if (!st.all) list = list.filter((i) => i.date >= cut);
  const rows = list.map((i) => el("li", { class: "disc-item" + (isNew(i) ? " is-new" : "") }, [
    el("span", { class: "disc-date", text: i.date.slice(5).replace("-", ".") }),
    el("span", { class: "disc-co", text: i.company }),
    el("div", { class: "disc-main" }, [
      el("a", { href: /^https?:\/\//.test(i.url) ? i.url : "#", target: "_blank", rel: "noopener noreferrer", text: i.title }),
      i.summary ? el("span", { class: "disc-sum", text: i.summary }) : null,
      i.detail ? el("span", { class: "disc-detail", text: i.detail }) : null,
    ]),
    isNew(i) ? el("span", { class: "is-new", text: "NEW" }) : null,
    el("span", { class: "disc-src", text: i.source }),
  ]));
  const box = document.getElementById("disc-list");
  box.replaceChildren(rows.length ? el("ul", { class: "disc-ul" }, rows)
    : el("p", { class: "muted", text: "해당하는 공시가 없습니다." }));
  if (hidden) {
    const more = el("button", { type: "button", class: "chip", text: `이전 공시 ${hidden}건 더 보기 (최근 90일)` });
    more.addEventListener("click", () => { st.all = true; render(); });
    box.appendChild(more);
  }
}
async function init() {
  try {
    const d = await fetch("data/disclosures.json?v=" + Date.now()).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
    st.items = d.items || [];
    const t = d.updated_at || "";
    document.getElementById("disc-meta").textContent = `확인 ${t.slice(0, 10)} ${t.slice(11, 16)} · 평일 아침 자동 확인`;
    const gaps = (d.not_covered || []).map((g) => `${g.name}(${g.reason})`).join(", ");
    if (gaps) document.getElementById("disc-gaps").textContent = `자동 확인하지 않는 회사: ${gaps}. '링크 정보' 탭의 IR 링크에서 직접 확인하세요.`;
    render();
    const n = st.items.filter(isNew).length;
    if (n) document.getElementById("tab-disc").appendChild(el("span", { class: "count is-new", text: `NEW ${n}` }));
  } catch (e) {
    document.getElementById("disc-list").replaceChildren(el("p", { class: "muted", text: "공시 목록을 불러오지 못했습니다." }));
  }
}
// 실적 발표 일정 (data/earnings.json). 한국시간은 검증 스크립트가 계산값과 맞춰 둔 kst 칸을 그대로 쓴다.
const WEEK = "일월화수목금토";
function day(v) { const d = new Date(v + "T00:00:00Z"); return `${d.getUTCMonth() + 1}/${d.getUTCDate()}(${WEEK[d.getUTCDay()]})`; }
function kstText(c) {
  if (c.status === "비상장") return ["-", "실적 미공시"];
  if (!c.date_local) return ["미발표", "미발표"];
  const local = day(c.date_local) + (c.time_local ? ` ${c.time_local}` : "");
  if (!c.kst) return [local, "시간 미공시"];
  const h = Number(c.kst.slice(11, 13)), m = Number(c.kst.slice(14, 16));
  return [local, `${day(c.kst.slice(0, 10))} ${h < 12 ? "오전" : "오후"} ${h > 12 ? h - 12 : h}시${m ? ` ${m}분` : ""}`];
}
const isWeb = (u) => typeof u === "string" && /^https?:\/\//.test(u);
// 지도·달력 (지도 바탕: assets/map-base.json, scripts/build_map_base.py 와 같은 투영)
const STATUS_COLOR = { 확정: "#1d8a4a", 예정: "#d49a00", 미발표: "#7b8794", 비상장: "#b8c0c8" };
const SVG = "http://www.w3.org/2000/svg";
function svg(tag, attrs = {}, text) {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (text !== undefined) n.textContent = text;
  return n;
}
function drawMap(fr, pins, label, fsDiv) {
  const s = svg("svg", { viewBox: `0 0 ${fr.w} ${fr.h}`, role: "img", "aria-label": label, class: "earn-svg" });
  s.appendChild(svg("rect", { x: 0, y: 0, width: fr.w, height: fr.h, class: "sea" }));
  for (const d of fr.paths) s.appendChild(svg("path", { d, class: "land" }));
  const fs = fr.w / fsDiv;
  for (const c of pins) {
    const x = (c.lon - fr.bbox[0]) * fr.k * fr.s, y = (fr.bbox[3] - c.lat) * fr.s;
    const below = c.map_label === "below", left = !below && (c.map_label === "left" || x > fr.w * 0.75);
    const g = svg("g");
    g.appendChild(svg("title", {}, `${c.name} — ${c.city} (${c.status})`));
    g.appendChild(svg("circle", { cx: x, cy: y, r: fs * 0.42, fill: STATUS_COLOR[c.status] || "#999", class: "pin" }));
    const tx = below ? Math.max(x, c.name.length * fs * 0.3) : left ? x - fs * 0.7 : x + fs * 0.7;
    g.appendChild(svg("text", { x: tx, y: below ? y + fs * 1.4 : y + fs * 0.35, "font-size": fs, "text-anchor": below ? "middle" : left ? "end" : "start", class: "pin-label" }, c.name));
    s.appendChild(g);
  }
  return s;
}
function drawCalendar(cs) {
  const ev = {};
  for (const c of cs) {
    if (!["확정", "예정"].includes(c.status) || !c.date_local) continue;
    const day = (c.kst || c.date_local).slice(0, 10);
    (ev[day] = ev[day] || []).push(c);
  }
  const months = [...new Set(Object.keys(ev).map((k) => k.slice(0, 7)))].sort().slice(0, 2);
  if (!months.length) return [el("p", { class: "muted", text: "공지된 발표일 없음" })];
  // 한 달이면 월 제목은 위 캡션에 넣어 지도와 윗선을 맞춘다
  const one = months.length === 1;
  if (one) document.getElementById("earn-cal-title").textContent = `발표일 달력 — ${months[0].slice(0, 4)}년 ${Number(months[0].slice(5))}월`;
  return months.map((ym) => {
    const [y, m] = ym.split("-").map(Number);
    const first = new Date(Date.UTC(y, m - 1, 1)).getUTCDay(), days = new Date(Date.UTC(y, m, 0)).getUTCDate();
    const cells = [];
    for (let i = 0; i < first; i++) cells.push(el("td"));
    for (let dnum = 1; dnum <= days; dnum++) {
      const items = ev[`${ym}-${String(dnum).padStart(2, "0")}`] || [];
      const td = el("td", { class: items.length ? (items.every((c) => c.status === "예정") ? "has tentative" : "has") : "" }, [el("span", { class: "cal-day", text: String(dnum) })]);
      for (const c of items) td.appendChild(el("span", { class: "cal-ev", "data-status": c.status, title: c.name, text: c.short || c.name }));
      cells.push(td);
    }
    while (cells.length % 7) cells.push(el("td"));
    const rows = [];
    for (let i = 0; i < cells.length; i += 7) rows.push(el("tr", {}, cells.slice(i, i + 7)));
    return el("table", { class: "cal" }, [
      one ? null : el("caption", { text: `${y}년 ${m}월` }),
      el("thead", {}, [el("tr", {}, [..."일월화수목금토"].map((w) => el("th", { text: w })))]),
      el("tbody", {}, rows),
    ]);
  });
}
async function initEarnVisual(cs) {
  document.getElementById("earn-cal").replaceChildren(...drawCalendar(cs));
  const lg = document.getElementById("earn-legend");
  lg.replaceChildren(...Object.keys(STATUS_COLOR).flatMap((s) => [el("span", { class: "dot", "data-status": s }), el("span", { text: ` ${s}   ` })]), el("span", { text: "— 확정 = 회사가 날짜를 공지, 예정 = 회사가 미리 밝힌 예정일(확정 전), 미발표 = 아직 공지 없음. 본사 위치는 도시 기준." }));
  try {
    const m = await fetch("assets/map-base.json?v=1").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
    const na = cs.filter((c) => typeof c.lon === "number" && c.lon < -30), eu = cs.filter((c) => typeof c.lon === "number" && c.lon >= -30);
    // 두 지도의 높이가 같도록 칸 너비를 각 지도의 가로세로 비율에 맞춘다
    const ra = m.frames.na.w / m.frames.na.h, rb = m.frames.eu.w / m.frames.eu.h;
    const vis = document.querySelector(".earn-visual");
    if (window.matchMedia("(min-width: 761px)").matches) vis.style.gridTemplateColumns = `minmax(0, ${ra}fr) minmax(0, ${rb}fr) minmax(0, ${(ra + rb) * 0.72}fr)`;
    document.getElementById("earn-map-na").replaceChildren(drawMap(m.frames.na, na, "북미 본사 위치 지도", 30));
    document.getElementById("earn-map-eu").replaceChildren(drawMap(m.frames.eu, eu, "유럽 본사 위치 지도", 30 * rb / ra));
    // 달력 높이를 지도 높이에 맞춘다(한 달일 때; 화면 크기가 바뀌면 다시 맞춤)
    const sync = () => {
      const cals = document.querySelectorAll("#earn-cal .cal"), svgEl = document.querySelector("#earn-map-na svg");
      if (cals.length !== 1 || !svgEl) return;
      const wide = window.matchMedia("(min-width: 761px)").matches;
      const h = svgEl.getBoundingClientRect().height, rows = cals[0].querySelectorAll("tbody tr");
      const headH = cals[0].querySelector("thead").getBoundingClientRect().height;
      cals[0].style.height = wide ? `${h}px` : "";
      // 주마다 행 높이를 똑같이
      for (const r of rows) r.style.height = wide ? `${(h - headH) / rows.length}px` : "";
    };
    sync();
    window.addEventListener("resize", sync);
  } catch (e) {
    document.getElementById("earn-map-na").replaceChildren(el("p", { class: "muted", text: "지도를 불러오지 못했습니다." }));
  }
}
async function initEarnings() {
  const box = document.getElementById("earn-list");
  try {
    const d = await fetch("data/earnings.json?v=" + Date.now()).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
    document.getElementById("earn-title").textContent = d.title;
    document.getElementById("earn-meta").textContent = `확인 ${d.checked}`;
    const order = { 확정: 0, 예정: 0, 미발표: 1, 비상장: 2 };
    const cs = [...d.companies].sort((a, b) => (order[a.status] - order[b.status]) || (a.date_local || "9").localeCompare(b.date_local || "9"));
    const head = el("tr", {}, ["회사", "본사", "발표 대상", "발표일(현지)", "한국시간", "상태", "비고", "지난해", "출처"].map((t) => el("th", { text: t })));
    const rows = cs.map((c) => {
      const [local, kst] = kstText(c);
      return el("tr", {}, [
        el("td", {}, [isWeb(c.ir_url) ? el("a", { href: c.ir_url, target: "_blank", rel: "noopener noreferrer", text: c.name }) : el("span", { text: c.name })]),
        el("td", {}, [el("span", { text: c.city }), el("br"), el("span", { class: "muted earn-addr", text: c.address })]),
        el("td", { text: c.report }),
        el("td", { text: local }),
        el("td", { class: "earn-kst", text: kst }),
        el("td", {}, [el("span", { class: "earn-status", "data-status": c.status, text: c.status })]),
        el("td", { class: "earn-note", text: c.note || "" }),
        el("td", { text: c.last_year ? day(c.last_year) : "-" }),
        el("td", {}, [isWeb(c.source_url) ? el("a", { href: c.source_url, target: "_blank", rel: "noopener noreferrer", text: "출처 ↗" }) : null]),
      ]);
    });
    initEarnVisual(cs);
    box.replaceChildren(el("div", { class: "earn-scroll" }, [el("table", { class: "link-table earn-table" }, [el("thead", {}, [head]), el("tbody", {}, rows)])]));
  } catch (e) {
    box.replaceChildren(el("p", { class: "muted", text: "실적 발표 일정을 불러오지 못했습니다." }));
  }
}
// 탭: 최근 공시 / 실적 발표 일정 / 링크 정보 (주소 끝 #links 로 바로 열 수 있음)
function showTab(name) {
  for (const b of document.querySelectorAll('[role="tab"]')) {
    const on = b.dataset.tab === name;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
    document.getElementById(b.getAttribute("aria-controls")).hidden = !on;
  }
}
for (const b of document.querySelectorAll('[role="tab"]')) {
  b.addEventListener("click", () => { showTab(b.dataset.tab); history.replaceState(null, "", "#" + b.dataset.tab); });
}
showTab(["#links", "#earnings"].includes(location.hash) ? location.hash.slice(1) : "disclosures");
init();
initEarnings();
