package com.captainq.coach.document;

/**
 * 올려 둔 문서가 "어느 파일인지" (서버 안에서만 씀, API 응답이 아님).
 * 버전만으로는 모자람 — ✕로 지우고 다시 올리면 v1부터라 번호가 겹침 → 문서 줄 번호(documentId)까지 같이 봄.
 * 발표 스크립트가 지금 자료로 만든 것인지 볼 때 씀 (script/ScriptLoader)
 */
public record DocumentRef(Long documentId, int version) {}
