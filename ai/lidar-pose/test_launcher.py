import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("zsh"), "the macOS launcher requires zsh")
class LauncherTests(unittest.TestCase):
    def test_running_receiver(self):
        script = Path(__file__).with_name("측정 시작.command")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy(script, root)
            for command, body in {"curl": 'cat "$RESPONSE"', "open": 'echo "$1" > "$OPENED"'}.items():
                stub = root / command
                stub.write_text("#!/bin/sh\n" + body + "\n")
                stub.chmod(0o755)
            response, opened = root / "response", root / "opened"
            env = dict(os.environ, PATH=tmp + ":" + os.environ["PATH"],
                       RESPONSE=str(response), OPENED=str(opened))
            for source, extra, reusable in [
                ("cable", {}, False), ("cable", {"receiver_run_id": ""}, False),
                ("wifi", {"receiver_run_id": "abc"}, False), ("cable", {"receiver_run_id": "abc"}, True),
            ]:
                with self.subTest(source=source, extra=extra):
                    opened.unlink(missing_ok=True)
                    response.write_text(json.dumps({"app": "record3d-torso", "source": source, **extra}))
                    result = subprocess.run(["zsh", root / script.name], env=env, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0 if reusable else 1)
                    if reusable:
                        self.assertEqual(opened.read_text().strip(), "http://127.0.0.1:8734/")
                    else:
                        self.assertIn("Ctrl+C", result.stderr)
                        self.assertFalse(opened.exists())
                    self.assertFalse((root / ".venv").exists())
