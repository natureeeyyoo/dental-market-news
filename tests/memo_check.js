// 기사 메모 검사: 대시보드 미리보기에서 이 파일을 <script>로 불러오면 window.memoCheck 에 실패 목록이 담긴다(빈 배열 = 통과).
// (CSP 때문에 콘솔 eval 대신 script 태그로 불러온다)
window.memoCheck = (() => {
  const fails = [];
  try {
  const eq = (name, got, want) => { if (JSON.stringify(got) !== JSON.stringify(want)) fails.push({ name, got, want }); };
  // 불러오기: 같은 기사는 updated 가 더 최근인 쪽, 형식이 틀린 항목은 버림
  eq("merge", mergeNotes(
    { a: { text: "내 것", updated: "2026-12-09T10:00" }, b: { text: "옛것", updated: "2026-12-01T10:00" } },
    { b: { text: "새것", updated: "2026-12-05T10:00" }, c: { text: "추가", updated: "2026-12-02T10:00" }, d: { text: 3 }, e: "x" }),
  { a: { text: "내 것", updated: "2026-12-09T10:00" }, b: { text: "새것", updated: "2026-12-05T10:00" }, c: { text: "추가", updated: "2026-12-02T10:00" } });
  eq("merge-bad-file", mergeNotes({ a: { text: "x", updated: "1" } }, [1, 2]), null);
  // 검색: 내 메모·공유 메모 내용도 찾는다
  const arts = [{ id: "a", title: "가", summary: "", source: "" }, { id: "b", title: "나", summary: "", source: "" }];
  eq("search-my-note", filterArticles(arts, { query: "임플란트", notes: { b: { text: "임플란트 가격" } } }).map((x) => x.id), ["b"]);
  eq("search-shared", filterArticles(arts, { query: "공유글", shared: { a: [{ text: "공유글" }] } }).map((x) => x.id), ["a"]);
  // 공유 저장 양식 주소: 값은 인코딩, 양식 id 는 article_id·article_title·memo
  const u = new URL(noteIssueUrl({ id: "abc", title: "제목 & 기호" }, "메모 #1"));
  eq("issue-url", [u.searchParams.get("template"), u.searchParams.get("article_id"), u.searchParams.get("article_title"), u.searchParams.get("memo")],
    ["add-note.yml", "abc", "제목 & 기호", "메모 #1"]);
  } catch (e) { fails.push({ error: e.message }); }
  return fails;
})();
