"""実際の Cargo パッケージを使って成果物とビルド先の分離を確認する。"""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().with_name("package-crate.sh")
NAME = "katana-ast-lint-0.1.0"


class PackageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.package = self.root / "target/package"
        self.package.mkdir(parents=True)
        self.crate = self.package / (NAME + ".crate")
        self.crate.write_bytes(b"old")
        self.output = self.root / "outputs"
        self.output.touch()
        self.dev = self.root / "development"
        self.dev.mkdir()
        (self.dev / "keep").write_text("sentinel")
        self.env = dict(os.environ, GITHUB_OUTPUT=str(self.output), CARGO_NET_OFFLINE="true",
                        CARGO_TARGET_DIR=str(self.dev), CARGO_BUILD_BUILD_DIR=str(self.dev))
        (self.root / "Cargo.toml").write_text(
            '[package]\nname = "katana-ast-lint"\nversion = "0.1.0"\nedition = "2024"\n'
            'include = ["src/**", "build.rs"]\n')
        (self.root / "src").mkdir()
        self.source = self.root / "src/lib.rs"
        self.source.write_text("pub const N: u8 = 1;")
        subprocess.run(["cargo", "generate-lockfile"], cwd=self.root,
                       env=dict(self.env, CARGO_CACHE_RUSTC_INFO="0"), check=True)

    def run_package(self):
        return subprocess.run([SCRIPT, "0.1.0"], cwd=self.root, env=self.env, capture_output=True)

    def tearDown(self):
        self.assertEqual(list(self.dev.iterdir()), [self.dev / "keep"])
        self.assertEqual((self.dev / "keep").read_text(), "sentinel")
        self.assertFalse((self.package / NAME).exists())
        self.assertEqual(list(self.package.glob(".verify-*")), [])

    def test_repeat(self):
        for n in [2, 3]:
            self.output.write_text("")
            self.source.write_text(f"pub const N: u8 = {n};")
            result = self.run_package()
            self.assertEqual(result.returncode, 0, result.stderr)
            paths = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
            self.assertEqual(self.root / paths["package_path"], self.crate)
            self.assertNotEqual(self.crate.read_bytes(), b"old")
            digest = hashlib.sha256(self.crate.read_bytes()).hexdigest()
            self.assertEqual((self.root / paths["checksum_path"]).read_text(),
                             f"{digest}  {paths['package_path']}\n")

    def test_failed_verification(self):
        self.source.write_text("compile_error!(\"verification failed\");")
        result = self.run_package()
        self.assertIn(b"verification failed", result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_text(), "")
        self.assertEqual(self.crate.read_bytes(), b"old")

    def test_failed_save(self):
        self.crate.with_suffix(".crate.sha256").mkdir()
        self.assertNotEqual(self.run_package().returncode, 0)
        self.assertEqual(self.output.read_text(), "")
        self.assertEqual(self.crate.read_bytes(), b"old")

    def test_failed_output_preserves_last_verified_pair(self):
        checksum = self.crate.with_suffix(".crate.sha256")
        checksum.write_bytes(b"previous")
        self.env["GITHUB_OUTPUT"] = str(self.package)
        self.assertNotEqual(self.run_package().returncode, 0)
        self.assertEqual(self.crate.read_bytes(), b"old")
        self.assertEqual(checksum.read_bytes(), b"previous")

    def test_interrupt(self):
        marker = self.root / "ready"
        self.env["MARKER"] = str(marker)
        (self.root / "build.rs").write_text(
            'fn main(){ std::fs::write(std::env::var("MARKER").unwrap(),"").unwrap();'
            'std::thread::sleep(std::time::Duration::from_secs(60)); }')
        with subprocess.Popen([SCRIPT, "0.1.0"], cwd=self.root, env=self.env) as child:
            try:
                deadline = time.monotonic() + 30
                while not marker.exists() and child.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(marker.exists())
            finally:
                child.terminate()
                self.assertNotEqual(child.wait(timeout=10), 0)
        self.assertEqual(self.output.read_text(), "")
        self.assertEqual(self.crate.read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
