"""Resource-limited document parsing subprocess. No API server or model initialization."""
import json
import logging
import re
import resource
import sys
from pathlib import Path

from .document_limits import MAX_RESULT_BYTES, MAX_TEXT_CHARS, check_chars, check_pages
from .document_sandbox import isolate


def pdf_text(reader):
    """PDF 글자 뽑기. 띄어쓰기를 제어 문자(\\x01)로 넣은 PDF는 pypdf가 그 문자를 버려 띄어쓰기가 사라진다
    (Chrome으로 만든 PDF에서 확인, 구현기록 19). 띄어쓰기가 너무 적으면 글자 조각을 직접 모아 제어 문자를 띄어쓰기로 바꾼다.
    글을 못 뽑은 쪽은 건너뛴다 (pdf_text_pages)."""
    return pdf_text_pages(reader)[0]


def pdf_text_pages(reader):
    """pdf_text와 같고, 글을 못 뽑아 건너뛴 쪽 번호(1부터)도 같이 돌려준다 → (글, [쪽 번호]).
    한 쪽이 실패해도 나머지 쪽은 살린다 (12/3 배포: 156쪽 제안서의 83·105쪽에서 pypdf LimitReachedError
    "Reached maximum number of tokens per stream" → 예전엔 파일 전체가 400이 되어 제안서 글이 비고 질의응답이 막혔다).
    다 실패하면 빈 글 → /api/extract의 "글자를 거의 찾지 못함" 검사가 그대로 400을 준다"""
    from . import pdf_fonts
    check_pages(len(reader.pages))
    pdf_fonts.restore_korean_cmaps(reader)
    pieces, failed = [], []
    chars = 0
    for number, page in enumerate(reader.pages, start=1):
        try:
            pieces.append(pdf_fonts.extract_page_text(page))
        except Exception as e:  # pypdf는 망가진 쪽마다 여러 예외를 던진다 (한도·파싱·글꼴)
            failed.append(number)
            pieces.append("")
            # 쪽마다는 debug, 끝에 요약 한 줄만 warning (많이 실패하면 로그가 쪽 수만큼 쌓여서, #307 승민 님)
            logging.getLogger(__name__).debug("PDF %d쪽 글 뽑기 실패, 건너뜀: %s", number, type(e).__name__)
        chars += len(pieces[-1]) + 2
        check_chars(chars)
    if failed:
        logging.getLogger(__name__).warning("PDF %d쪽 중 %d쪽을 건너뜀: %s", len(reader.pages), len(failed), failed)
    return "\n\n".join(pieces).strip(), failed


PDF_SKIP_LIMIT = 0.5  # /api/extract: 글을 못 읽은 쪽이 절반을 넘으면 400 (그 아래는 그 쪽만 건너뛰고 skipped_pages로 알림)
# 10%였다가 50%로 (#307 승민 님): 백엔드는 400을 받으면 빈 글로 넣어서, 9쪽 중 1쪽만 실패해도 8쪽 글을 다 버리게 됨 → 일부라도 주는 쪽이 나음


