"""検証中の展開先を共有せず、照合した配布物だけを残す。"""
import hashlib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile


def interrupted(signum, _frame):
    raise SystemExit(128 + signum)


def verify(target):
    env = dict(os.environ, CARGO_TARGET_DIR=str(target),
               CARGO_BUILD_BUILD_DIR=str(target / "build"))
    child = subprocess.Popen(["cargo", "package", "--locked", "--allow-dirty"],
                             env=env, start_new_session=True)
    try:
        code = child.wait()
    except BaseException:
        if child.poll() is None:
            if os.name == "posix":
                os.killpg(child.pid, signal.SIGTERM)
            else:
                child.terminate()
            child.wait()
        raise
    if code:
        raise SystemExit(code if code > 0 else 128 - code)


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def save_pair(target, package, checksum, expected):
    saved = {}
    for path in (package, checksum):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"invalid package output path: {path}")
        if path.exists():
            previous = target / ("previous-" + path.name)
            os.link(path, previous)
            saved[path] = previous

    try:
        for path in (package, checksum):
            (target / path.name).replace(path)
        if digest(package) != expected:
            raise RuntimeError("saved package checksum mismatch")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                output.write(f"package_path={package.as_posix()}\nchecksum_path={checksum.as_posix()}\n")
    except BaseException:
        # 受け渡しに失敗した版が次回の配布対象にならないよう、直前の組を復元する。
        for path in (package, checksum):
            if path in saved:
                saved[path].replace(path)
            else:
                path.unlink(missing_ok=True)
        raise


def publish(target, package, checksum):
    source = target / "package" / package.name
    staged = target / package.name
    shutil.copyfile(source, staged)
    expected = digest(source)
    if digest(staged) != expected:
        raise RuntimeError("package checksum mismatch")
    staged_sum = target / checksum.name
    staged_sum.write_text(f"{expected}  {package.as_posix()}\n", encoding="utf-8")
    # 同一版の並行実行で別の検証結果のチェックサムを組み合わせない。
    with (package.parent / ".package-lock").open("a") as lock:
        if os.name == "posix":
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        save_pair(target, package, checksum, expected)


def main(version):
    package = Path("target/package") / f"katana-ast-lint-{version}.crate"
    checksum = package.with_suffix(".crate.sha256")
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, interrupted)
    package.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".verify-", dir=package.parent) as tmp:
        target = Path(tmp).resolve()
        verify(target)
        publish(target, package, checksum)
    print(f"Packaged {package}\nChecksum {checksum}")


if __name__ == "__main__":
    main(sys.argv[1])
