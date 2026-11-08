#!/usr/bin/env python3
"""Prepare the tested RAG changes on current v3 in a separate Git worktree.

This helper creates a reviewable, uncommitted integration. It never chooses a
side of a merge conflict, commits changes, pushes a branch, or starts cloud jobs.
"""

from __future__ import annotations

import argparse  # Parse explicit source, destination, and branch choices.
import datetime as dt  # Timestamp the local preparation record in UTC.
import json  # Write a small, reviewable record of the exact Git identities.
from pathlib import Path, PurePosixPath  # Keep local paths and Git paths distinct.
import re  # Read the narrow MD5 field used in the two DVC pointer files.
import subprocess  # Run Git with argument lists; no command text is evaluated.
import sys  # Report failures separately from successful JSON summaries.
from urllib.parse import urlsplit  # Validate the origin repository before fetching.


TESTED_SOURCE_COMMIT = "f165eece70635e26622b039aadd7a2d59bae8e46"
EXPECTED_REPOSITORY = "jussann/ac215_landmarkersai"
DEFAULT_TARGET = "origin/milestone3-stage3-v3"
DEFAULT_BRANCH = "feature/liam-m3-rag-v3-integration-20261107"
RECORD_PATH = "docs/M3_RAG_V3_INTEGRATION.json"

# These hashes identify the exact inputs used by the already verified index.
EXPECTED_POINTER_MD5 = {
    "data/datasets/prepared/lpc_permits.csv.dvc": "dd613d91b845aa4ff0f4d8b7f0f1a8d9",
    "data/datasets/rag/lpc_rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf.dvc":
        "4d59c4d4e7abad7db7d182219687c3a3",
}

# The serving increment depends on the earlier index/cloud workflow as well.
REQUIRED_SOURCE_FILES = (
    "services/rag_service/src/app.py",
    "services/rag_service/src/vector_db.py",
    "services/rag_service/src/rag_restore.py",
    "services/rag_service/src/rag_index.py",
    "services/rag_service/src/rag_cloud.py",
    "services/rag_service/Dockerfile",
    "services/rag_service/pyproject.toml",
    "services/rag_service/uv.lock",
)

# Only explicitly identified RAG scripts are carried across from the old branch.
RAG_SCRIPTS = {
    "scripts/configure_rag.sh",
    "scripts/export_rag_sources.py",
    "scripts/check_rag_serving.py",
    "scripts/rag_handoff.py",
    "scripts/rag_handoff_checks.py",
    "scripts/collect_rag_handoff.py",
    "scripts/check_rag_peer.py",
    "scripts/rag_handoff_compose.py",
    "scripts/prepare_rag_v3.py",
}
EVIDENCE_PREFIXES = (
    "docs/evidence/milestone3/rag-cloud/",
    "docs/evidence/milestone3/rag-serving/",
    "docs/evidence/milestone3/rag-handoff/",
)

# Append these exclusions without replacing any current v3 ignore rules.
GIT_IGNORE_PATTERNS = (
    "/var/",
    "/services/rag_service/chroma_db/",
    "/services/rag_service/.cache/",
    "/services/rag_service/.venv/",
    "/services/rag_service/input-datasets/*.csv",
    "/services/rag_service/input-datasets/*.pdf",
    "/services/rag_service/input-datasets/*.zip",
    "/services/rag_service/input-datasets/*.tar.gz",
    "/.cache/chroma/",
    "/secrets/",
    "/credentials/",
    "**/application_default_credentials.json",
    "/.env",
)
DOCKER_IGNORE_PATTERNS = (
    "var/",
    "services/rag_service/chroma_db/",
    "services/rag_service/.cache/",
    "services/rag_service/input-datasets/*.csv",
    "services/rag_service/input-datasets/*.pdf",
    "services/rag_service/input-datasets/*.zip",
    "services/rag_service/input-datasets/*.tar.gz",
    ".cache/chroma/",
    "secrets/",
    "credentials/",
    "**/application_default_credentials.json",
    ".env",
    "ml-workflow/config.env",
    "model-deploy/config.env",
)


