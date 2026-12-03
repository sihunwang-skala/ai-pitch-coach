"""업로드 영상의 화면 전환을 찾고 OCR과 발표 자료로 장 번호를 식별한다."""
import base64
import json
import math
import os
import signal
import re
import subprocess
import sys
import tempfile
import zlib
from collections import Counter
from difflib import SequenceMatcher
from functools import cache
from pathlib import Path
from unicodedata import normalize

import numpy as np
from scipy import ndimage

if __package__:
    from . import slide_reference
    from .media_limits import MEDIA_INPUT_OPTIONS
else:  # OCR 워커는 이 파일을 직접 실행한다.
    import slide_reference
    from media_limits import MEDIA_INPUT_OPTIONS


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
    if caption_only(changed):
        return 0.0
    # 숫자 한 자리 변경도 OCR 후보로 보낸다. 최종 전환은 안정된 프레임에서 검증한다.
    fraction = float(changed.mean())
    if 0 < fraction < MIN_CHANGE:
        tiles = changed.reshape(21, 10, 32, 10).mean(axis=(1, 3))
        if tiles.max() >= 0.12:
            return MIN_CHANGE
    return fraction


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
            ["ffmpeg", "-v", "error", *MEDIA_INPUT_OPTIONS, "-threads", "1", "-filter_threads", "1", "-ss", str(t), "-i", str(media), "-map", "0:v:0",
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
    return projected_bounds(frames)


def projected_bounds(frames):
    """명암이 섞인 투사 화면은 서로 겹치지 않는 두 표본 묶음에서 고정된 경계를 찾는다."""
    if len(frames) < 4:
        return None
    # 장표마다 다른 지도·사진·글자는 사라지고 같은 위치의 투사면은 남는다.
    composites = [np.median(group, axis=0) for group in (frames[::2], frames[1::2])]
    for level in (170, 190, 150):
        boxes = [monitor_bounds(composite, level) for composite in composites]
        if consensus_bounds(boxes) is None:
            continue
        # 각 후보는 가장자리 2px를 안으로 줄였다. 여기서는 두 표본의 전체 투사 영역을 포함한다.
        bounds = tuple(slice(min(a.start, b.start) - 2, max(a.stop, b.stop) + 2)
                       for a, b in zip(*boxes))
        gray = np.asarray(frames).mean(axis=3)
        # 카메라의 전체 노출 변화와 고정된 흰 벽·창문은 화면 변화의 근거로 쓰지 않는다.
        gray -= np.median(gray, axis=(1, 2), keepdims=True)
        lower, upper = np.percentile(gray, (15, 85), axis=0)
        changed = upper - lower > 32
        inside = changed[bounds]
        outside_rate = (changed.sum() - inside.sum()) / (changed.size - inside.size)
        if inside.mean() > max(0.1, outside_rate):
            return bounds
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


def ocr(media, t, bounds=None, *, with_lines=False):
    filters = []
    if bounds is not None:
        y, x = bounds
        filters.append(f"crop=iw*{x.stop-x.start}/{WIDTH}:ih*{y.stop-y.start}/{HEIGHT}:"
                       f"iw*{x.start}/{WIDTH}:ih*{y.start}/{HEIGHT}")
    filters.append("scale=w='min(960,2*iw)':h='min(960,2*ih)':force_original_aspect_ratio=decrease")
    frame = subprocess.run(
        ["ffmpeg", "-v", "error", *MEDIA_INPUT_OPTIONS, "-threads", "1", "-filter_threads", "1", "-ss", str(t), "-i", str(media), "-frames:v", "1",
         "-an", "-vf", ",".join(filters), "-f", "image2pipe", "-c:v", "png", "-"],
        capture_output=True, timeout=30, check=True,
    )
    import cv2

    image = cv2.imdecode(np.frombuffer(frame.stdout, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("슬라이드 후보 프레임을 읽지 못했습니다")
    result = next(iter(korean_ocr().predict(image)))
    texts = result["rec_texts"]
    compact = _compact_text("".join(texts))
    if not with_lines:
        return compact
    lines = [{"text": text, "confidence": float(score)} for text, score in zip(texts, result["rec_scores"])]
    return compact, lines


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


def _compact_text(text):
    return re.sub(r"[^가-힣a-z0-9]", "", normalize("NFC", text).lower())


def text_pairs(text):
    text = _compact_text(text)
    return {text[i:i + 2] for i in range(len(text) - 1)}


def layout_signature(frame):
    # 전체 밝기보다 글자·도형의 위치를 비교한다. 작은 격자로 저장해 장수에 따른 메모리를 제한한다.
    gray = frame.mean(axis=2)
    detail = np.abs(gray - ndimage.gaussian_filter(gray, 2))
    rows = np.array_split(detail, min(16, detail.shape[0]))
    grid = [np.mean(cell) for row in rows for cell in np.array_split(row, min(24, row.shape[1]), axis=1)]
    return np.round(grid, 1).tolist()


def chart_thumbnail(frame):
    # OCR 정보가 적은 장의 색상과 막대 끝 위치를 보존한다.
    from PIL import Image
    small = Image.fromarray(frame.astype(np.uint8)).resize((128, 80), Image.Resampling.BOX)
    return base64.b64encode(small.tobytes()).decode("ascii")


def near_identical_chart(left, right):
    if left is None or right is None:
        return False
    delta = np.max(np.abs(left - right), axis=2)
    # 전체 평균에 묻히는 막대 한 개나 숫자 하나의 변경도 국소적으로 확인한다.
    tiles = delta.reshape(20, 4, 32, 4).mean(axis=(1, 3))
    return tiles.max() < 12 and delta.mean() < 2


def bar_changed(left, right):
    # 막대 높이가 바뀌면 끝부분에 채워진 사각형이 남는다. 글자 획은 대부분 빈 칸이다.
    changed = np.max(np.abs(left - right), axis=2) > 32
    labels, _ = ndimage.label(changed)
    for label, box in enumerate(ndimage.find_objects(labels), 1):
        if box is None:
            continue
        region = labels[box] == label
        if min(region.shape) >= 2 and region.size >= 24 and region.mean() >= 0.9:
            return True
    return False


def unpack_thumbnail(packed):
    return np.frombuffer(base64.b64decode(packed), np.uint8).reshape(80, 128, 3).astype(np.int16)


def changed_numbers(before, after):
    return (re.sub(r"\d+", "#", before) == re.sub(r"\d+", "#", after)
            and re.findall(r"\d+", before) != re.findall(r"\d+", after))


def _page_grams(text):
    compact = _compact_text(text)
    return {compact[i:i + 4] for i in range(len(compact) - 3)}


def _text_scores(observed, pages, weights):
    # 반복되는 제목·바닥글은 장을 식별할 근거가 약하다. OCR에만 있는 글자도 분모에 포함한다.
    total = sum(weights.get(gram, 1.0) for gram in observed)
    scores = {}
    if total:
        for number, expected in pages.items():
            hits = [weights[gram] for gram in observed & expected if weights[gram] > 0]
            if len(hits) >= 4:
                scores[number] = sum(hits) / total
    return scores


def _visual_image(packed):
    width, height = slide_reference.SIZE
    pixels = width * height
    if not isinstance(packed, str) or len(packed) > pixels * 2:
        return None
    try:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(base64.b64decode(packed, validate=True), pixels + 1)
    except (ValueError, zlib.error):
        return None
    if not decoder.eof or len(raw) != pixels:
        return None
    return np.frombuffer(raw, dtype=np.uint8).reshape(height, width)


def _visual_features(image):
    # 작은 글자 대신 화면 배치와 넓은 명암 경계를 본다. 각각 정규화해 프로젝터 노출 차이를 줄인다.
    small = ndimage.zoom(image, (20 / image.shape[0], 32 / image.shape[1]), order=1)
    shade = small - small.mean()
    detail = small - ndimage.gaussian_filter(small, 1.7)
    return np.r_[shade.ravel() / max(1.0, np.linalg.norm(shade)),
                 detail.ravel() / max(1.0, np.linalg.norm(detail))]


def _visual_scores(sample, numbers, references):
    image = _visual_image(sample)
    if image is None or image.std() < 3:
        return {}
    smooth = ndimage.gaussian_filter(image.astype(np.float32), 1.5)
    height, width = image.shape
    # 실제 화면의 베젤·레터박스를 포함할 수 있다. 여러 안쪽 영역과 원본 PDF 전체를 비교한다.
    variants = []
    for x in (0, 7, 14):
        for y in (0, 4, 8):
            for dx in ((-3, 0, 3) if x else (0,)):
                for dy in ((-2, 0, 2) if y else (0,)):
                    crop = smooth[y + dy:height - y + dy, x + dx:width - x + dx]
                    variants.append(_visual_features(crop))
    scores = np.einsum("vf,pf->vp", variants, references).max(axis=0) / 2
    return dict(zip(numbers, scores))


def _winner(scores, minimum, margin):
    ranked = sorted(scores, key=scores.get, reverse=True)
    if not ranked or scores[ranked[0]] < minimum:
        return None
    if len(ranked) > 1 and scores[ranked[0]] - scores[ranked[1]] < margin:
        return None
    return ranked[0]


def _identify_page(text, visual):
    # 두 근거가 명시적으로 충돌하면 재방문 추정으로도 장 번호를 복구하지 않는다.
    text_page = _winner(text, 0.28, 0.075)
    if not visual:
        return text_page, False
    visual_page = _winner(visual, 0.68, 0.075)
    if visual_page is not None:
        if text_page not in (None, visual_page):
            return None, True
        return visual_page, False
    # 같은 도면에 표제만 다른 경우에는 배치가 일치하는 후보 사이에서만 글자를 판별한다.
    best = max(visual.values())
    if best >= 0.68:
        nearby = {n: text.get(n, 0.0) for n, score in visual.items() if best - score < 0.075}
        if text_page is not None and text_page not in nearby and text[text_page] - max(nearby.values()) >= 0.28:
            return None, True
        return _winner(nearby, 0.20, 0.075), False
    return text_page, False


def match_pages(marks, deck):
    pages = {page["n"]: _page_grams(page["text"]) for page in deck}
    counts = Counter(gram for page in pages.values() for gram in page)
    weights = {gram: math.log2((len(pages) + 1) / (count + 1)) if len(pages) > 1 else 1.0
               for gram, count in counts.items()}
    reference_features = {}
    for page in deck:
        image = _visual_image(page.get("visual_ref"))
        if image is not None:
            smooth = ndimage.gaussian_filter(image.astype(np.float32), 1.5)
            reference_features[page["n"]] = _visual_features(smooth)
    references = np.array(list(reference_features.values()))
    texts = [mark.pop("ocr_text", "") for mark in marks]
    conflicts = set()
    for i, (mark, text) in enumerate(zip(marks, texts)):
        sample = mark.pop("visual_sample", None)
        visual = (_visual_scores(sample, reference_features, references)
                  if pages and len(reference_features) == len(pages) else {})
        page, conflict = _identify_page(_text_scores(_page_grams(text), pages, weights), visual)
        if conflict:
            conflicts.add(i)
        if page is not None:
            mark["page"] = page
    group_visits(marks, [text_pairs(text) for text in texts], texts, conflicts)
    return marks


def group_visits(marks, readings, texts, conflicts=()):
    # 자료에서 확인된 장 번호를 우선한다. 자료가 없으면 화면 배치와 본문이 함께 맞아야 합친다.
    thumbnails = []
    layouts = []
    for i, mark in enumerate(marks):
        packed = mark.pop("chart_thumbnail", None)
        thumbnails.append(unpack_thumbnail(packed) if packed else None)
        values = np.asarray(mark.pop("layout", []), dtype=float)
        if values.size:
            values -= values.mean()
        norm = np.linalg.norm(values)
        # 충돌한 장을 다른 방문에 합치거나 다음 방문의 대조 근거로 쓰지 않는다.
        layouts.append(values / norm if norm and i not in conflicts else None)
    groups = {}
    for i in sorted(range(len(marks)), key=lambda i: marks[i].get("page") is None):
        page = marks[i].get("page")
        if page is not None:
            key = ("page", page)
        else:
            candidates = []
            for group, members in groups.items():
                best = 0.0
                for j in members:
                    if layouts[i] is None or layouts[j] is None:
                        continue
                    visual = float(layouts[i] @ layouts[j])
                    if changed_numbers(texts[i], texts[j]):
                        continue
                    if thumbnails[i] is not None and thumbnails[j] is not None:
                        if bar_changed(thumbnails[i], thumbnails[j]):
                            continue
                        if max(len(readings[i]), len(readings[j])) <= 12 and visual >= 0.95 and near_identical_chart(thumbnails[i], thumbnails[j]):
                            best = max(best, visual)
                        if max(len(readings[i]), len(readings[j])) <= 12:
                            continue
                    overlap = len(readings[i] & readings[j])
                    text = 2 * overlap / max(1, len(readings[i]) + len(readings[j]))
                    if visual >= 0.75 and text >= 0.5 and overlap >= 6:
                        best = max(best, (visual + text) / 2)
                if best:
                    candidates.append((best, group))
            candidates.sort(reverse=True)
            key = ("observed", i)
            if candidates and (len(candidates) == 1 or candidates[0][0] - candidates[1][0] >= 0.08):
                key = candidates[0][1]
        groups.setdefault(key, []).append(i)
    for slide_id, (key, members) in enumerate(sorted(groups.items(), key=lambda item: min(item[1])), 1):
        for i in members:
            marks[i]["slide_id"] = slide_id
            if key[0] == "page":
                marks[i]["page"] = key[1]


def detect(media, duration, deck=(), *, retain_ocr=False):
    script = Path(__file__).resolve()
    python = script.parents[1] / ".venv-ocr" / "bin" / "python"
    timeout = max(60, min(600, 45 + duration))
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "slides.json"
        args = [str(python), str(script), str(media), str(duration), str(output)]
        if deck:
            args.append("--match-pages")
            if any(page.get("visual_ref") for page in deck):
                args.append("--visual-pages")
            if retain_ocr:
                args.append("--retain-ocr")
        run_worker(args, timeout)
        return match_pages(json.loads(output.read_text()), deck)


def reread_number_frames(media, duration, times):
    """[J1] 재확인할 구간 시각만 전달한다. OCR 작업이 실패해도 기존 프레임 근거는 남는다."""
    script = Path(__file__).resolve()
    python = script.parents[1] / ".venv-ocr" / "bin" / "python"
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "readings.json"
        try:
            run_worker([str(python), str(script), str(media), str(duration), str(output),
                        "--read-times", *map(str, times)], timeout=20)
            readings = json.loads(output.read_text())
        except (OSError, ValueError, subprocess.SubprocessError):
            return {}
    return {reading["t"]: reading for reading in readings}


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


def detect_frames(media, duration, match_deck=False, *, retain_ocr=False, visual_pages=False):
    bounds = sample_layout(media, duration)

    # [J1] 기존 전환 판정에 쓰는 OCR을 재사용한다. 원문 줄과 인식값은 장별 숫자 대조에만 전달한다.
    def read(t):
        if not retain_ocr:
            return {"ocr_text": ocr(media, t, bounds)}
        text, lines = ocr(media, t, bounds, with_lines=True)
        return {"ocr_text": text, "screen_ocr": {"t": t, "lines": lines}}

    compare = monitor_difference if bounds else difference
    threshold = 2.9 if bounds else MIN_CHANGE
    marks = []
    reference = reference_text = pending = None
    before_transition = None
    change_start = None  # 첫 화면 이탈 시각. 최종 도착 시각(pending)과 별도로 추적한다.
    browsing = False
    away_start = None
    window = []
    pixels = WIDTH * HEIGHT * 3
    cmd = ["ffmpeg", "-v", "error", *MEDIA_INPUT_OPTIONS, "-threads", "4", "-filter_threads", "1", "-nostdin", "-i", str(media), "-map", "0:v:0", "-an",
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
                        if away_start is None:
                            away_start = i / 10
                        pending = None
                        window.clear()
                        i += 1
                        continue
                    away_start = None
                if reference is None:
                    reference_t = i / 10
                    marks.append({"n": 1, "t": 0.0})
                if bounds:
                    raw_slide = frame[bounds]
                    frame = monitor_features(frame, bounds)
                else:
                    raw_slide = frame
                if reference is None:
                    reference = frame
                    marks[-1]["layout"] = layout_signature(raw_slide)
                    reference_thumbnail = chart_thumbnail(raw_slide)
                    if visual_pages:
                        marks[-1]["visual_sample"] = slide_reference.encode_frame(raw_slide)
                window.append((i / 10, frame))
                if i % STEP == 0:
                    changed = compare(reference, frame)
                    if changed < threshold:
                        # 원래 화면으로 복귀하면 손 가림과 초점 변화도 함께 기각한다.
                        change_start = None
                        browsing = False
                        pending = None
                    elif pending is not None and compare(pending[1], frame) < max(threshold * 0.65, changed * 0.15):
                        if reference_text is None:
                            marks[-1].update(read(reference_t))
                            reference_text = marks[-1]["ocr_text"]
                            if not bounds or len(text_pairs(reference_text)) <= 12:
                                marks[-1]["chart_thumbnail"] = reference_thumbnail
                        reading = read(i / 10)
                        text = reading["ocr_text"]
                        # 큰 화면 교체는 같은 제목을 쓰는 도표 장 사이에서도 발생한다.
                        thumbnail = chart_thumbnail(raw_slide)
                        bar_change = not bounds and bar_changed(unpack_thumbnail(reference_thumbnail), unpack_thumbnail(thumbnail))
                        sparse = max(len(text_pairs(reference_text)), len(text_pairs(text))) <= 12
                        numeric_change = changed_numbers(reference_text, text)
                        local_only = not bounds and changed == MIN_CHANGE
                        # 작은 영역만 달라진 후보는 숫자 교체를 읽었을 때만 채택한다.
                        transition = numeric_change or bar_change or (not local_only and (
                            (sparse and reference_text == text) or (not bounds and changed > 0.18) or not same_text_or_build(
                                reference_text, text, bool(bounds) and changed < 2 * threshold)))
                        if transition:
                            onset = pending[0]
                            # 잠깐 가림·초점 이동 뒤 직전 화면으로 복귀하면 그 짧은 구간을 취소한다.
                            if (bounds and before_transition is not None and len(marks) > 1
                                    and onset - marks[-1]["t"] < 1.5
                                    and compare(before_transition, frame) < threshold * 0.7):
                                marks.pop()
                                marks[-1].pop("end", None)
                                before_transition = None
                            else:
                                if browsing and change_start is not None and change_start < onset:
                                    marks[-1]["end"] = change_start
                                marks.append({"n": len(marks) + 1, "t": onset, **reading, "layout": layout_signature(raw_slide)})
                                if visual_pages:
                                    marks[-1]["visual_sample"] = slide_reference.encode_frame(raw_slide)
                                if not bounds or len(text_pairs(text)) <= 12:
                                    marks[-1]["chart_thumbnail"] = thumbnail
                                before_transition = reference
                        change_start = None
                        browsing = False
                        reference_thumbnail = thumbnail
                        reference, reference_t, reference_text = frame, i / 10, text
                        pending = None
                    else:
                        start = next(t for t, f in window if compare(reference, f) >= threshold)
                        onset = start
                        if change_start is None:
                            change_start = start
                        if pending is not None:
                            # 초점만 흔들리면 최초 시각을 보존한다. 연속 넘김이면 새로 도착한 장의 시각을 찾는다.
                            if compare(pending[1], frame) < threshold:
                                if bounds or browsing:
                                    onset = pending[0]
                            else:
                                browsing = True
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
    # EOF까지 정상 발표 화면이 돌아오지 않은 경우에만 마지막 장을 조기에 닫는다.
    sustained_loss = away_start is not None and i / 10 - away_start >= 1.0
    if marks and (sustained_loss or browsing):
        end = change_start if change_start is not None else away_start
        if end is not None and end > marks[-1]["t"]:
            marks[-1]["end"] = end
    if match_deck and len(marks) == 1 and "ocr_text" not in marks[0]:
        marks[0].update(read(reference_t))
    return marks


if __name__ == "__main__":
    media_path, seconds, result_path = sys.argv[1:4]
    media, duration = Path(media_path), float(seconds)
    flags = sys.argv[4:]
    if flags and flags[0] == "--read-times":
        bounds = sample_layout(media, duration)
        readings = [{"t": t, "lines": ocr(media, t, bounds, with_lines=True)[1]} for t in map(float, flags[1:])]
    else:
        readings = detect_frames(media, duration, "--match-pages" in flags, retain_ocr="--retain-ocr" in flags,
                                 visual_pages="--visual-pages" in flags)
    Path(result_path).write_text(json.dumps(readings))
