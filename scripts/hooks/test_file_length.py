"""作業ツリーに隠れた超過とPR差分を実際のGitで検査する。"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GUARD = Path(__file__).with_name("file_length.py").resolve()


class FileLengthTest(unittest.TestCase):
    def test_index_and_pr(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def git(*args):
                subprocess.run(["git", *args], cwd=root, check=True)

            def check(*args):
                return subprocess.run([sys.executable, str(GUARD), *args], cwd=root,
                                      capture_output=True, text=True)

            git("init", "-q")
            git("config", "core.autocrlf", "false")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "commit.gpgsign", "false")
            git("config", "core.hooksPath", ".unused")
            (root / "legacy.rs").write_text("x\n" * 201)
            git("add", ".")
            git("commit", "-qm", "base")
            paths = ["just/crate.just", "Justfile", "tests/new file.rs", "scripts/x.py", "src/part.inc", "test.sh",
                     ".githooks/pre-commit", "scripts/openspec"]
            for name in paths:
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b"x\r\n" * 200)
            git("add", ".")
            self.assertEqual(check("--staged").returncode, 0)
            for name in paths:
                (root / name).write_bytes(b"x\n" * 200 + b"x")
            git("add", ".")
            (root / paths[0]).write_text("short\n")
            staged = check("--staged")
            self.assertIn("legacy.rs: 201 lines", check("--all").stderr)
            self.assertNotIn(paths[0], check("--worktree").stderr)
            git("commit", "-qm", "candidate")
            for result in (staged, check("--base", "HEAD^")):
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertNotIn("legacy.rs", result.stderr)
                for name in paths:
                    self.assertIn(f"{name}: 201 lines", result.stderr)


if __name__ == "__main__":
    unittest.main()
