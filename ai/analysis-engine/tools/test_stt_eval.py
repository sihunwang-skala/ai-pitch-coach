"""합성 SRT와 엔진 단어 목록으로 숫자·군말·발화 경계를 확인한다."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from stt_eval import assess, edits, evaluate, measurements, metric_values, read_cues, summarize, term_mentions


def main():
    folder = Path(__file__).parent / "fixtures" / "stt_eval"
    cues = read_cues(folder / "reference.srt")
    words = json.loads((folder / "report.json").read_text())["words"]
    result = evaluate(cues, words + [dict(start=5.5, end=5.7, word="끝")])
    first, second = result["utterances"]
    assert first["numbers"]["missing"] == [(370, "건")]
    assert first["numbers"]["extra"] == [(300, "건")]
    assert first["fillers"]["missing"] == ["음"]
    assert second["numbers"] == dict(matched=[(3, "개월")], missing=[], extra=[])
    assert second["fillers"] == dict(matched=["어"], missing=[], extra=[])
    assert [word["word"] for word in result["outside_words"]] == ["끝"]

    reference = [{"start": 0, "end": 2, "reference": "기존 300건, 목표 370건"}]
    for hypothesis, accuracy, precision, recall, inserted in [
        ("기존 370건, 목표 300건", 0, 0, 0, 0),
        ("기존 300건, 추가 900건, 목표 370건", 2/3, 2/3, 1, 1),
        ("기존 300건, 목표 370명", .5, .5, .5, 0),
        ("기존 300건", .5, 1, .5, 0),
    ]:
        row = evaluate(reference, [{"word": hypothesis, "start": 0}])["utterances"][0]
        metrics = metric_values(measurements(row, {}))
        assert metrics["number_value_unit_accuracy"] == accuracy
        assert metrics["number_precision"] == precision and metrics["number_recall"] == recall
        assert metrics["inserted_numbers"] == inserted

    assert edits("가나", "가다라") == (2, 1)
    assert term_mentions("RFP와 알에프피, RAID", {"RFP": ["알에프피"], "AI": []}) == ["RFP", "RFP"]
    _, units = assess(folder / "reference.srt", folder / "report.json", {}, [])
    summary = summarize(units, 25)
    assert summary["number_value_unit_accuracy"]["value"] == 0.5
    assert summary["filler_precision"]["value"] == 1
    assert summary["filler_recall"]["value"] == 0.5
    assert summary["term_recall"]["ci95"] is None
    assert summary["cer"]["value"] > 0
    assert summary == summarize(units, 25)
    _, one = assess(folder / "reference.srt", folder / "report.json", {}, [1])
    assert summarize(one, 10)["number_value_unit_accuracy"]["ci95"] == [1., 1.]

    assert all(v["value"] is None for v in summarize([], 10).values())
    with TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        report.write_text(json.dumps({"words": words + [dict(start=6, end=6.5, word="RFP")]}))
        _, units = assess(folder / "reference.srt", report, {"RFP": ["알에프피"]}, [])
        summary = summarize(units, 10)
        assert summary["unspoken_term_mentions"]["value"] == 1
        assert summary["insertion_rate"]["value"] > 0


if __name__ == "__main__":
    main()
