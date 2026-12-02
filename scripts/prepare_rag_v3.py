#!/usr/bin/env python3
# The following notes describe the literal in order and preserve the exact text passed to its reader.
# Literal line 1. Open the module description explaining why an isolated worktree is used.
# Literal line 3. Describe the uncommitted integration that a reviewer will see.
# Literal line 4. Identify which conflict resolution, publishing and cloud operations remain with the operator.
# Literal line 5. Finish the module description before importing helpers.
"""Prepare the tested RAG changes on current v3 in a separate Git worktree.

This helper creates a reviewable, uncommitted integration. It never chooses a
side of a merge conflict, commits changes, pushes a branch, or starts cloud jobs.
"""

# Use annotations from __future__.
from __future__ import annotations

import argparse  # Parse explicit source, destination, and branch choices.
import datetime as dt  # Timestamp the local preparation record in UTC.
import json  # Write a small, reviewable record of the exact Git identities.
from pathlib import Path, PurePosixPath  # Keep local paths and Git paths distinct.
import re  # Read the narrow MD5 field used in the two DVC pointer files.
import subprocess  # Run Git with argument lists; no command text is evaluated.
import sys  # Report failures separately from successful JSON summaries.
from urllib.parse import urlsplit  # Validate the origin repository before fetching.


# Pin the known serving commit that an integration source must contain.
TESTED_SOURCE_COMMIT = "f165eece70635e26622b039aadd7a2d59bae8e46"
# Require the expected repository identity before any fetch.
EXPECTED_REPOSITORY = "jussann/ac215_landmarkersai"
# Default to the shared Milestone 3 target ref.
DEFAULT_TARGET = "origin/milestone3-stage3-v3"
# Suggest a separate integration branch name for local preparation.
DEFAULT_BRANCH = "feature/liam-m3-rag-v3-integration-20261107"
# Choose a reviewable tracked location for the integration receipt.
RECORD_PATH = "docs/M3_RAG_V3_INTEGRATION.json"

# These hashes identify the exact inputs used by the already verified index.
# Validate the DVC pointers before moving code onto another branch.
EXPECTED_POINTER_MD5 = {
    # Check that the permit CSV still points to the dataset used for the measured index.
    "data/datasets/prepared/lpc_permits.csv.dvc": "dd613d91b845aa4ff0f4d8b7f0f1a8d9",
    # Check that the Title 63 rules PDF still identifies the expected source document.
    "data/datasets/rag/lpc_rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf.dvc":
    # Compare the pointer’s MD5 with the expected PDF identity.
    "4d59c4d4e7abad7db7d182219687c3a3",
    # Close the permitted set of dataset pointer checks.
}

# The serving increment depends on the earlier index/cloud workflow as well.
# Require the earlier serving, restoration and build inputs on the source branch.
REQUIRED_SOURCE_FILES = (
    # Carry over the HTTP handler for retrieval and generation.
    "services/rag_service/src/app.py",
    # Include the database access used to retrieve the selected documents.
    "services/rag_service/src/vector_db.py",
    # Include the CLI that restores a versioned snapshot for a consumer.
    "services/rag_service/src/rag_restore.py",
    # Include the index builder and verifier.
    "services/rag_service/src/rag_index.py",
    # Include the cloud storage integration used during publication and restoration.
    "services/rag_service/src/rag_cloud.py",
    # Include the container build instructions.
    "services/rag_service/Dockerfile",
    # Include the project’s declared dependencies.
    "services/rag_service/pyproject.toml",
    # Require the corresponding uv lock to reproduce the service environment.
    "services/rag_service/uv.lock",
    # Finish constructing REQUIRED_SOURCE_FILES.
)

# Only explicitly identified RAG scripts are carried across from the old branch.
# Restrict selection to the named RAG operations in the source branch.
RAG_SCRIPTS = {
    # Allow the helper that prepares local RAG configuration.
    "scripts/configure_rag.sh",
    # Allow the helper that exports the selected source metadata.
    "scripts/export_rag_sources.py",
    # Allow the API checker that measures local serving.
    "scripts/check_rag_serving.py",
    # Allow the handoff state and lifecycle command.
    "scripts/rag_handoff.py",
    # Allow the companion checks for that handoff.
    "scripts/rag_handoff_checks.py",
    # Allow the evidence-export helper.
    "scripts/collect_rag_handoff.py",
    # Allow the peer probe that runs inside the caller container.
    "scripts/check_rag_peer.py",
    # Allow the Compose adapter that reuses a restored index.
    "scripts/rag_handoff_compose.py",
    # Include the integration helper itself when carrying over the increment.
    "scripts/prepare_rag_v3.py",
    # Finish this explicit list of allowed helper scripts.
}
# Select only the recorded RAG evidence directories.
EVIDENCE_PREFIXES = (
    # Carry over cloud artifact receipts.
    "docs/evidence/milestone3/rag-cloud/",
    # Carry over local serving checks.
    "docs/evidence/milestone3/rag-serving/",
    # Carry over the component handoff evidence.
    "docs/evidence/milestone3/rag-handoff/",
    # Finish constructing EVIDENCE_PREFIXES.
)

