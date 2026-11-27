"""업로드 영상의 화면 전환을 찾고 OCR과 발표 자료로 장 번호를 식별한다."""
import json
import os
import signal
import re
import subprocess
import sys
import tempfile
from difflib import SequenceMatcher
from functools import cache
from pathlib import Path

import numpy as np
from scipy import ndimage


# 픽셀 비교용 축소 영상만 10fps로 읽는다. OCR은 원본 해상도의 전환 후보에서만 한다.
WIDTH, HEIGHT = 320, 210
STEP = 5  # 0.5초마다 변화 후보 확인
MIN_CHANGE = 0.007


def caption_only(changed):
    # 하단의 좁은 한두 줄만 바뀌면 자막 교체로 본다. 본문까지 바뀐 장은 그대로 비교한다.
    rows = np.flatnonzero(changed.mean(axis=1) > 0.01)
    return (len(rows) > 0 and rows[0] >= 0.72 * len(changed)
            and rows[-1] - rows[0] < 0.16 * len(changed))


def difference(a, b):
    changed = np.max(np.abs(a - b), axis=2) > 32
    return 0.0 if caption_only(changed) else float(changed.mean())


def monitor_bounds(frame, level=170):
    """고정 카메라 영상의 밝은 가로형 화면을 찾는다. 전체 화면 캡처는 그대로 비교한다."""
    gray = frame.mean(axis=2)
    bright = ndimage.binary_fill_holes(ndimage.binary_closing(gray > level, iterations=2))
    labels, _ = ndimage.label(bright)
    candidates = []
    for label, box in enumerate(ndimage.find_objects(labels), 1):
        if box is None:
            continue
        y, x = box
        h, w = y.stop - y.start, x.stop - x.start
        area = h * w
        if (0.07 < area / gray.size < 0.78 and 1.15 < w / h < 3
                and min(x.start, y.start, WIDTH - x.stop, HEIGHT - y.stop) > 3
                and np.mean(labels[box] == label) > 0.75):
            candidates.append((area, box))
    if not candidates:
        return None
    y, x = max(candidates, key=lambda item: item[0])[1]
    # 화면 테두리와 주변 사람은 비교에서 제외한다.
    return (slice(y.start + 2, y.stop - 2), slice(x.start + 2, x.stop - 2))


def sample_layout(media, duration):
    """서로 떨어진 시점의 화면 사각형 중 위치와 크기가 일치하는 다수 후보만 채택한다."""
    frames = []
    times = np.unique(np.round(np.linspace(0, max(0.0, duration - 0.5), 7), 1))
    for t in times:
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-threads", "1", "-filter_threads", "1", "-ss", str(t), "-i", str(media), "-map", "0:v:0",
             "-frames:v", "1", "-vf", f"scale={WIDTH}:{HEIGHT}:flags=area",
             "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
            capture_output=True, timeout=30, check=True,
        )
        if len(result.stdout) == WIDTH * HEIGHT * 3:
            frame = np.frombuffer(result.stdout, np.uint8).reshape(HEIGHT, WIDTH, 3)
            frames.append(frame)
    if not frames:
        return None
    for level in (170, 190, 150):
        boxes = [monitor_bounds(frame, level) for frame in frames]
        agreed = consensus_bounds(boxes)
        if agreed:
            if level == 170:
                return agreed
            # 노출 차이로 밝은 영역이 화면 안쪽에만 잡히면 고정된 베젤 경계까지 복원한다.
            gray = np.median([frame.mean(axis=2) for frame in frames], axis=0)
            y, x = agreed
            return bezel_edges(gray, y, x), bezel_edges(gray.T, x, y)
    return None


