"""실측 0과 미측정, 관측표와 눈가림 채점표를 구별한다."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "report.json"
    report = {"id":"S1", "title":"강의", "words":[{"word":"목표는","start":0,"end":.5},
              {"word":"95%","start":.7,"end":1},{"word":"이상","start":1.3,"end":2}],
              "messages":{"checks":[{"id":"M1","pass":True,"t":0,"text":"목표"}]},
              "transcript":[{"start":0,"end":2,"text":"목표는 95% 이상"}],
              "emphasis":[{"message_id":"M1","t0":0,"t1":2,"gesture":False,"loud_db_delta":0}],
              "deictic":[{"t0":0,"t1":2,"pointed":False,"looked":None}],
              "findings":[{"start":0,"end":2,"code":"BODY_SWAY"}]}
    path.write_text(json.dumps(report))
    def read(*flags):
        output = subprocess.check_output([sys.executable, str(Path(__file__).with_name("export_checks.py")),
                                          *flags, str(path)], text=True)
        return list(csv.DictReader(output.splitlines()))
    rows = read()
    assert [r["kind"] for r in rows] == ["message", "number", "deictic", "BODY_SWAY"]
    assert rows[0]["gesture"] == "False" and rows[0]["loud_db_delta"] == "0"
    assert rows[1]["pause_before"] == "0.2" and rows[1]["pause_after"] == "0.3"
    assert rows[2]["pointed"] == "False" and rows[2]["looked"] == ""
    blind = read("--blind")
    assert len(blind)==len(rows) and "gesture" not in blind[0] and "kind" not in blind[0]
    assert blind[0]["video"] == "S1"
    assert all(r["human_label"] == "" for r in blind)
    assert [r["row_id"] for r in blind] == [r["row_id"] for r in rows]
    report["emphasis"][0].update(t0=.7, t1=1.)
    path.write_text(json.dumps(report))
    number = next(row for row in read() if row["kind"] == "number")
    assert (number["pause_before"], number["pause_after"]) == ("0.2", "0.3")
    del report["emphasis"], report["deictic"]
    path.write_text(json.dumps(report))
    assert read()[0]["gesture"] == "" and read()[0]["t0"] == "0"
    path.write_text(json.dumps({"id":"partial","crosscheck":{}}))
    assert subprocess.run([sys.executable,str(Path(__file__).with_name("export_checks.py")),str(path)],
                          capture_output=True).returncode != 0
print("새·옛 리포트, 숫자 쉼, 결측·0·눈가림 CSV 통과")