# Append these exclusions without replacing any current v3 ignore rules.
# For GIT_IGNORE_PATTERNS, group '/var/', …, '/services/rag_service/.cache/', '/services/rag_service/.venv/'.
GIT_IGNORE_PATTERNS = (
    # Exclude checkout-specific state and receipts from Git commits.
    "/var/",
    # Exclude generated vector-store files from Git commits.
    "/services/rag_service/chroma_db/",
    # Exclude service-local embedding caches from Git commits.
    "/services/rag_service/.cache/",
    # Exclude machine-specific Python packages from Git commits.
    "/services/rag_service/.venv/",
    # Exclude locally downloaded CSV source files from Git commits.
    "/services/rag_service/input-datasets/*.csv",
    # Exclude locally downloaded PDF source files from Git commits.
    "/services/rag_service/input-datasets/*.pdf",
    # Exclude locally downloaded ZIP source files from Git commits.
    "/services/rag_service/input-datasets/*.zip",
    # Exclude locally downloaded TAR.GZ source files from Git commits.
    "/services/rag_service/input-datasets/*.tar.gz",
    # Exclude cached Chroma model downloads from Git commits.
    "/.cache/chroma/",
    # Exclude locally supplied secret files from Git commits.
    "/secrets/",
    # Exclude local credential files from Git commits.
    "/credentials/",
    # Exclude Google application credential documents from Git commits.
    "**/application_default_credentials.json",
    # Exclude machine-specific environment values from Git commits.
    "/.env",
    # Finish constructing GIT_IGNORE_PATTERNS.
)
# For DOCKER_IGNORE_PATTERNS, group 'var/', 'services/rag_service/chroma_db/', 'services/rag_service/.cache/', 'services/rag_service/input-….  # noqa: E501
DOCKER_IGNORE_PATTERNS = (
    # Exclude checkout-specific state and receipts from the Docker build context.
    "var/",
    # Exclude generated vector-store files from the Docker build context.
    "services/rag_service/chroma_db/",
    # Exclude service-local embedding caches from the Docker build context.
    "services/rag_service/.cache/",
    # Exclude locally downloaded CSV source files from the Docker build context.
    "services/rag_service/input-datasets/*.csv",
    # Exclude locally downloaded PDF source files from the Docker build context.
    "services/rag_service/input-datasets/*.pdf",
    # Exclude locally downloaded ZIP source files from the Docker build context.
    "services/rag_service/input-datasets/*.zip",
    # Exclude locally downloaded TAR.GZ source files from the Docker build context.
    "services/rag_service/input-datasets/*.tar.gz",
    # Exclude cached Chroma model downloads from the Docker build context.
    ".cache/chroma/",
    # Exclude locally supplied secret files from the Docker build context.
    "secrets/",
    # Exclude local credential files from the Docker build context.
    "credentials/",
    # Exclude Google application credential documents from the Docker build context.
    "**/application_default_credentials.json",
    # Exclude machine-specific environment values from the Docker build context.
    ".env",
    # Exclude model workflow environment values from the Docker build context.
    "ml-workflow/config.env",
    # Exclude deployment environment values from the Docker build context.
    "model-deploy/config.env",
    # Finish constructing DOCKER_IGNORE_PATTERNS.
)


# A guard or Git operation stopped preparation without discarding work.
class IntegrationError(RuntimeError):
    # Describe the scope of this component: A guard or Git operation stopped preparation without discarding work.
    """A guard or Git operation stopped preparation without discarding work."""


# The new worktree contains a failed/conflicted application to inspect.
class IntegrationConflict(IntegrationError):
    # Describe the scope of this component: The new worktree contains a failed/conflicted application to inspect.
    """The new worktree contains a failed/conflicted application to inspect."""


