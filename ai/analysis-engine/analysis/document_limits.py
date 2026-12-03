"""Budgets for the parts of an uploaded document we actually open."""
from zipfile import ZipFile

MAX_ENTRIES = 12_000
MAX_PAGES = 1_000
MAX_XML_BYTES = 50 * 1024 * 1024
MAX_ARCHIVE_BYTES = 96 * 1024 * 1024
MAX_TEXT_CHARS = 4_000_000
MAX_RESULT_BYTES = 24 * 1024 * 1024


class DocumentArchive(ZipFile):
    def __init__(self, source):
        super().__init__(source)
        if len(self.infolist()) > MAX_ENTRIES:
            self.close()
            raise ValueError("문서 압축 항목 수가 너무 많습니다")
        self.remaining = MAX_ARCHIVE_BYTES

    def read(self, name, pwd=None):
        info = self.getinfo(name) if isinstance(name, str) else name
        limit = min(self.remaining, MAX_XML_BYTES)
        if info.file_size > limit:
            raise ValueError("문서 압축 해제량이 한도를 넘습니다")
        with self.open(info, pwd=pwd) as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError("문서 압축 해제량이 한도를 넘습니다")
        self.remaining -= len(data)
        return data


def check_pages(count):
    if count > MAX_PAGES:
        raise ValueError(f"문서는 {MAX_PAGES}쪽까지 처리할 수 있습니다")


def check_chars(count):
    if count > MAX_TEXT_CHARS:
        raise ValueError("문서에서 추출한 글자 수가 한도를 넘습니다")
