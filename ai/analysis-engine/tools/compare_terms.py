"""받아 적기 힌트(발표 건 용어)를 넣기 전·후를 실제 영상으로 비교한다 (구현기록 36).

전: 리포트에 저장된 단어(군말 문장만 힌트). 후: 같은 영상을 audio.stt_prompt(발표 건) 힌트로 다시 받아 적은 것.
재는 것(영상·화면은 보지 않고 글자와 숫자만):
  - 용어 맞힘: 힌트 용어 + 따로 본 낱말(통합 시험, 건별)이 대본에 나온 횟수 대비 전사문에 나온 횟수
  - 알려진 오인식("옵소", "시업", "컴벌") 수
  - 대본과의 글자 일치율(difflib, 띄어쓰기·문장부호 뺀 글자 비교. 발표자가 대본과 다르게 말한 부분도 섞임 — 전후 비교용)
  - 군말 수(힌트가 길어져 군말이 더 지워지는지), 단어 수
새로 받아 적은 단어는 data/sessions/<id>/stt_terms_words.json에 저장(다시 분석할 때 받아 적기를 또 하지 않게).
사용: python tools/compare_terms.py [--hotwords] <세션ID> ...
  --hotwords: 힌트를 initial_prompt 대신 hotwords(30초 창마다 다시 넣음)로. 단어는 stt_hot_words.json
"""
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import audio as A  # noqa: E402

DATA = ROOT / "data" / "sessions"
EXTRA = ["통합 시험", "건별"]
KNOWN_BAD = ["옵소", "시업", "컴벌"]


def flat(s):
    return re.sub(r"[^가-힣a-z0-9]", "", s.lower())


def text_of(words):
    return " ".join(w["word"] for w in words)


def main():
    hot = "--hotwords" in sys.argv
    for sid in [x for x in sys.argv[1:] if not x.startswith("--")]:
        d = DATA / sid
        r = json.loads((d / "report.json").read_text())
        project = json.loads((ROOT / "data" / "projects" / f"{r['project_id']}.json").read_text())
        prompt = A.stt_prompt(project)
        out = d / ("stt_hot_words.json" if hot else "stt_terms_words.json")
        if out.exists():
            new = json.loads(out.read_text())
        else:
            media = A.load_audio(next(d.glob("media.*")))
            # hotwords: 처음 힌트는 예전처럼 군말 문장만, 용어+군말 문장은 창마다
            new = A.transcribe(media, hotwords=prompt) if hot else A.transcribe(media, prompt=prompt)
            out.write_text(json.dumps(new, ensure_ascii=False))
        old = r["words"]
        script = re.sub(r"\[슬라이드 \d+\]", " ", project.get("script_text", ""))
        terms = [t for t in prompt.split("주요 용어: ", 1)[-1].split(". 음")[0].split(", ") if t] + EXTRA
        fs, fo, fn = flat(script), flat(text_of(old)), flat(text_of(new))
        rows = []
        for t in terms:
            k = flat(t)
            exp = fs.count(k)
            if exp:
                rows.append((t, exp, fo.count(k), fn.count(k)))
        hit_o = sum(min(o, e) for _, e, o, _ in rows)
        hit_n = sum(min(n, e) for _, e, _, n in rows)
        tot = sum(e for _, e, _, _ in rows)
        sim = lambda a: difflib.SequenceMatcher(None, a, fs, autojunk=False).ratio()
        bad_o = sum(fo.count(flat(b)) for b in KNOWN_BAD)
        bad_n = sum(fn.count(flat(b)) for b in KNOWN_BAD)
        fil = lambda ws: sum(A.is_filler(w["word"]) for w in ws)
        print(json.dumps({"sid": sid, "title": r["title"][-12:], "terms_hit": [hit_o, hit_n, tot],
                          "known_bad": [bad_o, bad_n], "script_sim": [round(sim(fo), 3), round(sim(fn), 3)],
                          "fillers": [fil(old), fil(new)], "words": [len(old), len(new)],
                          "per_term": [r_ for r_ in rows if r_[2] != r_[3]]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