# Run Git in one checkout and keep binary patches intact.
def git(
    repo: Path,
    *arguments: str,
    input_bytes: bytes | None = None,
    # Accept check for this step’s caller.
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    # Describe the scope of this component: Run Git in one checkout and keep binary patches intact.
    """Run Git in one checkout and keep binary patches intact."""
    # For result, run the selected external program and capture its completion status.
    result = subprocess.run(
        # Supply ["git", "-C", str(repo), *arguments] when constructing result.
        ["git", "-C", str(repo), *arguments],
        # Supply input=input_bytes when constructing result.
        input=input_bytes,
        # Supply stdout=subprocess.PIPE when constructing result.
        stdout=subprocess.PIPE,
        # Supply stderr=subprocess.PIPE when constructing result.
        stderr=subprocess.PIPE,
        # Supply check=False when constructing result.
        check=False,
        # Finish constructing result.
    )
    # Select this path when check and result.returncode.
    if check and result.returncode:
        # For detail, call result.stderr.decode('utf-8', errors='replace').strip to complete this step.
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        # Stop this operation and report Git.
        raise IntegrationError(f"Git {arguments[0]} failed: {detail}")
    # Return the result of result.
    return result


# Read a small textual Git result without passing it through a shell.
def git_text(repo: Path, *arguments: str) -> str:
    # Describe the scope of this component: Read a small textual Git result without passing it through a shell.
    """Read a small textual Git result without passing it through a shell."""
    # Return the result of git(repo, *arguments).stdout.decode('utf-8').strip().
    return git(repo, *arguments).stdout.decode("utf-8").strip()


# Decode Git's NUL-delimited names so spaces never split a filename.
def null_paths(output: bytes) -> list[str]:
    # Describe the scope of this component: Decode Git's NUL-delimited names so spaces never split a filename.
    """Decode Git's NUL-delimited names so spaces never split a filename."""
    # Return the result of [part.decode('utf-8') for part in output.split(b'\x00') if part].
    return [part.decode("utf-8") for part in output.split(b"\0") if part]


# Accept this repository's ordinary HTTPS and SSH origin URL forms.
def is_expected_origin(value: str) -> bool:
    # Describe the scope of this component: Accept this repository's ordinary HTTPS and SSH origin URL forms.
    """Accept this repository's ordinary HTTPS and SSH origin URL forms."""
    # Select this path when value.startswith('git@github.com:').
    if value.startswith("git@github.com:"):
        # For repository, read len('git@github.com:'): from value.
        repository = value[len("git@github.com:") :]
    # Handle the alternate case after the preceding condition.
    else:
        # For parsed, call urlsplit with value.
        parsed = urlsplit(value)
        # Select this path when parsed.scheme not in {'https', 'ssh'} or parsed.hostname != 'github.com'.
        if parsed.scheme not in {"https", "ssh"} or parsed.hostname != "github.com":
            # Return the result of False.
            return False
        # For repository, call parsed.path.lstrip with '/'.
        repository = parsed.path.lstrip("/")
    # For repository, call repository.rstrip with '/'.
    repository = repository.rstrip("/")
    # Select this path when repository.lower().endswith('.git').
    if repository.lower().endswith(".git"):
        # For repository, read :-4 from repository.
        repository = repository[:-4]
    # Return the result of repository.casefold() == EXPECTED_REPOSITORY.
    return repository.casefold() == EXPECTED_REPOSITORY


# Recognize the common branch names that must not be used as a source checkout.
def is_shared_branch(value: str) -> bool:
    # Describe the scope of this component: Recognize the common branch names that must not be used as a source checkout.  # noqa: E501
    """Recognize the common branch names that must not be used as a source checkout."""
    # For name, call value.casefold to complete this step.
    name = value.casefold()
    # Process each prefix from ('refs/heads/', 'refs/remotes/origin/', 'origin/').
    for prefix in ("refs/heads/", "refs/remotes/origin/", "origin/"):
        # Select this path when name.startswith(prefix).
        if name.startswith(prefix):
            # For name, read len(prefix): from name.
            name = name[len(prefix) :]
            # Supply break in the surrounding break statement.
            break
    # Return the result of name in {'main', 'master', 'develop', 'development', 'production'} or….
    return name in {"main", "master", "develop", "development", "production"} or bool(
        # Supply re.fullmatch(r"(?:milestone|ms)[-_]?\d+(?:[-_/].*)?", name) in the surrounding return statement.
        re.fullmatch(r"(?:milestone|ms)[-_]?\d+(?:[-_/].*)?", name)
        # Finish the return statement opened above.
    )


# Require a clean personal checkout before reading its proposed changes.
def require_source_checkout(repo: Path) -> str:
    # Describe the scope of this component: Require a clean personal checkout before reading its proposed changes.
    """Require a clean personal checkout before reading its proposed changes."""
    # Detect the case reported as “Source checkout does not exist:”.
    if not repo.is_dir():
        # Stop this operation and report Source checkout does not exist:.
        raise IntegrationError(f"Source checkout does not exist: {repo}")
    # For root, normalize this path against the filesystem.
    root = Path(git_text(repo, "rev-parse", "--show-toplevel")).resolve()
    # Detect the case reported as “Use the source checkout root for --repo:”.
    if root != repo.resolve():
        # Stop this operation and report Use the source checkout root for --repo:.
        raise IntegrationError(f"Use the source checkout root for --repo: {root}")
    # For branch, read textual Git output for branch.
    branch = git_text(repo, "branch", "--show-current")
    # Detect the case reported as “Use your personal RAG branch, not a shared branch or detached HEAD”.
    if not branch or is_shared_branch(branch):
        # Stop this operation and report Use your personal RAG branch, not a shared branch or detached HEAD.
        raise IntegrationError("Use your personal RAG branch, not a shared branch or detached HEAD.")
    # For status, use git(repo, 'status', '--porcelain=v1', '--untracked-files=all').stdout.
    status = git(repo, "status", "--porcelain=v1", "--untracked-files=all").stdout
    # Detect the case reported as “The source checkout has staged, unstaged, or untracked changes”.
    if status:
        # Stop this operation and report The source checkout has staged, unstaged, or untracked changes.
        raise IntegrationError(
            # Supply "The source checkout has staged, unstaged, or untracked changes. " in the surrounding raise statement.  # noqa: E501
            "The source checkout has staged, unstaged, or untracked changes. "
            # Supply "Review and commit the intended RAG changes before preparing integration; nothing was stashed." in the surrounding raise statement.  # noqa: E501
            "Review and commit the intended RAG changes before preparing integration; nothing was stashed."
            # Finish the raise statement opened above.
        )
    # Return the result of branch.
    return branch


# Resolve a user-selected ref to an immutable commit before applying it.
def resolve_commit(repo: Path, reference: str) -> str:
    # Describe the scope of this component: Resolve a user-selected ref to an immutable commit before applying it.
    """Resolve a user-selected ref to an immutable commit before applying it."""
    # Return the result of git_text(repo, 'rev-parse', '--verify', '--end-of-options', f'{reference}^{{commit}}').
    return git_text(repo, "rev-parse", "--verify", "--end-of-options", f"{reference}^{{commit}}")


# Read exactly one MD5 value; do not download or change a DVC dataset.
def pointer_md5(repo: Path, commit: str, path: str) -> str:
    # Describe the scope of this component: Read exactly one MD5 value; do not download or change a DVC dataset.
    """Read exactly one MD5 value; do not download or change a DVC dataset."""
    # For text, call git(repo, 'show', f'{commit}:{path}').stdout.decode with 'utf-8'.
    text = git(repo, "show", f"{commit}:{path}").stdout.decode("utf-8")
    # For matches, call re.findall with '^[ \\t]*(?:-[ \\t]*)?md5:[ \\t]*[\'\\"]?([0-9a-fA-F]{32})[\'\\"]?[….
    matches = re.findall(
        # Supply r"^[ \t]*(?:-[ \t]*)?md5:[ \t]*['\"]?([0-9a-fA-F]{32})['\"]?[ \t]*$" when constructing matches.
        r"^[ \t]*(?:-[ \t]*)?md5:[ \t]*['\"]?([0-9a-fA-F]{32})['\"]?[ \t]*$",
        # Supply text when constructing matches.
        text,
        # Supply flags=re.MULTILINE when constructing matches.
        flags=re.MULTILINE,
        # Finish constructing matches.
    )
    # Detect the case reported as “Expected exactly one MD5 value in”.
    if len(matches) != 1:
        # Stop this operation and report Expected exactly one MD5 value in.
        raise IntegrationError(f"Expected exactly one MD5 value in {path} at {commit}.")
    # Return the result of matches[0].lower().
    return matches[0].lower()


# Keep model, data-runner, root README, and root Compose changes out of this patch.
def allowed_rag_path(path: str) -> bool:
    # Describe the scope of this component: Keep model, data-runner, root README, and root Compose changes out of this patch.  # noqa: E501
    """Keep model, data-runner, root README, and root Compose changes out of this patch."""
    # For item, call PurePosixPath with path.
    item = PurePosixPath(path)
    # Return the result of path.startswith('services/rag_service/') or path in RAG_SCRIPTS or (str(item.parent) == 'docs' and….  # noqa: E501
    return (
        # Supply path.startswith("services/rag_service/") in the surrounding return statement.
        path.startswith("services/rag_service/")
        # Supply or path in RAG_SCRIPTS in the surrounding return statement.
        or path in RAG_SCRIPTS
        # Supply or (str(item.parent) == "docs" and item.name.startswith("M3_RAG") and item.suffix == ".md") in the surrounding return statement.  # noqa: E501
        or (str(item.parent) == "docs" and item.name.startswith("M3_RAG") and item.suffix == ".md")
        # Supply or path.startswith(EVIDENCE_PREFIXES) in the surrounding return statement.
        or path.startswith(EVIDENCE_PREFIXES)
        # Supply or path.startswith("deploy/rag-handoff/") in the surrounding return statement.
        or path.startswith("deploy/rag-handoff/")
        # Finish the return statement opened above.
    )


# Append missing rules while preserving the existing bytes and line endings.
def append_ignore_patterns(path: Path, patterns: tuple[str, ...]) -> None:
    # Describe the scope of this component: Append missing rules while preserving the existing bytes and line endings.
    """Append missing rules while preserving the existing bytes and line endings."""
    # Detect the case reported as “Refusing to edit an ignore file that is a symbolic link:”.
    if path.is_symlink():
        # Stop this operation and report Refusing to edit an ignore file that is a symbolic link:.
        raise IntegrationError(f"Refusing to edit an ignore file that is a symbolic link: {path}")
    # For original, use path.read_bytes() if path.exists() else b''.
    original = path.read_bytes() if path.exists() else b""
    # For existing, collect matching entries from original.splitlines().
    existing = {line.strip() for line in original.splitlines()}
    # For missing, collect matching entries from patterns.
    missing = [pattern.encode("utf-8") for pattern in patterns if pattern.encode("utf-8") not in existing]
    # Select this path when not missing.
    if not missing:
        # Return to the caller.
        return
    # For newline, use b'\r\n' if b'\r\n' in original and original.count(b'\r\n') == original.count(b'\n') else b'\n'.
    newline = b"\r\n" if b"\r\n" in original and original.count(b"\r\n") == original.count(b"\n") else b"\n"
    # For separator, use newline if original and (not original.endswith(b'\n')) else b''.
    separator = newline if original and not original.endswith(b"\n") else b""
    # For addition, call newline.join with [b'', b'# Local RAG handoff runtime and credentials.', *missing, b''].
    addition = newline.join([b"", b"# Local RAG handoff runtime and credentials.", *missing, b""])
    # Call path.write_bytes with original + separator + addition.
    path.write_bytes(original + separator + addition)


# Link the independent RAG helper without rewriting the team's existing guide.
def append_handoff_readme(worktree: Path) -> bool:
    # Describe the scope of this component: Link the independent RAG helper without rewriting the team's existing guide.
    """Link the independent RAG helper without rewriting the team's existing guide."""
    # For guide, use 'docs/M3_RAG_NICK_HANDOFF.md'.
    guide = "docs/M3_RAG_NICK_HANDOFF.md"
    # Select this path when not (worktree / guide).is_file().
    if not (worktree / guide).is_file():
        # Return the result of False.
        return False
    # For path, resolve the relative path worktree / 'README.md'.
    path = worktree / "README.md"
    # Detect the case reported as “Refusing to append to a README that is a symbolic link”.
    if path.is_symlink():
        # Stop this operation and report Refusing to append to a README that is a symbolic link.
        raise IntegrationError("Refusing to append to a README that is a symbolic link.")
    # For original, use path.read_bytes() if path.exists() else b''.
    original = path.read_bytes() if path.exists() else b""
    # Select this path when guide.encode('utf-8') in original.
    if guide.encode("utf-8") in original:
        # Return the result of False.
        return False
    # For newline, use b'\r\n' if b'\r\n' in original and original.count(b'\r\n') == original.count(b'\n') else b'\n'.
    newline = b"\r\n" if b"\r\n" in original and original.count(b"\r\n") == original.count(b"\n") else b"\n"
    # For separator, use newline if original and (not original.endswith(b'\n')) else b''.
    separator = newline if original and not original.endswith(b"\n") else b""
    # For section, call newline.join with [b'', b'## RAG handoff for endpoint integration', b'', b'See [the RAG….
    section = newline.join(
        [
            # Supply b"" when constructing section.
            b"",
            # Supply b"## RAG handoff for endpoint integration" when constructing section.
            b"## RAG handoff for endpoint integration",
            # Supply b"" when constructing section.
            b"",
            # Supply b"See [the RAG handoff guide](docs/M3_RAG_NICK_HANDOFF.md) for the selected" when constructing section.  # noqa: E501
            b"See [the RAG handoff guide](docs/M3_RAG_NICK_HANDOFF.md) for the selected",
            # Supply b"snapshot, new-bucket restoration, HTTP API checks, and Nick's integration" when constructing section.  # noqa: E501
            b"snapshot, new-bucket restoration, HTTP API checks, and Nick's integration",
            # Supply b"contract. Its helpers run and verify RAG independently of the legacy" when constructing section.
            b"contract. Its helpers run and verify RAG independently of the legacy",
            # Supply b"default Compose services; the existing root Compose configuration is retained." when constructing section.  # noqa: E501
            b"default Compose services; the existing root Compose configuration is retained.",
            # Supply b"" when constructing section.
            b"",
            # Finish constructing section.
        ]
    )
    # Call path.write_bytes with original + separator + section.
    path.write_bytes(original + separator + section)
    # Return the result of True.
    return True


# Store preparation evidence only; this record does not claim runtime success.
def write_record(worktree: Path, record: dict) -> None:
    # Describe the scope of this component: Store preparation evidence only; this record does not claim runtime success.
    """Store preparation evidence only; this record does not claim runtime success."""
    # For destination, resolve the relative path worktree / RECORD_PATH.
    destination = worktree / RECORD_PATH
    # Create the destination directory destination.parent.
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Write the assembled text to destination.
    destination.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    # Run the Git add operation in the chosen checkout.
    git(worktree, "add", "--", RECORD_PATH)


# Apply selected changes after production fetch, or in a disposable test repository.
def prepare_local_integration(
    # Accept repo for this step’s caller.
    repo: Path,
    # Accept source_ref for this step’s caller.
    source_ref: str,
    # Accept target_ref for this step’s caller.
    target_ref: str,
    # Accept worktree for this step’s caller.
    worktree: Path,
    # Accept branch for this step’s caller.
    branch: str,
    # Accept for this step’s caller.
    *,
    # Accept tested_source_commit for this step’s caller.
    tested_source_commit: str = TESTED_SOURCE_COMMIT,
    # Accept -> dict for this step’s caller.
) -> dict:
    # The following notes describe the literal in order and preserve the exact text passed to its reader.
    # Literal line 1. Document the shared implementation used by the CLI and isolated Git tests.
    # Literal line 3. Describe the pinned source identity used by production.
    # Literal line 4. Explain why fixture-based tests are allowed to supply their own commits.
    # Literal line 5. End the integration helper’s contract.
    """Apply selected changes after production fetch, or in a disposable test repository.

    The CLI always uses the fixed tested-source commit above. The keyword exists
    so tests can exercise the actual Git workflow using their own fixture commits.
    """
    # Check the requested destination before resolving it so a dangling symlink
    # cannot redirect the new checkout into another location.
    # Detect the case reported as “The integration destination already exists; inspect it or choose another --worktree:”.  # noqa: E501
    if worktree.exists() or worktree.is_symlink():
        # Stop this operation and report The integration destination already exists; inspect it or choose another --worktree:.  # noqa: E501
        raise IntegrationError(
            f"The integration destination already exists; inspect it or choose another --worktree: {worktree}"
        )
    # For (repo, worktree), group repo.resolve(), worktree.resolve().
    repo, worktree = repo.resolve(), worktree.resolve()
    # For source_branch, call require_source_checkout with repo.
    source_branch = require_source_checkout(repo)
    # Detect the case reported as “The source ref names a shared branch; select your tested RAG branch”.
    if is_shared_branch(source_ref):
        # Stop this operation and report The source ref names a shared branch; select your tested RAG branch.
        raise IntegrationError("The source ref names a shared branch; select your tested RAG branch.")
    # Detect the case reported as “Choose a new personal integration branch, not a shared or source branch”.
    if is_shared_branch(branch) or branch == source_branch:
        # Stop this operation and report Choose a new personal integration branch, not a shared or source branch.
        raise IntegrationError("Choose a new personal integration branch, not a shared or source branch.")
    # Run the Git check-ref-format operation in the chosen checkout.
    git(repo, "check-ref-format", "--branch", branch)
    # Detect the case reported as “Place the integration worktree beside the source checkout, not inside it”.
    if worktree == repo or worktree.is_relative_to(repo):
        # Stop this operation and report Place the integration worktree beside the source checkout, not inside it.
        raise IntegrationError("Place the integration worktree beside the source checkout, not inside it.")
    # Detect the case reported as “The integration destination already exists; inspect it or choose another --worktree:”.  # noqa: E501
    if worktree.exists() or worktree.is_symlink():
        # Stop this operation and report The integration destination already exists; inspect it or choose another --worktree:.  # noqa: E501
        raise IntegrationError(
            f"The integration destination already exists; inspect it or choose another --worktree: {worktree}"
        )
    # For existing_branch, run the Git show-ref operation in the chosen checkout.
    existing_branch = git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
    # Detect the case reported as “The integration branch already exists; inspect it or choose another --branch:”.
    if existing_branch.returncode == 0:
        # Stop this operation and report The integration branch already exists; inspect it or choose another --branch:.
        raise IntegrationError(
            f"The integration branch already exists; inspect it or choose another --branch: {branch}"
        )
    # Detect the case reported as “Could not safely check whether the integration branch already exists”.
    if existing_branch.returncode != 1:
        # Stop this operation and report Could not safely check whether the integration branch already exists.
        raise IntegrationError("Could not safely check whether the integration branch already exists.")

    # For source_commit, call resolve_commit with repo.
    source_commit = resolve_commit(repo, source_ref)
    # For target_commit, call resolve_commit with repo.
    target_commit = resolve_commit(repo, target_ref)
    # For tested_object, run the Git cat-file operation in the chosen checkout.
    tested_object = git(repo, "cat-file", "-e", f"{tested_source_commit}^{{commit}}", check=False)
    # Detect the case reported as “The known tested serving commit is missing from local Git history”.
    if tested_object.returncode:
        # Stop this operation and report The known tested serving commit is missing from local Git history.
        raise IntegrationError(
            # Supply "The known tested serving commit is missing from local Git history. " in the surrounding raise statement.  # noqa: E501
            "The known tested serving commit is missing from local Git history. "
            # Supply "Fetch the RAG feature branch (and complete shallow history if needed) before proceeding." in the surrounding raise statement.  # noqa: E501
            "Fetch the RAG feature branch (and complete shallow history if needed) before proceeding."
            # Finish the raise statement opened above.
        )
    # For ancestry, run the Git merge-base operation in the chosen checkout.
    ancestry = git(repo, "merge-base", "--is-ancestor", tested_source_commit, source_commit, check=False)
    # Detect the case reported as “The selected source does not include the known tested serving commit; no worktree was created”.  # noqa: E501
    if ancestry.returncode:
        # Stop this operation and report The selected source does not include the known tested serving commit; no worktree was created.  # noqa: E501
        raise IntegrationError(
            "The selected source does not include the known tested serving commit; no worktree was created."
        )
    # Process each required from REQUIRED_SOURCE_FILES.
    for required in REQUIRED_SOURCE_FILES:
        # Detect the case reported as “The selected source is missing required serving code:”.
        if git(repo, "cat-file", "-e", f"{source_commit}:{required}", check=False).returncode:
            # Stop this operation and report The selected source is missing required serving code:.
            raise IntegrationError(f"The selected source is missing required serving code: {required}")

    # Validate both sides before creating a branch or modifying any checkout.
    # For pointer_checks, assemble fields.
    pointer_checks = {}
    # Process each (path, expected) from EXPECTED_POINTER_MD5.items().
    for path, expected in EXPECTED_POINTER_MD5.items():
        # For source_md5, call pointer_md5 with repo.
        source_md5 = pointer_md5(repo, source_commit, path)
        # For target_md5, call pointer_md5 with repo.
        target_md5 = pointer_md5(repo, target_commit, path)
        # Detect the case reported as “Source inputs changed for”.
        if source_md5 != expected or target_md5 != expected:
            # Stop this operation and report Source inputs changed for.
            raise IntegrationError(
                # Supply f"Source inputs changed for {path}: source={source_md5}, target={target_md5}, expected={expected}. " in the surrounding raise statement.  # noqa: E501
                f"Source inputs changed for {path}: source={source_md5}, target={target_md5}, expected={expected}. "
                # Supply "Reconcile the selected dataset/index versions before integration; no worktree was created." in the surrounding raise statement.  # noqa: E501
                "Reconcile the selected dataset/index versions before integration; no worktree was created."
                # Finish the raise statement opened above.
            )
        # For pointer_checks[path], assemble fields source_md5, target_md5, expected_md5.
        pointer_checks[path] = {"source_md5": source_md5, "target_md5": target_md5, "expected_md5": expected}

    # For merge_base, read textual Git output for merge-base.
    merge_base = git_text(repo, "merge-base", source_commit, target_commit)
    # For base_paths, call null_paths with git(repo, 'ls-tree', '-r', '--name-only', '-z', merge_base).stdout.
    base_paths = null_paths(git(repo, "ls-tree", "-r", "--name-only", "-z", merge_base).stdout)
    # For source_paths, call null_paths with git(repo, 'ls-tree', '-r', '--name-only', '-z', source_commit).stdout.
    source_paths = null_paths(git(repo, "ls-tree", "-r", "--name-only", "-z", source_commit).stdout)
    # Include base-only names so old tracked PDFs/ZIPs can be removed by the patch.
    # For selected, call sorted with (path for path in set(base_paths + source_paths) if….
    selected = sorted(path for path in set(base_paths + source_paths) if allowed_rag_path(path))
    # Detect the case reported as “No RAG paths were found in the selected history”.
    if not selected:
        # Stop this operation and report No RAG paths were found in the selected history.
        raise IntegrationError("No RAG paths were found in the selected history.")
    # For source_changes, call null_paths with git(repo, 'diff', '--name-only', '--no-renames', '-z', merge_base,….
    source_changes = null_paths(
        git(
            # Supply repo, "diff", "--name-only", "--no-renames", "-z", merge_base, source_commit, "--",… when constructing source_changes.  # noqa: E501
            repo,
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            merge_base,
            source_commit,
            "--",
            *selected,
            # Supply ).stdout) when constructing source_changes.
        ).stdout
    )
    # For target_differences, call set with null_paths(git(repo, 'diff', '--name-only', '--no-renames', '-z',….
    target_differences = set(
        null_paths(
            git(
                # Supply repo, "diff", "--name-only", "--no-renames", "-z", source_commit, target_commit, "--",… when constructing target_differences.  # noqa: E501
                repo,
                "diff",
                "--name-only",
                "--no-renames",
                "-z",
                source_commit,
                target_commit,
                "--",
                *selected,
                # Supply ).stdout)) when constructing target_differences.
            ).stdout
        )
    )
    # Do not re-add or re-delete a file when the target already has that exact result.
    # For selected, collect matching entries from source_changes.
    selected = [path for path in source_changes if path in target_differences]
    # For already_matching, collect matching entries from source_changes.
    already_matching = [path for path in source_changes if path not in target_differences]
    # Detect the case reported as “The target already matches every scoped RAG change; no integration worktree is needed”.  # noqa: E501
    if not selected:
        # Stop this operation and report The target already matches every scoped RAG change; no integration worktree is needed.  # noqa: E501
        raise IntegrationError("The target already matches every scoped RAG change; no integration worktree is needed.")
    # For diff_args, group '--no-ext-diff', '--no-textconv', '--no-renames', merge_base.
    diff_args = ("--no-ext-diff", "--no-textconv", "--no-renames", merge_base, source_commit, "--", *selected)
    # For patch, use git(repo, 'diff', '--binary', '--full-index', *diff_args).stdout.
    patch = git(repo, "diff", "--binary", "--full-index", *diff_args).stdout
    # For patch_paths, call null_paths with git(repo, 'diff', '--name-only', '-z', *diff_args).stdout.
    patch_paths = null_paths(git(repo, "diff", "--name-only", "-z", *diff_args).stdout)
    # Detect the case reported as “There are no scoped RAG changes to apply from the selected source”.
    if not patch:
        # Stop this operation and report There are no scoped RAG changes to apply from the selected source.
        raise IntegrationError("There are no scoped RAG changes to apply from the selected source.")

    # Git worktrees use a separate working directory and index for the new branch.
    # Run the Git worktree operation in the chosen checkout.
    git(repo, "worktree", "add", "-b", branch, str(worktree), target_commit)
    # For record, assemble fields format_version, prepared_utc, source_ref, source_branch, source_commit, target_ref, target_comm.  # noqa: E501
    record = {
        # Supply format version in the structured record that encloses this entry.
        "format_version": 1,
        # Supply prepared utc in the structured record that encloses this entry.
        "prepared_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        # Supply source ref in the structured record that encloses this entry.
        "source_ref": source_ref,
        # Supply source branch in the structured record that encloses this entry.
        "source_branch": source_branch,
        # Supply source commit in the structured record that encloses this entry.
        "source_commit": source_commit,
        # Supply target ref in the structured record that encloses this entry.
        "target_ref": target_ref,
        # Supply target commit in the structured record that encloses this entry.
        "target_commit": target_commit,
        # Supply merge base in the structured record that encloses this entry.
        "merge_base": merge_base,
        # Supply tested source commit in the structured record that encloses this entry.
        "tested_source_commit": tested_source_commit,
        # Supply integration branch in the structured record that encloses this entry.
        "integration_branch": branch,
        # Supply worktree in the structured record that encloses this entry.
        "worktree": str(worktree),
        # Supply scoped patch paths in the structured record that encloses this entry.
        "scoped_patch_paths": patch_paths,
        # Supply already matching target paths in the structured record that encloses this entry.
        "already_matching_target_paths": already_matching,
        # Supply source pointer checks in the structured record that encloses this entry.
        "source_pointer_checks": pointer_checks,
        # Supply shared paths not imported from source in the structured record that encloses this entry.
        "shared_paths_not_imported_from_source": [
            "README.md",
            "docker-compose.yml",
            ".dvc/config",
            "modeling/",
            "ml-workflow/",
            "model-deploy/",
        ],
        # Supply commit created in the structured record that encloses this entry.
        "commit_created": False,
        # Supply push performed in the structured record that encloses this entry.
        "push_performed": False,
        # Supply runtime validation in the structured record that encloses this entry.
        "runtime_validation": {"docker": "NOT_RUN", "gcs_restore": "NOT_RUN", "http_query": "NOT_RUN"},
        # Finish constructing record.
    }
    # For application, run the Git apply operation in the chosen checkout.
    application = git(worktree, "apply", "--3way", "--index", input_bytes=patch, check=False)
    # For conflicts, call null_paths with git(worktree, 'diff', '--name-only', '--diff-filter=U', '-z').stdout.
    conflicts = null_paths(git(worktree, "diff", "--name-only", "--diff-filter=U", "-z").stdout)
    # Select this path when application.returncode or conflicts.
    if application.returncode or conflicts:
        # Merge the new values into record.
        record.update(
            {
                # Supply status in the structured record that encloses this entry.
                "status": "CONFLICTS_RETAINED" if conflicts else "APPLICATION_FAILED_RETAINED",
                # Supply conflict paths in the structured record that encloses this entry.
                "conflict_paths": conflicts,
                # Supply git apply exit code in the structured record that encloses this entry.
                "git_apply_exit_code": application.returncode,
                # Supply git apply message in the structured record that encloses this entry.
                "git_apply_message": application.stderr.decode("utf-8", errors="replace").strip(),
                # Finish the expr statement opened above.
            }
        )
        # Call write_record with worktree.
        write_record(worktree, record)
        # Stop this operation and report RAG patch requires review in.
        raise IntegrationConflict(
            # Supply f"RAG patch requires review in {worktree}. Conflicts/partial changes were retained. " in the surrounding raise statement.  # noqa: E501
            f"RAG patch requires review in {worktree}. Conflicts/partial changes were retained. "
            # Supply f"Read {RECORD_PATH}; do not resolve by blindly selecting ours or theirs." in the surrounding raise statement.  # noqa: E501
            f"Read {RECORD_PATH}; do not resolve by blindly selecting ours or theirs."
            # Finish the raise statement opened above.
        )

    # Current shared configuration is retained; only missing exclusion rules are added.
    # Call append_ignore_patterns with worktree / '.gitignore'.
    append_ignore_patterns(worktree / ".gitignore", GIT_IGNORE_PATTERNS)
    # Call append_ignore_patterns with worktree / '.dockerignore'.
    append_ignore_patterns(worktree / ".dockerignore", DOCKER_IGNORE_PATTERNS)
    # Run the Git add operation in the chosen checkout.
    git(worktree, "add", "--", ".gitignore", ".dockerignore")
    # For readme_link_added, call append_handoff_readme with worktree.
    readme_link_added = append_handoff_readme(worktree)
    # Select this path when readme_link_added.
    if readme_link_added:
        # Run the Git add operation in the chosen checkout.
        git(worktree, "add", "--", "README.md")
    # For staged_paths, call null_paths with git(worktree, 'diff', '--cached', '--name-only', '--no-renames', '-z',….
    staged_paths = null_paths(
        git(worktree, "diff", "--cached", "--name-only", "--no-renames", "-z", target_commit).stdout
    )
    # Merge the new values into record.
    record.update(
        {
            # Supply status in the structured record that encloses this entry.
            "status": "PREPARED_UNCOMMITTED",
            # Supply applied paths in the structured record that encloses this entry.
            "applied_paths": sorted(set(staged_paths + [RECORD_PATH])),
            # Supply readme handoff link appended in the structured record that encloses this entry.
            "readme_handoff_link_appended": readme_link_added,
            # Supply next step in the structured record that encloses this entry.
            "next_step": "Review the staged patch and wire/test the RAG handoff configuration before committing this personal branch.",  # noqa: E501
            # Finish the expr statement opened above.
        }
    )
    # Call write_record with worktree.
    write_record(worktree, record)
    # Return the result of record.
    return record


# Parse the operator’s selection and dispatch the corresponding handoff operation.
def main(argv: list[str] | None = None) -> int:
    # For parser, call argparse.ArgumentParser to complete this step.
    parser = argparse.ArgumentParser(description=__doc__)
    # Accept --repo for this command.
    parser.add_argument("--repo", type=Path, required=True, help="Your clean personal RAG checkout.")
    # Accept --source-ref for this command.
    parser.add_argument("--source-ref", default="HEAD", help="Committed RAG source; default: HEAD.")
    # Accept --target-ref for this command.
    parser.add_argument("--target-ref", default=DEFAULT_TARGET, help="Fetched common v3 ref.")
    # Accept --worktree for this command.
    parser.add_argument("--worktree", type=Path, help="New sibling directory; it must not already exist.")
    # Accept --branch for this command.
    parser.add_argument("--branch", default=DEFAULT_BRANCH, help="New personal integration branch.")
    # For args, read the command-line choices.
    args = parser.parse_args(argv)
    # For repo, normalize this path against the filesystem.
    repo = args.repo.expanduser().resolve()
    # For worktree, use args.worktree.expanduser() if args.worktree else repo.parent / 'LandmarkersAI-m3-rag-v3-integration'.  # noqa: E501
    worktree = args.worktree.expanduser() if args.worktree else repo.parent / "LandmarkersAI-m3-rag-v3-integration"
    # Attempt the following operation within its explicit error-handling scope.
    try:
        # Call require_source_checkout with repo.
        require_source_checkout(repo)
        # For origin, read textual Git output for remote.
        origin = git_text(repo, "remote", "get-url", "origin")
        # Detect the case reported as “Origin is not the expected JussanN/ac215_LandmarkersAI GitHub repository”.
        if not is_expected_origin(origin):
            # Stop this operation and report Origin is not the expected JussanN/ac215_LandmarkersAI GitHub repository.
            raise IntegrationError("Origin is not the expected JussanN/ac215_LandmarkersAI GitHub repository.")
        # Refresh remote refs before resolving the destination; no working files change.
        # Run the Git fetch operation in the chosen checkout.
        git(repo, "fetch", "--no-tags", "origin")
        # For record, call prepare_local_integration with repo.
        record = prepare_local_integration(repo, args.source_ref, args.target_ref, worktree, args.branch)
    # Handle (IntegrationError, OSError, UnicodeError) as exc while preserving the documented failure path.
    except (IntegrationError, OSError, UnicodeError) as exc:
        # Display STOP:.
        print(f"STOP: {exc}", file=sys.stderr)
        # Return the result of 1.
        return 1
    # Display the current command’s result.
    print(
        json.dumps(
            {
                # Supply status in the structured record that encloses this entry.
                "status": record["status"],
                # Supply worktree in the structured record that encloses this entry.
                "worktree": record["worktree"],
                # Supply branch in the structured record that encloses this entry.
                "branch": record["integration_branch"],
                # Supply source commit in the structured record that encloses this entry.
                "source_commit": record["source_commit"],
                # Supply target commit in the structured record that encloses this entry.
                "target_commit": record["target_commit"],
                # Supply record in the structured record that encloses this entry.
                "record": str(Path(record["worktree"]) / RECORD_PATH),
                # Supply commit created in the structured record that encloses this entry.
                "commit_created": False,
                # Supply push performed in the structured record that encloses this entry.
                "push_performed": False,
                # Supply runtime validation in the structured record that encloses this entry.
                "runtime_validation": "NOT_RUN",
                # Supply }, indent=2)) in the surrounding expr statement.
            },
            indent=2,
        )
    )
    # Return the result of 0.
    return 0


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":
    # Stop this operation and report SystemExit(main()).
    raise SystemExit(main())
