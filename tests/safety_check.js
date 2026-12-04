// 브라우저 콘솔용 안전 검사: 미리보기 페이지에서 실행하면 실패 목록을 반환한다(빈 배열 = 통과).
(() => {
  const fails = [];
  const base = { title: "t", source: "s", summary: "x", date: "2026-12-04",
    categories: [{ category: "덴탈사업", subcategory: "정책" }] };
  try {
    const n = renderArticle({ ...base, url: "javascript:alert(1)", collected_at: "2026-12-04T07:50:00+09:00" }, "2026-12-04");
    const href = n.querySelector("a").getAttribute("href");
    if (href !== null) fails.push({ case: "javascript url", href });
  } catch (e) { fails.push({ case: "javascript url threw", e: String(e) }); }
  try {
    renderArticle({ ...base, url: "https://a.com/1", collected_at: "bad" }, "2026-12-04");
  } catch (e) { fails.push({ case: "bad collected_at threw", e: String(e) }); }
  return fails;
})();