def bezel_edges(gray, axis, cross):
    span = axis.stop - axis.start
    # 화면에 걸친 손이나 글자보다 넓은 면적에 연속된 테두리를 우선한다.
    gradient = np.abs(np.diff(gray[:, cross], axis=0))
    strength = np.median(gradient, axis=1)

    def edge(position):
        low = max(1, position - span // 4)
        high = min(len(strength), position + span // 4 + 1)
        peak = low + int(np.argmax(strength[low:high]))
        return peak + 1 if strength[peak] > 10 else position

    return slice(edge(axis.start) + 2, edge(axis.stop) - 2)


def consensus_bounds(samples):
    boxes = []
    for box in samples:
        if box is not None:
            y, x = box
            boxes.append([y.start, y.stop, x.start, x.stop])
    if not boxes:
        return None
    coords = np.array(boxes)
    tolerance = np.array([HEIGHT, HEIGHT, WIDTH, WIDTH]) * 0.04
    groups = [coords[np.all(np.abs(coords - box) <= tolerance, axis=1)] for box in coords]
    group = max(groups, key=len)
    if len(group) < len(samples) // 2 + 1:
        return None
    top, bottom, left, right = np.median(group, axis=0).astype(int)
    return slice(top, bottom), slice(left, right)


def monitor_features(frame, bounds):
    gray = frame[bounds].mean(axis=2)
    gray = ndimage.zoom(gray, (72 / gray.shape[0], 128 / gray.shape[1]), order=0)
    # 노출이 변해도 글자·도표의 국소 대비는 유지된다.
    return np.clip(ndimage.gaussian_filter(gray, 2) - gray, 0, 45), gray < 95, gray


def monitor_difference(a, b):
    def tiles(values):
        return values.reshape(6, 12, 8, 16).mean(axis=(1, 3))

    left, dark_left, gray_left = a
    right, dark_right, gray_right = b
    if caption_only(np.abs(gray_left - gray_right) > 32):
        return 0.0
    visible = tiles(dark_left | dark_right) < 0.035
    if visible.sum() < 15:
        return 0.0
    # 여러 칸이 함께 변해야 전환으로 센다. 손·몸에 가려진 칸과 큰 국소 변화는 제외한다.
    scores = np.sort(tiles(np.abs(left - right))[visible])
    # 대비가 낮은 표지의 전환도 포착한다. 노출 변화의 공통 밝기 차이는 제거한다.
    shift = tiles(gray_right - gray_left)[visible]
    layout_change = np.percentile(np.abs(shift - np.median(shift)), 75)
    return float(scores[-12:-4].mean() + min(layout_change * 0.16, 1.0))


@cache
def korean_ocr():
    from paddleocr import PaddleOCR

    return PaddleOCR(
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="korean_PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
        cpu_threads=1,
        text_det_limit_type="max",
        text_det_limit_side_len=960,
        enable_mkldnn=False,
    )


def ocr(media, t, bounds=None):
    filters = []
    if bounds is not None:
        y, x = bounds
        filters.append(f"crop=iw*{x.stop-x.start}/{WIDTH}:ih*{y.stop-y.start}/{HEIGHT}:"
                       f"iw*{x.start}/{WIDTH}:ih*{y.start}/{HEIGHT}")
    filters.append("scale=w='min(960,2*iw)':h=-2")
    frame = subprocess.run(
        ["ffmpeg", "-v", "error", "-threads", "1", "-filter_threads", "1", "-ss", str(t), "-i", str(media), "-frames:v", "1",
         "-an", "-vf", ",".join(filters), "-f", "image2pipe", "-c:v", "png", "-"],
        capture_output=True, timeout=30, check=True,
    )
    import cv2

    image = cv2.imdecode(np.frombuffer(frame.stdout, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("슬라이드 후보 프레임을 읽지 못했습니다")
    result = next(iter(korean_ocr().predict(image)))
    return re.sub(r"[^가-힣a-z0-9]", "", "".join(result["rec_texts"]).lower())


def same_text_or_build(before, after, modest_monitor_change=False):
    if min(len(before), len(after)) < 4:
        return False
    # 글머리표가 추가되면 기존 글자는 같은 순서로 남는다. 일부 OCR 흔들림을 허용한다.
    blocks = SequenceMatcher(None, before, after, autojunk=False).get_matching_blocks()
    if modest_monitor_change:
        # 저해상도 본문의 인식 오차를 허용하되, 공통 제목 하나가 짧게 겹친 경우는 제외한다.
        stable = sum(block.size for block in blocks if block.size >= 4)
        if stable >= max(16, 0.65 * max(len(before), len(after))):
            return True
    retained = sum(block.size for block in blocks) / len(before)
    return len(after) >= 0.9 * len(before) and retained >= 0.9


def text_pairs(text):
    text = re.sub(r"[^가-힣a-z0-9]", "", text.lower())
    return {text[i:i + 2] for i in range(len(text) - 1)}


def match_pages(marks, deck):
    # OCR에서 빠진 본문과 카메라에 잡힌 여분의 글자를 모두 허용한다.
    pages = [(page["n"], text_pairs(page["text"])) for page in deck]
    for mark in marks:
        observed = text_pairs(mark.pop("ocr_text", ""))
        scores = []
        for number, expected in pages:
            shared = len(observed & expected)
            if shared >= 6:
                score = shared / min(len(observed), len(expected))
                scores.append((score, number))
        scores.sort(reverse=True)
        # 공통 머리글처럼 두 장이 비슷하면 실제 장 번호를 확정하지 않는다.
        if scores and scores[0][0] >= 0.4 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.12):
            mark["page"] = scores[0][1]
    return marks


def detect(media, duration, deck=()):
    script = Path(__file__).resolve()
    python = script.parents[1] / ".venv-ocr" / "bin" / "python"
    timeout = max(60, min(600, 45 + duration))
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "slides.json"
        args = [str(python), str(script), str(media), str(duration), str(output)]
        if deck:
            args.append("--match-pages")
        run_worker(args, timeout)
        return match_pages(json.loads(output.read_text()), deck)


def run_worker(args, timeout):
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        args, stdout=subprocess.DEVNULL, stderr=errors, start_new_session=True,
    ) as process:
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # 매 프레임을 공급하는 ffmpeg까지 정리한 뒤 다른 분석에 lock을 돌려준다.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            raise ValueError(f"슬라이드 분석 시간 제한({timeout:.0f}초) 초과") from None
        if process.returncode:
            errors.seek(max(0, errors.tell() - 2048))
            details = errors.read().decode(errors="replace").strip().splitlines()
            raise ValueError(details[-1] if details else f"PaddleOCR 종료 코드 {process.returncode}")


def detect_frames(media, duration, match_deck=False):
    bounds = sample_layout(media, duration)
    compare = monitor_difference if bounds else difference
    threshold = 2.9 if bounds else MIN_CHANGE
    marks = []
    reference = reference_text = pending = None
    before_transition = None
    window = []
    pixels = WIDTH * HEIGHT * 3
    cmd = ["ffmpeg", "-v", "error", "-threads", "4", "-filter_threads", "1", "-nostdin", "-i", str(media), "-map", "0:v:0", "-an",
           "-vf", f"fps=10:start_time=0:round=up,scale={WIDTH}:{HEIGHT}:flags=area",
           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            background = None
            i = 0
            while i / 10 < duration:
                raw = process.stdout.read(pixels)
                if not raw:
                    break
                if len(raw) != pixels:
                    raise ValueError("영상 프레임 읽기 실패")
                frame = np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH, 3).astype(np.int16)
                if bounds:
                    # 카메라가 화면에서 돌아서면 고정 화면 좌표가 더 이상 유효하지 않다.
                    small = frame[::6, ::6].mean(axis=2)
                    if background is None:
                        outside = np.ones(frame.shape[:2], dtype=bool)
                        outside[bounds] = False
                        outside = outside[::6, ::6]
                        background = small[outside]
                    if np.mean(np.abs(small[outside] - background) > 32) > 0.45:
                        pending = None
                        window.clear()
                        i += 1
                        continue
                if reference is None:
                    reference_t = i / 10
                    marks.append({"n": 1, "t": 0.0})
                if bounds:
                    frame = monitor_features(frame, bounds)
                if reference is None:
                    reference = frame
                window.append((i / 10, frame))
                if i % STEP == 0:
                    changed = compare(reference, frame)
                    if changed < threshold:
                        pending = None
                    elif pending is not None and compare(pending[1], frame) < max(threshold * 0.65, changed * 0.15):
                        if reference_text is None:
                            reference_text = ocr(media, reference_t, bounds)
                            marks[-1]["ocr_text"] = reference_text
                        text = ocr(media, i / 10, bounds)
                        # 큰 화면 교체는 같은 제목을 쓰는 도표 장 사이에서도 발생한다.
                        if (not bounds and changed > 0.18) or not same_text_or_build(
                                reference_text, text, bool(bounds) and changed < 2 * threshold):
                            onset = pending[0]
                            # 잠깐 가림·초점 이동 뒤 직전 화면으로 복귀하면 그 짧은 구간을 취소한다.
                            if (bounds and before_transition is not None and len(marks) > 1
                                    and onset - marks[-1]["t"] < 1.5
                                    and compare(before_transition, frame) < threshold * 0.7):
                                marks.pop()
                                before_transition = None
                            else:
                                marks.append({"n": len(marks) + 1, "t": onset, "ocr_text": text})
                                before_transition = reference
                        reference, reference_t, reference_text = frame, i / 10, text
                        pending = None
                    else:
                        start = next(t for t, f in window if compare(reference, f) >= threshold)
                        onset = start
                        if bounds and pending is not None:
                            # 초점만 흔들리면 최초 시각을 보존한다. 연속 넘김이면 새로 도착한 장의 시각을 찾는다.
                            if compare(pending[1], frame) < threshold:
                                onset = pending[0]
                            else:
                                onset = next((t for t, f in window if compare(f, frame) < threshold * 0.65),
                                             i / 10)
                        pending = (onset, frame)
                    window.clear()
                i += 1
            if i / 10 < duration and process.wait() != 0:
                raise ValueError("영상 스트림을 읽을 수 없음")
        finally:
            # 오디오 길이에 도달했거나 OCR 오류가 나면 ffmpeg의 남은 출력을 기다리지 않는다.
            if process.poll() is None:
                process.kill()
    if match_deck and len(marks) == 1 and "ocr_text" not in marks[0]:
        marks[0]["ocr_text"] = ocr(media, reference_t, bounds)
    return marks


if __name__ == "__main__":
    media_path, seconds, result_path = sys.argv[1:4]
    Path(result_path).write_text(json.dumps(detect_frames(Path(media_path), float(seconds), "--match-pages" in sys.argv[4:])))
