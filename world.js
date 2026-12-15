"use strict";

// 국가별 뉴스: data/world.json 을 그룹·나라·주제로 거른다. 같은 줄 안은 OR, 줄끼리는 AND.
const st = { items: [], cfg: null, groups: new Set(), countries: new Set(), topics: new Set(), hidden: {}, showHidden: false };

function el(tag, props = {}, children = []) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "text") n.textContent = v; else if (k === "class") n.className = v; else n.setAttribute(k, v);
  }
  for (const c of children) if (c) n.appendChild(c);
  return n;
}
const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : null);

function pass(i, skip) {
  if (skip !== "groups" && st.groups.size && !st.groups.has(i.group)) return false;
  if (skip !== "countries" && st.countries.size && !st.countries.has(i.country)) return false;
  if (skip !== "topics" && st.topics.size && !st.topics.has(i.topic)) return false;
  return true;
}

function chipRow(nodeId, values, on, field, label = (v) => v) {
  const pool = st.items.filter((i) => pass(i, nodeId.slice(3)));
  document.getElementById(nodeId).replaceChildren(...values.map((v) => {
    const n = pool.filter((i) => i[field] === v).length;
    const b = el("button", { type: "button", class: "chip", "aria-pressed": String(on.has(v)) });
    b.append(document.createTextNode(label(v)), el("span", { class: "count", text: " " + n }));
    b.addEventListener("click", () => { on.has(v) ? on.delete(v) : on.add(v); render(); });
    return b;
  }));
}

function card(i) {
  const href = safeUrl(i.url);
  const title = href ? el("a", { href, target: "_blank", rel: "noopener noreferrer", text: i.title }) : document.createTextNode(i.title);
  return el("article", { class: "rs-card" + (st.hidden[i.id] ? " is-hidden" : "") }, [
    el("div", { class: "wn-tags" }, [
      el("span", { class: "wn-group", "data-group": i.group, text: i.group }),
      el("span", { class: "wn-country", text: i.country }),
      el("span", { class: "rs-tag", text: i.topic }),
    ]),
    el("h2", { class: "rs-title" }, [title]),
    el("p", { class: "rs-date", text: i.source }),
    el("p", { class: "rs-memo", text: i.summary }),
    i.implication ? el("p", { class: "wn-imp" }, [el("strong", { text: "당사 시사점 " }), document.createTextNode(i.implication)]) : null,
    el("div", { class: "memo-row" }, [hideControl(i, st.hidden, el)]),
  ]);
}

// 뉴스 대시보드와 같은 모양: 왼쪽에 날짜(월.일, 요일·건수), 오른쪽에 그날 기사
const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];
function byDate(list) {
  const groups = new Map();
  for (const i of list) {
    if (!groups.has(i.date)) groups.set(i.date, []);
    groups.get(i.date).push(i);
  }
  return [...groups].map(([date, items]) => {
    const [y, m, d] = date.split("-").map(Number);
    const wd = WEEKDAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
    return el("section", { class: "day", "aria-label": date }, [
      el("div", { class: "day-label" }, [
        el("span", { class: "day-num", text: `${m}.${String(d).padStart(2, "0")}` }),
        el("span", { class: "day-meta", text: `${y}년 ${wd}요일, ${items.length}건` }),
      ]),
      el("div", { class: "day-list" }, items.map(card)),
    ]);
  });
}

function render() {
  const g = st.cfg.groups;
  chipRow("wn-groups", Object.keys(g), st.groups, "group", (v) => `${v}그룹`);
  // 나라 칩: 기사가 있는 나라만, 그룹 순서대로. 그룹을 고르면 그 그룹 나라만.
  const order = Object.entries(g).flatMap(([grp, cs]) => cs.map((c) => [grp, c]));
  const has = new Set(st.items.map((i) => i.country));
  const shown = order.filter(([grp, c]) => has.has(c) && (!st.groups.size || st.groups.has(grp))).map(([, c]) => c);
  for (const c of [...st.countries]) if (!shown.includes(c)) st.countries.delete(c);
  chipRow("wn-countries", shown, st.countries, "country");
  chipRow("wn-topics", st.cfg.topics.filter((t) => st.items.some((i) => i.topic === t)), st.topics, "topic");

  const matched = st.items.filter((i) => pass(i));
  const list = visibleArticles(matched, st.hidden, st.showHidden);
  document.getElementById("wn-count").textContent = st.items.length ? `${list.length}건` : "";
  const box = document.getElementById("wn-list");
  const toggle = hiddenToggle(hiddenCount(matched, st.hidden), st.showHidden, el, () => { st.showHidden = !st.showHidden; render(); }) || "";
  if (!st.items.length) box.replaceChildren(el("p", { class: "muted", text: "아직 모인 기사가 없습니다. 평일 아침 7시에 갱신됩니다." }));
  else if (!list.length) box.replaceChildren(el("p", { class: "muted", text: "조건에 맞는 기사가 없습니다." }), toggle);
  else box.replaceChildren(...byDate(list), toggle);
}

async function init() {
  try {
    const [data, cfg] = await Promise.all(["data/world.json", "config/countries.json"].map((u) =>
      fetch(u + "?t=" + Date.now()).then((r) => { if (!r.ok) throw new Error(u); return r.json(); })));
    st.hidden = await loadHidden();
    st.cfg = cfg;
    // 그룹별 포함 나라 안내(config/countries.json 그대로)
    document.getElementById("wn-legend").replaceChildren(...Object.entries(cfg.groups).flatMap(([g, cs]) => [
      el("dt", {}, [el("span", { class: "wn-group", "data-group": g, text: `${g}그룹` })]),
      el("dd", { text: cs.join(", ") }),
    ]));
    st.items = (data.items || []).slice().sort((a, b) => (b.date + b.collected_at).localeCompare(a.date + a.collected_at));
    render();
  } catch (e) {
    document.getElementById("wn-list").replaceChildren(el("p", { class: "muted", text: "기사를 불러오지 못했습니다." }));
  }
}
init();
