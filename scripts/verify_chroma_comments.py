"""Verify the annotation increment against the preserved, previously tested Git commit."""  # This check never starts Docker or contacts Google Cloud.  # noqa: E501

import argparse  # Accept an explicit repository when running the helper from another directory.
import ast  # Compare executable Python structure without line-number metadata.
import hashlib  # Check that inspected files match the reviewed before/after bytes.
import io  # Feed in-memory source text to the Python tokenizer.
import json  # Read the small source-audit manifest and print a reviewable result.
from pathlib import Path  # Resolve audit and source files within the selected checkout.
import subprocess  # Read committed source using Git without changing the worktree.
import tokenize  # Preserve executable tokens, including string literal contents.

BASE_COMMIT = (
    "93191e29f5226f5ee97a91a6a11b82332d93ec37"  # Keep earlier real-data evidence tied to its actual source checkpoint.
)
AUDIT_PATH = (
    "docs/M3_CHROMA_COMMENTS_VALIDATION.json"  # Describe exactly which existing files were annotated or retained.
)


# Identify the exact source bytes independently of their meaning.
def digest(data):  # Identify the exact source bytes independently of their meaning.
    return hashlib.sha256(data).hexdigest()  # Return a stable hexadecimal checksum for the audit.


# Keep every executable token while ignoring explanatory comments.
def significant_tokens(text):  # Keep every executable token while ignoring explanatory comments.
    ignored = {tokenize.COMMENT, tokenize.NL}  # Ignore only comments and non-significant continuation/blank newlines.
    return [
        (item.type, item.string)
        for item in tokenize.generate_tokens(io.StringIO(text).readline)
        if item.type not in ignored
    ]  # Token spelling preserves prompt and fixture strings exactly.


# Check this bundle's deliberately narrow Compose edit format without a YAML dependency.
def added_yaml_comments_only(
    before, after
):  # Check this bundle's deliberately narrow Compose edit format without a YAML dependency.
    original, annotated = (
        before.splitlines(),
        after.splitlines(),
    )  # Keep each original configuration line at the same position.
    # Select this path when len(original) != len(annotated).
    if len(original) != len(annotated):  # Additional configuration lines are outside this comments-only change.
        return False  # Reject a structural rewrite rather than guessing whether it is equivalent.
    return all(
        new == old or new.startswith(old + " # ") for old, new in zip(original, annotated)
    )  # Each changed line must preserve all original text and append a comment.


