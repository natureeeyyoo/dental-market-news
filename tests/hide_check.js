// 기사 숨김 검사: 대시보드·국가별 뉴스 미리보기에서 <script>로 불러오면 window.hideCheck 에 실패 목록(빈 배열 = 통과).
window.hideCheck = (() => {
  const fails = [];
  try {
    const eq = (name, got, want) => { if (JSON.stringify(got) !== JSON.stringify(want)) fails.push({ name, got, want }); };
    const arts = [{ id: "a" }, { id: "b" }, { id: "c" }];
    const hidden = { b: { reason: "중복" } };
    // 기본: 숨긴 기사 제외 / 숨긴 기사 보기: 전부
    eq("hide-default", visibleArticles(arts, hidden, false).map((x) => x.id), ["a", "c"]);
    eq("hide-show", visibleArticles(arts, hidden, true).map((x) => x.id), ["a", "b", "c"]);
    eq("hide-count", hiddenCount(arts, { b: {}, zz: {} }), 1);
    // 숨기기 양식 주소: 양식 id 는 article_id·article_title
    const u = new URL(hideIssueUrl({ id: "abc", title: "제목 & 기호" }));
    eq("hide-url", [u.searchParams.get("template"), u.searchParams.get("article_id"), u.searchParams.get("article_title")],
      ["hide-article.yml", "abc", "제목 & 기호"]);
  } catch (e) { fails.push({ error: e.message }); }
  return fails;
})();
