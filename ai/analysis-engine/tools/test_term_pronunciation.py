"""공식 용어·슬라이드 대조에서만 발음 후보를 쓰고 실제 발화와 음절 계산을 보존한다."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import crosscheck, phonetic, pipeline, rules, scenes


def main():
    sentences = [{"start": 1., "end": 5., "text": "음 그 그 비투비와 엔투를 씁니다. 데이터메시를 구축합니다."}]
    original = deepcopy(sentences)
    terms = ["B2B", "N2SF", "datamesh", "B2C", "B3B", "cloudmesh"]
    with patch.object(crosscheck.llm, "_ask_views", return_value={}):
        result = crosscheck.check_terms(sentences, terms)
    assert [row["used"] for row in result["terms"]] == [True, True, True, False, False, False]
    assert sentences == original
    for term, utterance in [("N2SF", "엔 투 에스 에프"), ("B2B", "비2비"), ("B2B", "비 투 비"),
                            ("Edge Cache", "엣지 캐쉬"), ("datamesh", "데이터 메쉬"),
                            ("SmartCity", "스마트시티"), ("smart city", "스마트시티"),
                            ("CloudFlow", "클라우드 플로우"), ("CloudFlow", "클라우드 플로"), ("DataOps", "데이터 옵스")]:
        assert phonetic.same(term, utterance) and phonetic.find(term, utterance)[0]
    for term, utterance in [("N2SF", "엔투비"), ("N2SF", "엔투에스지"), ("N3SF", "엔투"),
                            ("quuxplatform", "플랫폼"), ("B2B", "비투씨")]:
        assert not phonetic.find(term, utterance)[0] and not phonetic.same(term, utterance)
    with patch.object(crosscheck.llm, "_ask_views", return_value={}):
        unresolved = crosscheck.check_terms(sentences, ["quuxplatform"])
    assert unresolved["terms"][0]["status"] == crosscheck.ST_UNSURE
    card = rules.check_terms_group(unresolved)
    assert card["status"] == rules.ST_SKIP and not card["items"]
    assert crosscheck._used("quuxplatform", [{"text": "quuxplatform"}])
    assert not crosscheck._near("QuuxPlatform", "FrooPlatform")
    assert phonetic.read_word("B2B") == "비2비"

    sentence = {"start": 1., "end": 3., "text": "비투비 데이터메시 구축 계획을 공유합니다"}
    report = {"duration": 4, "words": [{"word": "발표", "start": 1., "end": 3., "prob": .9}],
              "transcript": [sentence], "slides": [{"n": 1, "start": 0, "end": 4}]}
    frame = {"t": 2., "pose": True, "face": True, "ls": [.3,.5], "rs": [.7,.5], "nose": [.5,.25]}
    for label, expected in [("B2B datamesh", True), ("B2C datamesh", False)]:
        project = {"slides_text": "[슬라이드 1]\n" + label + " 구축 계획을 공유합니다"}
        with patch.object(scenes.motion, "head_drops", return_value={id(frame)}):
            extra = scenes.build(report, pipeline.load_rubric(), [frame], project=project)
        assert any(c["id"] == "reading" for c in extra["scene_cards"]) == expected


if __name__ == "__main__":
    main()
