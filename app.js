"use strict";

// 탭 순서이자, 같은 날짜 안에서 기사를 보여주는 순서 (경쟁사 > 당사 > 덴탈사업 > AI·기타)
const CATEGORY_ORDER = ["해외경쟁사", "국내경쟁사", "당사", "덴탈사업", "AI·기타"];
const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

// 중요 표시(별표): 서버 없이 이 브라우저에만 저장한다
const STAR_KEY = "dmn-starred";
function loadStars() {
  try { return new Set(JSON.parse(localStorage.getItem(STAR_KEY) || "[]")); } catch (e) { return new Set(); }
}
function saveStars() {
  try { localStorage.setItem(STAR_KEY, JSON.stringify([...state.starred])); } catch (e) { /* 저장 불가 환경은 무시 */ }
}

const state = { articles: [], categories: {}, category: "전체", subcategory: null, query: "", onlyStarred: false, starred: loadStars() };

function categoryRank(a) {
  const main = (a.categories || [])[0];
  const i = main ? CATEGORY_ORDER.indexOf(main.category) : -1;
  return i === -1 ? CATEGORY_ORDER.length : i;
}

// 날짜 최신순 → 같은 날짜는 대표 분류 순 → 같은 분류는 수집 시각 최신순
function sortArticles(list) {
  return [...list].sort((a, b) => {
    if (a.date !== b.date) return a.date < b.date ? 1 : -1;
    const r = categoryRank(a) - categoryRank(b);
    if (r !== 0) return r;
    return (a.collected_at || "") < (b.collected_at || "") ? 1 : -1;
  });
}

