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
    el("a", { href: /^https?:\/\//.test(i.url) ? i.url : "#", target: "_blank", rel: "noopener noreferrer", text: i.title }),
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
// 탭: 최근 공시 / 링크 정보 (주소 끝 #links 로 바로 열 수 있음)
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
showTab(location.hash === "#links" ? "links" : "disclosures");
init();
