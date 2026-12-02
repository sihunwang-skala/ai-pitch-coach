"""Six evaluators, each with a voice of their own."""
from qa_lab.core.evaluators import ALL, evaluator_of, voice_of

def test_six_evaluators_with_the_chosen_voices():
    assert {e.key: e.voice for e in ALL} == {"business": "onyx", "tech": "echo", "security": "ash", "price": "coral", "people": "fable", "external": "marin"}
    assert len({e.voice for e in ALL}) == 6 and voice_of("nobody") == "onyx"

def test_who_asks_is_decided_by_the_words_of_the_question():
    for key, q in (("security", "개인정보는 어떻게 암호화하시나요?"), ("price", "총사업비는 어떤 근거로 산정하셨나요?"), ("people", "투입 인력 7명이 이탈하면 어떻게 하시나요?"),
                   ("external", "이 방식의 타당성은 무엇으로 확인되나요?"), ("tech", "장애가 나면 어떻게 복구하시나요?"), ("business", "일정이 늦어지면 어떻게 관리하시나요?")):
        assert evaluator_of(q) == key, q
    assert evaluator_of("예비 서버 전환은 담당자가 수행하나요?") == "tech"
    assert evaluator_of("어떤 방법으로 확인하시나요?") == "business"          # "방법" is not about law

def test_each_speed_is_in_the_chosen_range_and_all_differ():
    speeds = [e.speed for e in ALL]
    plain = {"tech", "price"}                                     # set by the owner after listening: tech 1.05, price 1.0
    assert {e.key: e.speed for e in ALL if e.key in plain} == {"tech": 1.05, "price": 1.0}
    assert all(1.10 <= e.speed <= 1.20 for e in ALL if e.key not in plain) and len({e.speed for e in ALL if e.key not in plain}) == 4

def test_the_audio_is_shortened_by_the_speed_and_a_failed_voice_still_fails():
    import asyncio, shutil, pytest
    from qa_lab.service.speech import stretch
    if not shutil.which("ffmpeg"): pytest.skip("ffmpeg is not installed here")
    async def tone():
        for _ in range(20): yield bytes(4800)                     # 2 s of PCM16 24 kHz
    async def broken():
        yield bytes(4800); raise RuntimeError("tts down")
    async def run():
        out = b"".join([x async for x in stretch(tone(), 1.2)])
        assert abs(len(out) / 96000 - 1 / 1.2) < 0.06 and len(out) % 2 == 0
        with pytest.raises(RuntimeError): [x async for x in stretch(broken(), 1.2)]
    asyncio.run(run())
