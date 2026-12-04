"""The worker isolation must be exercised in a child, never in the test runner."""
import errno
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path


if sys.platform.startswith("linux"):
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as directory:
        fixtures = Path(directory)
        workspace = fixtures / "work"
        workspace.mkdir()
        (workspace / "input.txt").write_text("발표 자료")
        outside = fixtures / "unrelated.txt"
        outside.write_text("별도 파일")

        code = """
import errno
import socket
import sys
from pathlib import Path
from analysis.document_sandbox import deny_network, restrict_files

work, outside = map(Path, sys.argv[1:])
deny_network()
try:
    with socket.socket():
        raise AssertionError("The document worker opened a socket")
except OSError as error:
    assert error.errno == errno.EPERM, error
if not restrict_files(work):
    print("Linux host cannot enforce Landlock ABI 3")
    sys.exit(77)
assert (work / "input.txt").read_text() == "발표 자료"
(work / "result.json").write_text("{}")
try:
    outside.read_text()
except PermissionError:
    pass
else:
    raise AssertionError("Document worker could read a file outside its workspace")
"""
        result = subprocess.run([sys.executable, "-c", code, str(workspace), str(outside)], cwd=root)
        if result.returncode == 77 and os.environ.get("DOCUMENT_WORKER_REQUIRE_FILESYSTEM_SANDBOX") != "1":
            print("호스트의 Landlock 파일 격리 시험 건너뜀. 소켓 차단 검증 완료")
        else:
            result.check_returncode()
            print("문서 워커의 소켓 차단 및 작업 폴더 밖 파일 읽기 차단")
else:
    print("문서 워커 격리는 Linux에서 확인")
