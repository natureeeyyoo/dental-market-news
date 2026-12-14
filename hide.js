"use strict";

// 관리자 숨김: data/hidden.json 에 있는 기사 id 는 모든 사람에게서 숨긴다.
// 숨기기·해제는 GitHub '기사 숨기기' 양식으로 하고, 저장소 주인이 올린 것만 Actions가 반영한다.
const HIDE_FORM = "https://github.com/natureeeyyoo/dental-market-news/issues/new";

function hideIssueUrl(a) {
  const q = new URLSearchParams({ template: "hide-article.yml", title: "기사 숨기기", article_id: a.id, article_title: a.title || "" });
  return `${HIDE_FORM}?${q}`;
}
function visibleArticles(list, hidden, showHidden) { return showHidden ? list : list.filter((a) => !hidden[a.id]); }
function hiddenCount(list, hidden) { return list.filter((a) => hidden[a.id]).length; }

async function loadHidden() {
  try {
    const r = await fetch("data/hidden.json?v=" + Date.now());
    const d = r.ok ? await r.json() : {};
    return (d && typeof d.hidden === "object" && d.hidden) || {};
  } catch (e) { return {}; }
}

// 카드 아래 줄: 숨긴 기사면 '숨김 · 이유 · 숨김 해제', 아니면 '숨기기' 링크(관리자용)
function hideControl(a, hidden, el) {
  const h = hidden[a.id];
  const safe = (u) => (/^https?:\/\//i.test(u || "") ? u : null);
  if (h) {
    const href = safe(h.issue_url);
    return el("div", { class: "hide-note" }, [
      el("span", { text: `숨긴 기사${h.reason ? " · " + h.reason : ""}` }),
      href ? el("a", { href, target: "_blank", rel: "noopener noreferrer", text: "숨김 해제 ↗", title: "열린 글을 편집해 '숨김 해제'를 체크하세요" }) : null,
    ]);
  }
  return el("a", { class: "hide-link", href: hideIssueUrl(a), target: "_blank", rel: "noopener noreferrer",
    text: "숨기기", "aria-label": "숨기기 (관리자용)", title: "관리자용: GitHub 양식이 열립니다. 저장소 주인이 제출하면 모든 사람에게서 숨겨집니다." });
}

// 목록 끝 '숨긴 기사 N건 보기' 버튼. 숨긴 기사가 없으면 null
function hiddenToggle(n, showing, el, onClick) {
  if (!n) return null;
  const b = el("button", { type: "button", class: "chip hide-toggle", "aria-pressed": String(showing),
    text: showing ? `숨긴 기사 감추기` : `숨긴 기사 ${n}건 보기` });
  b.addEventListener("click", onClick);
  return el("p", { class: "hide-toggle-row" }, [b]);
}
