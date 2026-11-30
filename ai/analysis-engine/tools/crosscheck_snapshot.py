"""숫자 대조 결과 스냅샷 (구현기록 170): 발표 건이 있는 저장 세션 전부 + 데모(녹화 8c88의 370통 → 삼백 통) → (시각, 말한 값, 짝지은 문서 값, 출처, 상태). 고치기 전후 json을 비교해 회귀 확인. 사용: .venv/bin/python tools/crosscheck_snapshot.py <출력.json>"""
import json, sys, copy
from pathlib import Path
sys.path.insert(0, '.')
from analysis import crosscheck as C
out = {}
for d in sorted(Path('data/sessions').iterdir()):
    f = d / 'report.json'
    if not f.exists(): continue
    r = json.loads(f.read_text()); pid = r.get('project_id')
    pf = Path('data/projects', f'{pid}.json')
    if not pid or not pf.exists(): continue
    p = json.loads(pf.read_text())
    res = C.check_numbers(r['transcript'], p.get('proposal_text', ''), p.get('rfp_text', ''), words=r.get('words'))
    out[d.name] = sorted((m['t'], m['said'], m['doc_value'], m['source'], m['status']) for m in (res or {}).get('mismatches', []))
# 데모
r = json.loads(Path('data/sessions/20261130-015028-8c88/report.json').read_text())
p = json.loads(Path('data/projects', r['project_id'] + '.json').read_text())
tr = copy.deepcopy(r['transcript'])
for s in tr: s['text'] = s['text'].replace('370통', '삼백 통')
res = C.check_numbers(tr, p.get('proposal_text', ''), p.get('rfp_text', ''))
out['데모'] = sorted((m['t'], m['said'], m['doc_value'], m['source'], m['status']) for m in (res or {}).get('mismatches', []))
json.dump(out, open(sys.argv[1], 'w'), ensure_ascii=False, indent=0)
print(sum(len(v) for v in out.values()), '건', '데모:', out['데모'])
