#!/usr/bin/env python3
"""Conservative, fail-closed README scope and validation for CI and hooks."""

import os
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


README = b"README.md"
ZERO = re.compile(r"^0+$")
OID = re.compile(r"^[0-9a-f]{40,64}$")


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def changed(diff_args):
    raw = git("diff", "--raw", "-z", "--no-renames", "--no-abbrev", *diff_args)
    fields = raw.split(b"\0")
    if not raw or fields.pop() != b"" or len(fields) % 2:
        return False
    for meta, path in zip(fields[::2], fields[1::2]):
        match = re.fullmatch(rb":100644 100644 [0-9a-f]+ [0-9a-f]+ M", meta)
        if not match or path != README:
            return False
    return True


def range_docs(base, head):
    # Every newly introduced commit must itself modify README only.  Net
    # diff alone could hide a code change followed by a revert.
    git("merge-base", "--is-ancestor", base, head)
    commits = git("rev-list", "--reverse", f"{base}..{head}").decode().splitlines()
    if not commits or not changed([base, head]):
        return False
    for commit in commits:
        parents = git("rev-list", "--parents", "-n", "1", commit).decode().split()
        if len(parents) < 2 or not changed([parents[1], commit]):
            return False
    return True


def release_ref(ref):
    return ref.startswith(("refs/heads/release/", "release/", "refs/tags/"))


def readme(rev):
    return git("show", f"{rev}:README.md").decode("utf-8", errors="strict")


def validate(diff_args, rev):
    subprocess.run(["git", "diff", "--check", *diff_args], check=True)
    text = readme(rev)
    # Match the public documentation AST guard's Unicode ranges.
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]", text):
        raise ValueError("Public README must be written in English")
    if "\x00" in text or not text.strip() or re.search(r"^(<<<<<<<|=======\s*$|>>>>>>>)", text, re.M):
        raise ValueError("README contains conflict markers, NUL or empty content")
    fence = None
    visible = []
    for line in text.splitlines():
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            token, info = marker.groups()
            if fence is None:
                fence = token
                continue
            if token[0] == fence[0] and len(token) >= len(fence) and not info.strip():
                fence = None
                continue
        if fence is None:
            visible.append(line)
    if fence:
        raise ValueError("README contains an unclosed Markdown fence")
    body = "\n".join(visible)
    links = re.findall(r"\]\(([^)\s]+)(?:\s+[^)]*)?\)", body)
    links += re.findall(r'\b(?:href|src)\s*=\s*["\']([^"\']+)["\']', body)
    links += re.findall(r"^\s{0,3}\[[^\]]+\]:\s*<?([^>\s]+)", body, re.M)
    for target in links:
        target = target.strip("<>")
        parsed = urlsplit(target)
        if parsed.scheme:
            if parsed.scheme in {"http", "https"} and (not parsed.hostname or any(c.isspace() for c in target)):
                raise ValueError(f"Invalid HTTP(S) link: {target}")
            continue
        if not parsed.path or target.startswith("//"):
            continue
        path = posixpath.normpath(unquote(parsed.path))
        if path.startswith(("/", "../")) or path == "..":
            raise ValueError(f"README link escapes repository: {target}")
        if rev:
            git("cat-file", "-e", f"{rev}:{path}")
        else:
            # A staged link must resolve in the index, not untracked working files.
            if not git("ls-files", "-z", "--", path, path + "/"):
                raise ValueError(f"README local target not tracked: {target}")


def scope(mode, args):
    if mode == "staged":
        if release_ref(os.getenv("GIT_BRANCH", "")) or release_ref(git("symbolic-ref", "-q", "HEAD").decode().strip()):
            return None
        if changed(["--cached", "HEAD"]):
            return [(["--cached", "HEAD"], "")]
    elif mode == "ci":
        base, head, ref = args
        if release_ref(ref) or not all(OID.fullmatch(x) and not ZERO.fullmatch(x) for x in (base, head)):
            return None
        if range_docs(base, head):
            return [([base, head], head)]
    elif mode == "pushed":
        refs = sys.stdin.read().splitlines()
        if not refs:
            return None
        result = []
        for row in refs:
            fields = row.split()
            if len(fields) != 4:
                return None
            local_ref, local_sha, remote_ref, remote_sha = fields
            if release_ref(local_ref) or release_ref(remote_ref) or not local_ref.startswith("refs/heads/") or not remote_ref.startswith("refs/heads/"):
                return None
            if not all(OID.fullmatch(x) and not ZERO.fullmatch(x) for x in (local_sha, remote_sha)):
                return None
            if not range_docs(remote_sha, local_sha):
                return None
            result.append(([remote_sha, local_sha], local_sha))
        return result
    return None


def main():
    mode, *args = sys.argv[1:]
    if mode == "pushed":
        # Capture once: Git provides all pushed updates on stdin. Never validate
        # the current working tree on behalf of a different pushed commit.
        import io
        lines = sys.stdin.read()
        try:
            head = git("rev-parse", "HEAD").decode().strip()
            updates = 0
            deletions = 0
            for row in lines.splitlines():
                fields = row.split()
                if len(fields) != 4:
                    raise ValueError("Invalid pre-push ref update")
                local_ref, local_oid, remote_ref, remote_oid = fields
                if not all(OID.fullmatch(oid) for oid in (local_oid, remote_oid)):
                    raise ValueError("Invalid pre-push object ID")
                if local_ref == "(delete)" and ZERO.fullmatch(local_oid):
                    if not remote_ref.startswith(("refs/heads/", "refs/tags/")) or ZERO.fullmatch(remote_oid):
                        raise ValueError("Invalid remote ref deletion")
                    deletions += 1
                    continue
                updates += 1
                target = local_oid
                if local_ref.startswith("refs/tags/") and remote_ref.startswith("refs/tags/"):
                    # Signed annotated tags use a tag object OID, not the
                    # commit OID. The peeled commit still must equal HEAD.
                    target = git("rev-parse", f"{local_oid}^{{commit}}").decode().strip()
                if target != head:
                    raise ValueError("Push one checked-out commit at a time")
            if deletions and not updates:
                print("noop")
                return 0
            if git("status", "--porcelain", "--untracked-files=no").strip():
                raise ValueError("Commit tracked working-tree changes before pushing")
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        sys.stdin = io.StringIO(lines)
    try:
        checks = scope(mode, args)
    except (ValueError, OSError, subprocess.CalledProcessError):
        checks = None
    if not checks:
        print("full")
        return 0
    try:
        for diff_args, rev in checks:
            validate(diff_args, rev)
    except (ValueError, UnicodeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"README validation failed: {exc}", file=sys.stderr)
        return 1
    print("docs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
