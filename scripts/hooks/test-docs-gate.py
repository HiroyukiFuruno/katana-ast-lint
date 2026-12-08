#!/usr/bin/env python3
"""Exercise classifier entry point against real Git histories."""

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

GATE = pathlib.Path(__file__).with_name("docs-gate.py").resolve()


class ScopeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = pathlib.Path(self.temp.name)
        self.git("init", "-q", "-b", "master")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        (self.path/"README.md").write_text("# Test\n")
        (self.path/"LICENSE").write_text("MIT\n")
        (self.path/"code.rs").write_text("fn main() {}\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.path, text=True)

    def gate(self, *args, input=None, expected=0):
        proc = subprocess.run([sys.executable, str(GATE), *args], cwd=self.path,
                              text=True, input=input, capture_output=True)
        self.assertEqual(expected, proc.returncode, proc.stderr)
        return proc.stdout.strip()

    def docs(self):
        (self.path/"README.md").write_text("# Test\n[Link](LICENSE)\n")
        self.git("add", "README.md")

    def commit(self):
        self.git("commit", "-qm", "change")
        return self.git("rev-parse", "HEAD").strip()

    def test_docs_staged_ci_pushed(self):
        self.docs()
        self.assertEqual("docs", self.gate("staged"))
        head = self.commit()
        self.assertEqual("docs", self.gate("ci", self.base, head, "docs"))
        self.assertEqual("full", self.gate("ci", self.base, head, "release/v1"))
        self.assertEqual("docs", self.gate("pushed", input=f"refs/heads/master {head} refs/heads/master {self.base}\n"))
        self.assertEqual("full", self.gate("pushed", input=""))
        self.assertEqual("full", self.gate("pushed", input=f"refs/heads/master {head} refs/heads/master {'0'*40}\n"))

    def test_mixed_rename_delete_mode(self):
        self.docs()
        (self.path/"code.rs").write_text("fn main() { }\n")
        self.git("add", "code.rs")
        self.assertEqual("full", self.gate("staged"))
        self.git("reset", "--hard", "HEAD")
        self.git("mv", "README.md", "README.en.md")
        self.assertEqual("full", self.gate("staged"))
        self.git("reset", "--hard", "HEAD")
        self.git("rm", "README.md")
        self.assertEqual("full", self.gate("staged"))
        self.git("reset", "--hard", "HEAD")
        self.git("update-index", "--chmod=+x", "README.md")
        self.assertEqual("full", self.gate("staged"))

    def test_invalid_link_and_staged_content(self):
        self.docs()
        (self.path/"README.md").write_text("# Test\n[Link](missing.md)\n")
        self.assertEqual("docs", self.gate("staged"))
        self.git("add", "README.md")
        self.gate("staged", expected=1)

    def test_net_docs_with_hidden_code_commit(self):
        (self.path/"code.rs").write_text("fn main() { }\n")
        self.git("add", "code.rs")
        self.commit()
        self.git("checkout", self.base, "--", "code.rs")
        self.docs()
        head = self.commit()
        self.assertEqual("full", self.gate("pushed", input=f"refs/heads/master {head} refs/heads/master {self.base}\n"))
        self.assertEqual("full", self.gate("ci", self.base, head, "docs"))

    def test_hook_clears_repo_local_env(self):
        hook_dir = self.path/"scripts"/"hooks"
        hook_dir.mkdir(parents=True)
        for name in ("docs-gate.py", "docs-gate-hook.sh"):
            (hook_dir/name).write_bytes(GATE.with_name(name).read_bytes())
        fake = self.path/"bin"
        fake.mkdir()
        just = fake/"just"
        just.write_text("#!/bin/bash\n[[ -z ${GIT_DIR+x} && -z ${GIT_WORK_TREE+x} ]]\n")
        just.chmod(0o755)
        env = os.environ.copy()
        env.update(GIT_DIR=str(self.path/".git"), GIT_WORK_TREE=str(self.path),
                   PATH=str(fake)+os.pathsep+env["PATH"])
        proc = subprocess.run(
            ["bash", str(hook_dir/"docs-gate-hook.sh"), "pushed"],
            cwd=self.path, env=env, input="", text=True, capture_output=True,
        )
        self.assertEqual(0, proc.returncode, proc.stderr)

    def test_non_head_rejected(self):
        self.docs()
        head = self.commit()
        self.gate("pushed", input=f"refs/heads/old {self.base} refs/heads/old {head}\n", expected=1)


if __name__ == "__main__":
    unittest.main()
