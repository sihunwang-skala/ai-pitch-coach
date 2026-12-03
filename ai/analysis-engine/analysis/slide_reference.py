"""발표 PDF와 촬영 화면을 비교할 작은 흑백 이미지. 원본 파일은 보관하지 않는다."""
import base64
import json
import logging
import subprocess
import sys
import zlib
from pathlib import Path


SIZE = (128, 80)
MAX_PAGES = 200


def encode_image(image):
    from PIL import Image

    gray = image.convert("L").resize(SIZE, Image.Resampling.BOX)
    return base64.b64encode(zlib.compress(gray.tobytes(), level=3)).decode("ascii")


def encode_frame(frame):
    from PIL import Image

    return encode_image(Image.fromarray(frame.astype("uint8")))


def render_pdf(path):
    import pypdfium2 as pdfium

    refs = []
    with pdfium.PdfDocument(path) as pdf:
        if len(pdf) > MAX_PAGES:
            return []
        for page in pdf:
            try:
                bitmap = page.render(scale=256 / max(page.get_size()), grayscale=True)
                try:
                    refs.append(encode_image(bitmap.to_pil()))
                finally:
                    bitmap.close()
            finally:
                page.close()
    return refs


def pdf_references(path, pages):
    """원본 자료 동기화는 그림 추출 시간 초과·실패 시에도 글자로 계속한다."""
    if not 0 < pages <= MAX_PAGES:
        return []
    worker = Path(__file__).resolve()
    python = worker.parents[1] / ".venv-ocr" / "bin" / "python"
    try:
        proc = subprocess.run([str(python), str(worker), str(path)], capture_output=True,
                              check=True, timeout=10)
        refs = json.loads(proc.stdout)
        return refs if isinstance(refs, list) and len(refs) == pages else []
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logging.getLogger(__name__).warning("장표 비교 이미지 생성 실패 (%s). 본문으로 장 번호를 비교합니다.",
                                            type(exc).__name__)
        return []


if __name__ == "__main__":
    print(json.dumps(render_pdf(sys.argv[1])))