def extract(src, name):
    from . import messages as M
    head = src.read(8)
    src.seek(0)
    if name.endswith(".doc"):
        raise ValueError("예전 워드(doc) 파일은 읽지 못함. PDF나 docx로 저장해서 올려 주세요")
    if name.endswith((".hwp", ".hwpx")):
        # 한글 파일(구현기록 189). 확장자와 속이 달라도(hwpx를 .hwp로 저장 등) 앞 바이트로 형식을 고른다 — zip이면 hwpx
        from . import hwp as H
        text = H.hwpx_text(src) if head[:2] == b"PK" else H.hwp_text(src)
        if len(text) < 20:
            raise ValueError("한글 파일에서 글자를 거의 찾지 못함 (본문이 그림이거나 비어 있음)")
        return {"text": text, "pages": None, "chars": len(text)}
    if name.endswith(".docx"):
        text = M.docx_text(src)
        if len(text) < 20:
            raise ValueError("docx에서 글자를 거의 찾지 못함 (본문이 그림이거나 비어 있음)")
        return {"text": text, "pages": None, "chars": len(text)}
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        try:
            reader = PdfReader(src)
            (text, skipped), pages = pdf_text_pages(reader), len(reader.pages)
        except Exception as e:
            raise ValueError(f"PDF를 읽지 못함: {e}")
        # 못 읽은 쪽이 많으면 반쪽짜리 글로 조용히 넘어가지 않게 예전처럼 거절 (12/3)
        if len(skipped) > PDF_SKIP_LIMIT * pages:
            raise ValueError(f"{pages}쪽 PDF 중 {len(skipped)}쪽에서 글을 읽지 못함. 원본에서 PDF를 다시 만들거나 docx로 올려 주세요")
        if len(text) < 20 * max(1, pages):
            raise ValueError(f"{pages}쪽 PDF에서 글자를 거의 찾지 못함 (스캔한 이미지 PDF일 수 있음)")
        ok = len(re.findall(r"[가-힣A-Za-z0-9.,%()\-:/·]", text)) / max(1, len(re.sub(r"\s", "", text)))
        if ok < 0.7:
            raise ValueError(f"PDF 글자가 깨져서 나옴 (정상 글자 {ok:.0%}). 글꼴 정보가 없는 PDF입니다. 원본(한글·워드)에서 PDF를 다시 만들거나 글을 복사해 붙여 넣으세요")
        # 정상 글자처럼 보여도 엉뚱한 한글 몇 개로 몰린 글(예: "한한한 연연연")은 깨진 글꼴 PDF (구현기록 106)
        bad = M.hangul_garbled(text)
        if bad:
            raise ValueError(f"PDF 글자가 엉뚱한 한글로 깨져서 나옴 (가장 많은 글자 3개가 {bad:.0%}). 글꼴 정보가 깨진 PDF입니다. 원본(한글·워드)에서 PDF를 다시 만들거나 docx로 올려 주세요")
        return {"text": text, "pages": pages, "chars": len(text), "skipped_pages": skipped}
    data = src.read(4 * MAX_TEXT_CHARS + 1)
    if len(data) > 4 * MAX_TEXT_CHARS:
        raise ValueError("문서 글자 수가 한도를 넘습니다")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp949", errors="replace")  # 한글 윈도우 텍스트 파일
    return {"text": text, "pages": None, "chars": len(text)}


def parse(kind, path):
    from . import messages as M, slide_reference
    if kind == "slides":
        if path.suffix == ".pptx":
            slides, hidden = M.visible_pptx_slides(path)
        else:
            slides, hidden = M.load_slides(path), 0
        check_chars(sum(len(row["text"]) + len(row.get("notes") or "") for row in slides))
        refs = slide_reference.pdf_references(path, len(slides)) if path.suffix == ".pdf" else []
        return slides, hidden, refs
    with path.open("rb") as stream:
        result = extract(stream, path.name.lower())
    check_chars(result["chars"])
    return result


def process(kind, path):
    from xml.etree.ElementTree import ParseError
    from zipfile import BadZipFile
    from pypdf.errors import PyPdfError

    try:
        return {"result": parse(kind, path)}
    except OSError:
        return {"status": 503, "error": "문서 임시 파일을 읽지 못했습니다"}
    except (MemoryError, RecursionError, OverflowError):
        return {"status": 400, "error": "문서 처리 자원 한도를 넘습니다"}
    except (ValueError, KeyError, RuntimeError, BadZipFile, ParseError, PyPdfError, EOFError) as exc:
        return {"status": 400, "error": f"파일을 읽지 못함: {exc}"[:300]}


def main():
    # Set limits before loading PDF, Office or native dependencies.
    kind, input_path, output_path = sys.argv[1:]
    # Our 156-page proposal can use over 40 CPU seconds on an emulated x86 worker.
    # The parent still ends all formats after 60 seconds of wall time.
    pdf_text_job = kind == "extract" and Path(input_path).suffix.lower() == ".pdf"
    cpu_seconds = 50 if pdf_text_job else 40
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_RESULT_BYTES, MAX_RESULT_BYTES))
    if sys.platform.startswith("linux"):
        memory = 1536 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    isolate(Path(input_path).resolve().parent)
    data = process(kind, Path(input_path))
    with open(output_path, "wb") as stream:
        for part in json.JSONEncoder(ensure_ascii=False).iterencode(data):
            encoded = part.encode("utf-8")
            if stream.tell() + len(encoded) > MAX_RESULT_BYTES:
                stream.seek(0)
                stream.truncate()
                stream.write(json.dumps({"status": 400, "error": "추출 결과 크기가 한도를 넘습니다"}).encode())
                break
            stream.write(encoded)


if __name__ == "__main__":
    main()