function filterArticles(list, { category, subcategory, query, onlyStarred, starred }) {
  const q = (query || "").trim().toLowerCase();
  return list.filter((a) => {
    if (a.hidden) return false;
    if (onlyStarred && !(starred && starred.has(a.id))) return false;
    if (category && category !== "전체") {
      const hit = (a.categories || []).some((c) =>
        c.category === category && (!subcategory || c.subcategory === subcategory));
      if (!hit) return false;
    }
    if (q) {
      const hay = [a.title, a.title_original, a.summary, a.source].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function kstDate(iso) {
  const d = iso ? new Date(iso) : new Date();
  if (Number.isNaN(d.getTime())) return "";
  return new Date(d.getTime() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

function isWebUrl(u) { return typeof u === "string" && /^https?:\/\//i.test(u); }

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

function renderUpdated(lastUpdated) {
  const node = document.getElementById("updated");
  if (!lastUpdated) { node.textContent = "아직 수집된 기사가 없습니다"; return; }
  const d = new Date(lastUpdated);
  const t = new Date(d.getTime() + 9 * 3600 * 1000).toISOString();
  node.textContent = `마지막 업데이트 ${t.slice(0, 10)} ${t.slice(11, 16)}`;
}

// 매체 목록이 2회 연속 열리지 않으면 상단에 안내 (수집 작업이 source_status 에 기록)
function renderSourceAlert(status) {
  const bad = Object.entries(status).filter(([, v]) => v && v.fails >= 2);
  if (!bad.length) return;
  const text = bad.map(([name, v]) => `${name}(${String(v.failing_since).slice(5).replace("-", ".")}부터 ${v.fails}회)`).join(", ");
  const node = el("p", { class: "source-alert", role: "status",
    text: `접속 안 되는 매체: ${text} — 이 매체 기사는 빠질 수 있습니다. 웹 검색으로는 계속 수집합니다.` });
  document.querySelector(".masthead").after(node);
}

function renderTabs() {
  const visible = state.articles.filter((a) => !a.hidden);
  const count = (cat) => cat === "전체" ? visible.length
    : visible.filter((a) => (a.categories || []).some((c) => c.category === cat)).length;
  const tabs = document.getElementById("tabs");
  tabs.replaceChildren(...["전체", ...CATEGORY_ORDER].map((cat) => {
    const b = el("button", { class: "tab", role: "tab", type: "button",
      "aria-selected": String(state.category === cat) }, [
      document.createTextNode(cat),
      el("span", { class: "count", text: String(count(cat)) }),
    ]);
    b.addEventListener("click", () => { state.category = cat; state.subcategory = null; render(); });
    return b;
  }));

  const chips = document.getElementById("chips");
  const subs = state.category === "전체" ? [] : (state.categories[state.category] || []);
  chips.replaceChildren(...subs.map((sub) => {
    const b = el("button", { class: "chip", type: "button",
      "aria-pressed": String(state.subcategory === sub), text: sub });
    b.addEventListener("click", () => {
      state.subcategory = state.subcategory === sub ? null : sub; render();
    });
    return b;
  }));
}

function renderArticle(a, today) {
  const meta = el("div", { class: "meta" }, [
    el("span", { class: "source", text: a.source }),
    ...(a.categories || []).map((c) =>
      el("span", { class: "badge", "data-cat": c.category, text: `${c.category} › ${c.subcategory}` })),
    kstDate(a.collected_at) === today ? el("span", { class: "is-new", text: "NEW" }) : null,
  ]);
  const on = state.starred.has(a.id);
  const star = el("button", { type: "button", class: "star", "aria-pressed": String(on),
    "aria-label": on ? "중요 표시 해제" : "중요 표시", title: on ? "중요 표시 해제" : "중요 표시", text: on ? "★" : "☆" });
  star.addEventListener("click", () => {
    state.starred.has(a.id) ? state.starred.delete(a.id) : state.starred.add(a.id);
    saveStars(); renderFeed(); updateStarToggle();
  });
  return el("article", { class: "article" + (on ? " is-starred" : "") }, [
    star,
    meta,
    el("h2", { class: "title" }, [
      // http(s) 주소만 링크로 만든다 (javascript: 등 차단)
      isWebUrl(a.url)
        ? el("a", { href: a.url, target: "_blank", rel: "noopener noreferrer", text: a.title })
        : el("a", { text: a.title }),
    ]),
    a.title_original ? el("p", { class: "title-original", text: a.title_original }) : null,
    el("p", { class: "summary", text: a.summary }),
  ]);
}

function renderFeed() {
  const feed = document.getElementById("feed");
  const list = sortArticles(filterArticles(state.articles, state));
  if (!list.length) {
    const msg = state.onlyStarred && !state.query && state.category === "전체"
      ? "중요 표시한 기사가 없습니다. 기사 오른쪽 위 ☆를 눌러 표시하세요."
      : state.query || state.category !== "전체" || state.onlyStarred
      ? "조건에 맞는 기사가 없습니다. 다른 분류나 검색어를 선택해 보세요."
      : "표시할 기사가 없습니다";
    feed.replaceChildren(el("p", { class: "empty", text: msg }));
    return;
  }
  const today = kstDate();
  const groups = new Map();
  for (const a of list) {
    if (!groups.has(a.date)) groups.set(a.date, []);
    groups.get(a.date).push(a);
  }
  feed.replaceChildren(...[...groups].map(([date, arts]) => {
    const [y, m, d] = date.split("-").map(Number);
    const wd = WEEKDAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
    return el("section", { class: "day", "aria-label": date }, [
      el("div", { class: "day-label" }, [
        el("span", { class: "day-num", text: `${m}.${String(d).padStart(2, "0")}` }),
        el("span", { class: "day-meta", text: `${y}년 ${wd}요일, ${arts.length}건` }),
      ]),
      el("div", { class: "day-list" }, arts.map((a) => renderArticle(a, today))),
    ]);
  }));
}

// 탭이 더 있을 때만 오른쪽 흐림 표시
function updateTabHint() {
  const t = document.getElementById("tabs");
  t.classList.toggle("has-more", t.scrollLeft + t.clientWidth < t.scrollWidth - 4);
}

function updateStarToggle() {
  const b = document.getElementById("star-filter");
  b.setAttribute("aria-pressed", String(state.onlyStarred));
  b.textContent = `★ 중요 ${state.starred.size}`;
}

function render() { renderTabs(); renderFeed(); updateTabHint(); updateStarToggle(); }

async function init() {
  const params = new URLSearchParams(location.search);
  const dataFile = params.get("data") === "sample" ? "data/sample.json" : "data/articles.json";
  const bust = `?v=${Date.now()}`;
  try {
    const [data, cats] = await Promise.all([
      fetch(dataFile + bust).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }),
      fetch("config/categories.json" + bust).then((r) => r.json()),
    ]);
    state.articles = data.articles || [];
    state.categories = cats;
    renderUpdated(data.last_run || data.last_updated);
    renderSourceAlert(data.source_status || {});
  } catch (e) {
    document.getElementById("updated").textContent = "기사 데이터를 불러오지 못했습니다. 잠시 후 새로고침해 주세요.";
  }
  document.getElementById("tabs").addEventListener("scroll", updateTabHint, { passive: true });
  window.addEventListener("resize", updateTabHint);
  document.getElementById("query").addEventListener("input", (e) => { state.query = e.target.value; renderFeed(); });
  document.getElementById("star-filter").addEventListener("click", () => { state.onlyStarred = !state.onlyStarred; renderFeed(); updateStarToggle(); });
  render();
  markNewDisclosures();
}

// 상단 '공시·IR 링크' 버튼에 최근 3일 안에 새로 확인된 공시 수를 붙인다
async function markNewDisclosures() {
  try {
    const d = await fetch("data/disclosures.json?v=" + Date.now()).then((r) => r.json());
    const n = (d.items || []).filter((i) => {
      const t = new Date(i.first_seen.length === 10 ? i.first_seen + "T00:00:00+09:00" : i.first_seen).getTime();
      return Date.now() - t < 3 * 86400000;
    }).length;
    const a = document.querySelector('.mast-links a[href="links.html"]');
    if (n && a) {
      a.classList.add("has-new");
      a.title = `최근 3일 안에 새로 확인된 공시 ${n}건`;
      a.appendChild(el("span", { class: "mast-badge", text: `새 공시 ${n}` }));
    }
  } catch (e) { /* 공시 데이터가 없으면 표시하지 않음 */ }
}

window.sortArticles = sortArticles;
window.filterArticles = filterArticles;
init();
