"""같은 시각의 두 관측, 근거에 따른 시료 선택, 눈가림 배정을 확인한다."""
from context_trial import arms, select_samples, assign_sides

sentence = dict(start=2., end=5., text="시범 운영 결과를 함께 살펴보겠습니다.")
check = dict(id="M2", t=2., text="결과 확인", **{"pass": True})
report = dict(id="s", transcript=[sentence], messages={"checks":[check, dict(check, id="M3")]})
normal, key = arms(report, sentence, check)
assert not normal["messages"]["checks"]
assert key["messages"]["checks"] == [check]
assert normal["transcript"] is key["transcript"] and len(report["messages"]["checks"])==2
assert len(select_samples([report], 1, 12))==1
assert select_samples([dict(report,messages={"checks":[]})], 1, 12)==[]
assert assign_sides(20, 31).count(True)==10
assert assign_sides(20, 31)==assign_sides(20, 31)
print("같은 시료의 단일 라벨 변경·중복 제거·균형 배정 통과")
