"use strict";

// 조사 아카이브: data/research.json 을 회사·주제·검색어로 거른다. 회사끼리·주제끼리는 OR, 회사와 주제 사이는 AND.
const st = { items: [], topics: [], companies: new Set(), topicsOn: new Set(), query: "" };

function el(tag, props = {}, children = []) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "text") n.textContent = v; else if (k === "class") n.className = v; else n.setAttribute(k, v);
  }
  for (const c of children) if (c) n.appendChild(c);
  return n;
}
const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : null);

function matches(i, { companies = st.companies, topics = st.topicsOn, query = st.query } = {}) {
  if (companies.size && !i.companies.some((c) => companies.has(c))) return false;
  if (topics.size && !i.topics.some((t) => topics.has(t))) return false;
  const q = query.trim().toLowerCase();
  if (!q) return true;
  const hay = [i.title, i.memo, ...i.companies, ...i.topics, ...i.files.map((f) => f.name)].join(" ").toLowerCase();
  return hay.includes(q);
}

function chips(nodeId, values, on, countFor) {
  document.getElementById(nodeId).replaceChildren(...values.map((v) => {
    const b = el("button", { type: "button", class: "chip", "aria-pressed": String(on.has(v)) });
    b.append(document.createTextNode(v), el("span", { class: "count", text: " " + countFor(v) }));
    b.addEventListener("click", () => { on.has(v) ? on.delete(v) : on.add(v); render(); });
    return b;
  }));
}

function card(i) {
  const memo = el("p", { class: "rs-memo", text: i.memo || "" });
  const kids = [
    el("div", { class: "rs-head" }, [
      el("span", { class: "rs-date", text: i.date }),
      el("h2", { class: "rs-title", text: i.title }),
    ]),
    el("div", { class: "rs-tags" }, [
      ...i.companies.map((c) => el("span", { class: "rs-tag co", text: c })),
      ...i.topics.map((t) => el("span", { class: "rs-tag", text: "#" + t })),
    ]),
  ];
  if (i.memo) {
    kids.push(memo);
    if (i.memo.split("\n").length > 4 || i.memo.length > 240) {
      memo.classList.add("clamp");
      const more = el("button", { type: "button", class: "link-btn", text: "펼치기" });
      more.addEventListener("click", () => { const c = memo.classList.toggle("clamp"); more.textContent = c ? "펼치기" : "접기"; });
      kids.push(more);
    }
  }
  // 붙여 넣은 이미지(assets)는 작은 미리보기로, 나머지 파일은 링크로
  const isImg = (f) => /\/user-attachments\/assets\//.test(f.url);
  const imgs = i.files.filter((f) => safeUrl(f.url) && isImg(f));
  if (imgs.length) kids.push(el("div", { class: "rs-imgs" }, imgs.map((f) =>
    el("a", { href: f.url, target: "_blank", rel: "noopener noreferrer", title: f.name }, [el("img", { src: f.url, alt: f.name, loading: "lazy" })]))));
  const att = [
    ...i.files.filter((f) => safeUrl(f.url) && !isImg(f)).map((f) => el("a", { href: f.url, target: "_blank", rel: "noopener noreferrer", text: "📎 " + f.name })),
    ...i.links.filter(safeUrl).map((u) => el("a", { href: u, target: "_blank", rel: "noopener noreferrer", text: "🔗 " + u.replace(/^https?:\/\//, "").slice(0, 60) })),
  ];
  if (att.length) kids.push(el("div", { class: "rs-att" }, att));
  if (safeUrl(i.issue_url)) kids.push(el("a", { class: "rs-edit", href: i.issue_url, target: "_blank", rel: "noopener noreferrer", text: "수정·삭제 ↗" }));
  return el("article", { class: "rs-card" }, kids);
}

function render() {
  const companies = [...new Set(st.items.flatMap((i) => i.companies))].sort((a, b) => a.localeCompare(b, "ko"));
  const topics = [...new Set([...st.topics, ...st.items.flatMap((i) => i.topics)])]
    .filter((t) => st.items.some((i) => i.topics.includes(t)));
  // 건수: 다른 쪽 선택과 검색어는 반영하고, 같은 쪽 선택은 무시한 개수
  chips("rs-companies", companies, st.companies, (c) => st.items.filter((i) => i.companies.includes(c) && matches(i, { companies: new Set() })).length);
  chips("rs-topics", topics, st.topicsOn, (t) => st.items.filter((i) => i.topics.includes(t) && matches(i, { topics: new Set() })).length);
  const list = st.items.filter((i) => matches(i));
  document.getElementById("rs-count").textContent = st.items.length ? `${list.length}건 / 전체 ${st.items.length}건` : "";
  document.getElementById("rs-list").replaceChildren(...(list.length ? list.map(card)
    : [el("p", { class: "muted", text: st.items.length ? "조건에 맞는 조사가 없습니다." : "아직 올린 조사가 없습니다. '+ 조사 추가'로 첫 조사를 올려 보세요." })]));
}

async function init() {
  document.getElementById("rs-query").addEventListener("input", (e) => { st.query = e.target.value; render(); });
  try {
    const d = await fetch("data/research.json?v=" + Date.now()).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
    st.items = (d.items || []).map((i) => ({ companies: [], topics: [], files: [], links: [], memo: "", ...i }));
    st.topics = d.topics || [];
    render();
  } catch (e) {
    document.getElementById("rs-list").replaceChildren(el("p", { class: "muted", text: "조사 목록을 불러오지 못했습니다." }));
  }
}
init();