class IntegrationError(RuntimeError):
    """A guard or Git operation stopped preparation without discarding work."""


class IntegrationConflict(IntegrationError):
    """The new worktree contains a failed/conflicted application to inspect."""


def git(repo: Path, *arguments: str, input_bytes: bytes | None = None,
        check: bool = True) -> subprocess.CompletedProcess[bytes]:
    """Run Git in one checkout and keep binary patches intact."""
    result = subprocess.run(
        ["git", "-C", str(repo), *arguments],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise IntegrationError(f"Git {arguments[0]} failed: {detail}")
    return result


def git_text(repo: Path, *arguments: str) -> str:
    """Read a small textual Git result without passing it through a shell."""
    return git(repo, *arguments).stdout.decode("utf-8").strip()


def null_paths(output: bytes) -> list[str]:
    """Decode Git's NUL-delimited names so spaces never split a filename."""
    return [part.decode("utf-8") for part in output.split(b"\0") if part]


def is_expected_origin(value: str) -> bool:
    """Accept this repository's ordinary HTTPS and SSH origin URL forms."""
    if value.startswith("git@github.com:"):
        repository = value[len("git@github.com:"):]
    else:
        parsed = urlsplit(value)
        if parsed.scheme not in {"https", "ssh"} or parsed.hostname != "github.com":
            return False
        repository = parsed.path.lstrip("/")
    repository = repository.rstrip("/")
    if repository.lower().endswith(".git"):
        repository = repository[:-4]
    return repository.casefold() == EXPECTED_REPOSITORY


def is_shared_branch(value: str) -> bool:
    """Recognize the common branch names that must not be used as a source checkout."""
    name = value.casefold()
    for prefix in ("refs/heads/", "refs/remotes/origin/", "origin/"):
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    return name in {"main", "master", "develop", "development", "production"} or bool(
        re.fullmatch(r"(?:milestone|ms)[-_]?\d+(?:[-_/].*)?", name)
    )


def require_source_checkout(repo: Path) -> str:
    """Require a clean personal checkout before reading its proposed changes."""
    if not repo.is_dir():
        raise IntegrationError(f"Source checkout does not exist: {repo}")
    root = Path(git_text(repo, "rev-parse", "--show-toplevel")).resolve()
    if root != repo.resolve():
        raise IntegrationError(f"Use the source checkout root for --repo: {root}")
    branch = git_text(repo, "branch", "--show-current")
    if not branch or is_shared_branch(branch):
        raise IntegrationError("Use your personal RAG branch, not a shared branch or detached HEAD.")
    status = git(repo, "status", "--porcelain=v1", "--untracked-files=all").stdout
    if status:
        raise IntegrationError(
            "The source checkout has staged, unstaged, or untracked changes. "
            "Review and commit the intended RAG changes before preparing integration; nothing was stashed."
        )
    return branch


def resolve_commit(repo: Path, reference: str) -> str:
    """Resolve a user-selected ref to an immutable commit before applying it."""
    return git_text(repo, "rev-parse", "--verify", "--end-of-options", f"{reference}^{{commit}}")


def pointer_md5(repo: Path, commit: str, path: str) -> str:
    """Read exactly one MD5 value; do not download or change a DVC dataset."""
    text = git(repo, "show", f"{commit}:{path}").stdout.decode("utf-8")
    matches = re.findall(
        r"^[ \t]*(?:-[ \t]*)?md5:[ \t]*['\"]?([0-9a-fA-F]{32})['\"]?[ \t]*$",
        text,
        flags=re.MULTILINE,
    )
    if len(matches) != 1:
        raise IntegrationError(f"Expected exactly one MD5 value in {path} at {commit}.")
    return matches[0].lower()


def allowed_rag_path(path: str) -> bool:
    """Keep model, data-runner, root README, and root Compose changes out of this patch."""
    item = PurePosixPath(path)
    return (
        path.startswith("services/rag_service/")
        or path in RAG_SCRIPTS
        or (str(item.parent) == "docs" and item.name.startswith("M3_RAG") and item.suffix == ".md")
        or path.startswith(EVIDENCE_PREFIXES)
        or path.startswith("deploy/rag-handoff/")
    )


def append_ignore_patterns(path: Path, patterns: tuple[str, ...]) -> None:
    """Append missing rules while preserving the existing bytes and line endings."""
    if path.is_symlink():
        raise IntegrationError(f"Refusing to edit an ignore file that is a symbolic link: {path}")
    original = path.read_bytes() if path.exists() else b""
    existing = {line.strip() for line in original.splitlines()}
    missing = [pattern.encode("utf-8") for pattern in patterns if pattern.encode("utf-8") not in existing]
    if not missing:
        return
    newline = b"\r\n" if b"\r\n" in original and original.count(b"\r\n") == original.count(b"\n") else b"\n"
    separator = newline if original and not original.endswith(b"\n") else b""
    addition = newline.join([b"", b"# Local RAG handoff runtime and credentials.", *missing, b""])
    path.write_bytes(original + separator + addition)


def append_handoff_readme(worktree: Path) -> bool:
    """Link the independent RAG helper without rewriting the team's existing guide."""
    guide = "docs/M3_RAG_NICK_HANDOFF.md"
    if not (worktree / guide).is_file():
        return False
    path = worktree / "README.md"
    if path.is_symlink():
        raise IntegrationError("Refusing to append to a README that is a symbolic link.")
    original = path.read_bytes() if path.exists() else b""
    if guide.encode("utf-8") in original:
        return False
    newline = b"\r\n" if b"\r\n" in original and original.count(b"\r\n") == original.count(b"\n") else b"\n"
    separator = newline if original and not original.endswith(b"\n") else b""
    section = newline.join([
        b"",
        b"## RAG handoff for endpoint integration",
        b"",
        b"See [the RAG handoff guide](docs/M3_RAG_NICK_HANDOFF.md) for the selected",
        b"snapshot, new-bucket restoration, HTTP API checks, and Nick's integration",
        b"contract. Its helpers run and verify RAG independently of the legacy",
        b"default Compose services; the existing root Compose configuration is retained.",
        b"",
    ])
    path.write_bytes(original + separator + section)
    return True


def write_record(worktree: Path, record: dict) -> None:
    """Store preparation evidence only; this record does not claim runtime success."""
    destination = worktree / RECORD_PATH
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    git(worktree, "add", "--", RECORD_PATH)


def prepare_local_integration(
    repo: Path,
    source_ref: str,
    target_ref: str,
    worktree: Path,
    branch: str,
    *,
    tested_source_commit: str = TESTED_SOURCE_COMMIT,
) -> dict:
    """Apply selected changes after production fetch, or in a disposable test repository.

    The CLI always uses the fixed tested-source commit above. The keyword exists
    so tests can exercise the actual Git workflow using their own fixture commits.
    """
    # Check the requested destination before resolving it so a dangling symlink
    # cannot redirect the new checkout into another location.
    if worktree.exists() or worktree.is_symlink():
        raise IntegrationError(f"The integration destination already exists; inspect it or choose another --worktree: {worktree}")
    repo, worktree = repo.resolve(), worktree.resolve()
    source_branch = require_source_checkout(repo)
    if is_shared_branch(source_ref):
        raise IntegrationError("The source ref names a shared branch; select your tested RAG branch.")
    if is_shared_branch(branch) or branch == source_branch:
        raise IntegrationError("Choose a new personal integration branch, not a shared or source branch.")
    git(repo, "check-ref-format", "--branch", branch)
    if worktree == repo or worktree.is_relative_to(repo):
        raise IntegrationError("Place the integration worktree beside the source checkout, not inside it.")
    if worktree.exists() or worktree.is_symlink():
        raise IntegrationError(f"The integration destination already exists; inspect it or choose another --worktree: {worktree}")
    existing_branch = git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
    if existing_branch.returncode == 0:
        raise IntegrationError(f"The integration branch already exists; inspect it or choose another --branch: {branch}")
    if existing_branch.returncode != 1:
        raise IntegrationError("Could not safely check whether the integration branch already exists.")

    source_commit = resolve_commit(repo, source_ref)
    target_commit = resolve_commit(repo, target_ref)
    tested_object = git(repo, "cat-file", "-e", f"{tested_source_commit}^{{commit}}", check=False)
    if tested_object.returncode:
        raise IntegrationError(
            "The known tested serving commit is missing from local Git history. "
            "Fetch the RAG feature branch (and complete shallow history if needed) before proceeding."
        )
    ancestry = git(repo, "merge-base", "--is-ancestor", tested_source_commit, source_commit, check=False)
    if ancestry.returncode:
        raise IntegrationError("The selected source does not include the known tested serving commit; no worktree was created.")
    for required in REQUIRED_SOURCE_FILES:
        if git(repo, "cat-file", "-e", f"{source_commit}:{required}", check=False).returncode:
            raise IntegrationError(f"The selected source is missing required serving code: {required}")

    # Validate both sides before creating a branch or modifying any checkout.
    pointer_checks = {}
    for path, expected in EXPECTED_POINTER_MD5.items():
        source_md5 = pointer_md5(repo, source_commit, path)
        target_md5 = pointer_md5(repo, target_commit, path)
        if source_md5 != expected or target_md5 != expected:
            raise IntegrationError(
                f"Source inputs changed for {path}: source={source_md5}, target={target_md5}, expected={expected}. "
                "Reconcile the selected dataset/index versions before integration; no worktree was created."
            )
        pointer_checks[path] = {"source_md5": source_md5, "target_md5": target_md5, "expected_md5": expected}

    merge_base = git_text(repo, "merge-base", source_commit, target_commit)
    base_paths = null_paths(git(repo, "ls-tree", "-r", "--name-only", "-z", merge_base).stdout)
    source_paths = null_paths(git(repo, "ls-tree", "-r", "--name-only", "-z", source_commit).stdout)
    # Include base-only names so old tracked PDFs/ZIPs can be removed by the patch.
    selected = sorted(path for path in set(base_paths + source_paths) if allowed_rag_path(path))
    if not selected:
        raise IntegrationError("No RAG paths were found in the selected history.")
    source_changes = null_paths(git(
        repo, "diff", "--name-only", "--no-renames", "-z", merge_base, source_commit, "--", *selected
    ).stdout)
    target_differences = set(null_paths(git(
        repo, "diff", "--name-only", "--no-renames", "-z", source_commit, target_commit, "--", *selected
    ).stdout))
    # Do not re-add or re-delete a file when the target already has that exact result.
    selected = [path for path in source_changes if path in target_differences]
    already_matching = [path for path in source_changes if path not in target_differences]
    if not selected:
        raise IntegrationError("The target already matches every scoped RAG change; no integration worktree is needed.")
    diff_args = ("--no-ext-diff", "--no-textconv", "--no-renames", merge_base, source_commit, "--", *selected)
    patch = git(repo, "diff", "--binary", "--full-index", *diff_args).stdout
    patch_paths = null_paths(git(repo, "diff", "--name-only", "-z", *diff_args).stdout)
    if not patch:
        raise IntegrationError("There are no scoped RAG changes to apply from the selected source.")

    # Git worktrees use a separate working directory and index for the new branch.
    git(repo, "worktree", "add", "-b", branch, str(worktree), target_commit)
    record = {
        "format_version": 1,
        "prepared_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source_ref": source_ref,
        "source_branch": source_branch,
        "source_commit": source_commit,
        "target_ref": target_ref,
        "target_commit": target_commit,
        "merge_base": merge_base,
        "tested_source_commit": tested_source_commit,
        "integration_branch": branch,
        "worktree": str(worktree),
        "scoped_patch_paths": patch_paths,
        "already_matching_target_paths": already_matching,
        "source_pointer_checks": pointer_checks,
        "shared_paths_not_imported_from_source": ["README.md", "docker-compose.yml", ".dvc/config", "modeling/", "ml-workflow/", "model-deploy/"],
        "commit_created": False,
        "push_performed": False,
        "runtime_validation": {"docker": "NOT_RUN", "gcs_restore": "NOT_RUN", "http_query": "NOT_RUN"},
    }
    application = git(worktree, "apply", "--3way", "--index", input_bytes=patch, check=False)
    conflicts = null_paths(git(worktree, "diff", "--name-only", "--diff-filter=U", "-z").stdout)
    if application.returncode or conflicts:
        record.update({
            "status": "CONFLICTS_RETAINED" if conflicts else "APPLICATION_FAILED_RETAINED",
            "conflict_paths": conflicts,
            "git_apply_exit_code": application.returncode,
            "git_apply_message": application.stderr.decode("utf-8", errors="replace").strip(),
        })
        write_record(worktree, record)
        raise IntegrationConflict(
            f"RAG patch requires review in {worktree}. Conflicts/partial changes were retained. "
            f"Read {RECORD_PATH}; do not resolve by blindly selecting ours or theirs."
        )

    # Current shared configuration is retained; only missing exclusion rules are added.
    append_ignore_patterns(worktree / ".gitignore", GIT_IGNORE_PATTERNS)
    append_ignore_patterns(worktree / ".dockerignore", DOCKER_IGNORE_PATTERNS)
    git(worktree, "add", "--", ".gitignore", ".dockerignore")
    readme_link_added = append_handoff_readme(worktree)
    if readme_link_added:
        git(worktree, "add", "--", "README.md")
    staged_paths = null_paths(git(worktree, "diff", "--cached", "--name-only", "--no-renames", "-z", target_commit).stdout)
    record.update({
        "status": "PREPARED_UNCOMMITTED",
        "applied_paths": sorted(set(staged_paths + [RECORD_PATH])),
        "readme_handoff_link_appended": readme_link_added,
        "next_step": "Review the staged patch and wire/test the RAG handoff configuration before committing this personal branch.",
    })
    write_record(worktree, record)
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Your clean personal RAG checkout.")
    parser.add_argument("--source-ref", default="HEAD", help="Committed RAG source; default: HEAD.")
    parser.add_argument("--target-ref", default=DEFAULT_TARGET, help="Fetched common v3 ref.")
    parser.add_argument("--worktree", type=Path, help="New sibling directory; it must not already exist.")
    parser.add_argument("--branch", default=DEFAULT_BRANCH, help="New personal integration branch.")
    args = parser.parse_args(argv)
    repo = args.repo.expanduser().resolve()
    worktree = (args.worktree.expanduser() if args.worktree else repo.parent / "LandmarkersAI-m3-rag-v3-integration")
    try:
        require_source_checkout(repo)
        origin = git_text(repo, "remote", "get-url", "origin")
        if not is_expected_origin(origin):
            raise IntegrationError("Origin is not the expected JussanN/ac215_LandmarkersAI GitHub repository.")
        # Refresh remote refs before resolving the destination; no working files change.
        git(repo, "fetch", "--no-tags", "origin")
        record = prepare_local_integration(repo, args.source_ref, args.target_ref, worktree, args.branch)
    except (IntegrationError, OSError, UnicodeError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": record["status"],
        "worktree": record["worktree"],
        "branch": record["integration_branch"],
        "source_commit": record["source_commit"],
        "target_commit": record["target_commit"],
        "record": str(Path(record["worktree"]) / RECORD_PATH),
        "commit_created": False,
        "push_performed": False,
        "runtime_validation": "NOT_RUN",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
