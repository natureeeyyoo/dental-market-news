// 브라우저 콘솔용 정렬 검사: 미리보기 페이지에서 실행하면 실패 목록을 반환한다(빈 배열 = 통과).
(() => {
  const a = (id, date, cat, collected) => ({
    id, date, collected_at: collected,
    categories: [{ category: cat, subcategory: "x" }],
  });
  const list = [
    a("ai", "2026-12-02", "AI·기타", "2026-12-02T07:59:00+09:00"),
    a("dental", "2026-12-02", "덴탈사업", "2026-12-02T07:58:00+09:00"),
    a("osstem", "2026-12-02", "당사", "2026-12-02T07:57:00+09:00"),
    a("domestic", "2026-12-02", "국내경쟁사", "2026-12-02T07:56:00+09:00"),
    a("overseas", "2026-12-02", "해외경쟁사", "2026-12-02T07:55:00+09:00"),
    a("old-overseas", "2026-12-01", "해외경쟁사", "2026-12-01T07:55:00+09:00"),
    a("newer-dental", "2026-12-03", "덴탈사업", "2026-12-03T07:55:00+09:00"),
    a("osstem-late", "2026-12-02", "당사", "2026-12-02T08:10:00+09:00"),
  ];
  const got = sortArticles(list).map((x) => x.id);
  const want = ["newer-dental", "overseas", "domestic", "osstem-late", "osstem", "dental", "ai", "old-overseas"];
  const fails = [];
  if (JSON.stringify(got) !== JSON.stringify(want)) fails.push({ got, want });
  const tabs = [...document.querySelectorAll(".tab")].map((t) => t.firstChild.textContent);
  const wantTabs = ["전체", "해외경쟁사", "국내경쟁사", "당사", "덴탈사업", "AI·기타"];
  if (JSON.stringify(tabs) !== JSON.stringify(wantTabs)) fails.push({ tabs, wantTabs });
  return fails;
})();