# Inspect all files from the original 17-file Chroma HTTP increment.
def verify(repo):  # Inspect all files from the original 17-file Chroma HTTP increment.
    repo = Path(repo).expanduser().resolve()  # Give Git and the file reader the same checkout root.
    audit = json.loads(
        (repo / AUDIT_PATH).read_text(encoding="utf-8")
    )  # Read hashes and scope without loading runtime credentials.
    # Detect the case reported as “The audit baseline differs from the reviewed Chroma increment”.
    if audit["base_commit"] != BASE_COMMIT:  # Refuse an audit referring to a different previously tested checkpoint.
        raise ValueError(
            "The audit baseline differs from the reviewed Chroma increment."
        )  # Keep the comparison traceable.
    changed = []  # List the files that received annotations rather than claiming the whole repository changed.
    retained = []  # Track already explained files that remain byte-for-byte identical.
    # Process each (relative, expected) from sorted(audit['source_files'].items()).
    for relative, expected in sorted(
        audit["source_files"].items()
    ):  # Check each explicitly scoped source, test, or configuration file.
        target = repo / relative  # Select the named path rather than scanning credentials or data archives.
        # Detect the case reported as “Unexpected linked source path:”.
        if target.is_symlink() or not target.resolve().is_relative_to(
            repo
        ):  # Avoid following a substituted destination outside the checkout.
            raise ValueError(f"Unexpected linked source path: {relative}")  # Preserve any externally linked file.
        before = subprocess.check_output(
            ["git", "-C", str(repo), "show", f"{BASE_COMMIT}:{relative}"]
        )  # Read the exact committed baseline without checking it out.
        after = target.read_bytes()  # Inspect the currently annotated working file.
        # Detect the case reported as “Source differs from the annotation audit:”.
        if (
            digest(before) != expected["baseline_sha256"] or digest(after) != expected["annotated_sha256"]
        ):  # Require the audited exact before/after versions.
            raise ValueError(
                f"Source differs from the annotation audit: {relative}"
            )  # Stop if later edits need a new review.
        # Select this path when before == after.
        if before == after:  # Keep existing explanations intact when no annotation was needed.
            retained.append(relative)  # Record a byte-identical retained file.
            continue  # No further semantic comparison is necessary for identical bytes.
        left, right = before.decode("utf-8"), after.decode(
            "utf-8"
        )  # Decode both versions consistently for syntax comparison.
        # Select this path when target.suffix == '.py'.
        if target.suffix == ".py":  # Python changes must preserve both structure and literal token values.
            # Detect the case reported as “Python behavior changed:”.
            if ast.dump(ast.parse(left), include_attributes=False) != ast.dump(
                ast.parse(right), include_attributes=False
            ):  # Ignore source positions while retaining every operation and constant.
                raise ValueError(
                    f"Python behavior changed: {relative}"
                )  # Reject any executable change in this annotation increment.
            # Detect the case reported as “Executable Python tokens changed:”.
            if significant_tokens(left) != significant_tokens(
                right
            ):  # Catch altered strings or token spellings even when the AST might normalize them.
                raise ValueError(
                    f"Executable Python tokens changed: {relative}"
                )  # Keep prompts, fixture values, and command arguments unchanged.
            compile(right, relative, "exec")  # Verify syntax without importing the module or performing its operations.
        # Check the alternate condition target.suffix in {".yaml", ".yml"}: # The delivered Compose change only appends explanatory end-of-line comments..  # noqa: E501
        elif target.suffix in {
            ".yaml",
            ".yml",
        }:  # The delivered Compose change only appends explanatory end-of-line comments.
            # Detect the case reported as “Compose edit is not limited to appended comments:”.
            if not added_yaml_comments_only(left, right):  # Reject any removed or replaced configuration text.
                raise ValueError(
                    f"Compose edit is not limited to appended comments: {relative}"
                )  # Preserve ports, mounts, commands, and settings.
        else:  # Existing documentation and file lists should remain unchanged in this scoped audit.
            raise ValueError(
                f"Unexpected existing-file change: {relative}"
            )  # New Q&A documentation is tracked separately from original source.
        changed.append(relative)  # Record a successfully checked comments-only update.
    return {
        "status": "CHROMA_COMMENTS_SEMANTICS_PASSED",
        "base_commit": BASE_COMMIT,
        "commented_files": changed,
        "retained_files": retained,
        "runtime_modules_unchanged": True,
        "runtime_validation": "Earlier evidence remains scoped to its original image; rebuild and collect fresh evidence for the annotated fingerprint.",  # noqa: E501
    }  # Keep semantic validation distinct from a Docker or cloud execution result.


# Offer one reproducible local verification command for reviewers and the Q&A.
def main():  # Offer one reproducible local verification command for reviewers and the Q&A.
    parser = argparse.ArgumentParser(description=__doc__)  # Explain the helper when --help is requested.
    parser.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )  # Default to the checkout containing this helper.
    args = parser.parse_args()  # Parse arguments before reading any repository content.
    # Keep the operation inside this boundary so its failure takes the handler below.
    try:  # Report a precise stop condition without disguising it as a successful verification.
        print(json.dumps(verify(args.repo), indent=2))  # Display scoped file identities and the actual semantic result.
    except (
        ValueError,
        OSError,
        KeyError,
        subprocess.CalledProcessError,
    ) as error:  # Convert expected source/configuration problems into a failed command.
        raise SystemExit(f"STOP: {error}") from error  # Preserve failure status for set -e command blocks.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Permit importing the comparison functions without running the verification.
    main()  # Perform the explicit local source audit when this script is executed.
