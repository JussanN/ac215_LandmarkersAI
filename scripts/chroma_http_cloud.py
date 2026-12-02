"""Publish the tested image and optionally serve the pinned M3 index on private Cloud Run."""

import argparse  # Make cloud publication and deployment separate, explicit steps.
from datetime import datetime, timezone  # Timestamp actual operations in UTC.
import hashlib  # Compare current source bytes with the image's recorded inputs.
import json  # Store small operational records without credentials.
import os  # Use the current WSL user's identity for local probe containers.
from pathlib import Path  # Keep local state beneath the selected checkout.
import re  # Validate project, image, and service identities before mutations.
import subprocess  # Invoke argument lists without evaluating shell text.
import sys  # Return clear failures to the calling terminal.
import tempfile  # Hold a short-lived identity token only during its probe.
from urllib.parse import urlsplit  # Connect to the actual HTTPS service URL.
from urllib.error import HTTPError  # Distinguish an expected authentication rejection from other HTTP failures.
from urllib.request import urlopen  # Verify that the deployed raw database does not accept anonymous calls.

PROJECT = "apcomp-215-508000"  # Use the team's selected project.
REGION = "us-central1"  # Keep this optional deployment beside the team's model endpoint.
MANIFEST_URI = "gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json"  # Reuse the already published new-bucket artifact.  # noqa: E501
MANIFEST_GENERATION = 1794127841762576  # Pin the exact publication record already verified by Liam.
IMAGE_LABEL = "org.landmarkersai.chroma-http.code-sha256"  # Bind the image to its source files.
OWNER_LABEL = "org.landmarkersai.chroma-http.owner"  # Identify only this local stack's image.
IMAGE_RE = re.compile(
    r"us-central1-docker\.pkg\.dev/apcomp-215-508000/([a-z0-9][a-z0-9_-]{0,62})/([a-z0-9][a-z0-9._/-]*):([A-Za-z0-9_][A-Za-z0-9_.-]{0,127})"  # noqa: E501
)  # Require a tagged image in an existing team repository.


class CloudError(RuntimeError):  # Give cloud preparation failures one recognizable exception type for the CLI.
    """A cloud boundary that needs a concrete correction, not a silent fallback."""


def now():  # Generate timestamps shared by the plan, publication, and verification records.
    return datetime.now(timezone.utc).isoformat()  # Use one unambiguous timestamp format.


def read_json(path):  # Require every selected JSON record to have the mapping shape the workflow expects.
    value = json.loads(Path(path).read_text(encoding="utf-8"))  # Parse only the requested local record.
    if not isinstance(value, dict):  # Reject an unrelated JSON array or scalar.
        raise CloudError(f"Expected an object in {path}")  # Identify the incorrect record.
    return value  # Return the checked record shape.


def write_json(path, value):  # Write a complete JSON record through a temporary sibling file.
    target = Path(path)  # Resolve the intended runtime evidence file.
    target.parent.mkdir(parents=True, exist_ok=True)  # Create only its local parent directory.
    temporary = target.with_name(target.name + ".tmp")  # Avoid leaving a partly written success record.
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )  # Write readable non-secret state.
    temporary.replace(target)  # Select the complete file atomically.


def command(
    args, *, cwd=None, timeout=900, secret_output=False
):  # Run a provider command with captured output and a finite timeout.
    completed = subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, timeout=timeout
    )  # Keep token output off the terminal and avoid shell expansion.
    if completed.returncode:  # Preserve the command's failure rather than continuing to deployment.
        detail = (
            "Identity-token acquisition failed; run gcloud auth login interactively."
            if secret_output
            else completed.stderr.strip()
        )  # Never include token-command output in an error.
        raise CloudError(
            f"{args[0]} command failed: {detail}"
        )  # Report the useful provider error without dumping environment values.
    return completed.stdout  # Let the caller explicitly decide what is safe to retain.


def validate_image_uri(uri):  # Constrain image publication to a concrete tagged image in the team registry.
    match = IMAGE_RE.fullmatch(uri)  # Require an explicit project, repository, image, and tag.
    if not match or any(
        part in (".", "..", "") for part in match.group(2).split("/")
    ):  # Reject placeholders or ambiguous image paths.
        raise CloudError(
            "Use an actual tagged us-central1-docker.pkg.dev/apcomp-215-508000/REPOSITORY/IMAGE:TAG URI."
        )  # Keep the publish destination concrete.
    return match.group(1)  # Return the repository name for a read-only existence check.


def validate_service_account(email):  # Check the selected runtime identity before making any cloud changes.
    pattern = rf"(?:[a-z][a-z0-9-]{{4,28}}[a-z0-9]@{re.escape(PROJECT)}\.iam\.gserviceaccount\.com|507335899324-compute@developer\.gserviceaccount\.com)"  # Accept an existing team account, including its known default account.  # noqa: E501
    if not re.fullmatch(pattern, email):  # Prevent accidental cross-project deployment under another identity.
        raise CloudError(
            "Supply the selected existing service-account email in apcomp-215-508000."
        )  # Ask for the concrete missing identity without creating an account.


def validate_service_name(name):  # Validate the user-selected resource name before passing it to Cloud Run.
    if not re.fullmatch(r"[a-z](?:[a-z0-9-]{0,47}[a-z0-9])?", name):  # Keep the selected Cloud Run service name valid.
        raise CloudError(
            "Service name must be 1–49 lowercase letters, digits, or hyphens and start with a letter."
        )  # Explain the naming constraint.


def source_selection(repo, state):  # Reconcile the current image-input file set and bytes with the tested local build.
    repo = Path(repo).resolve()  # Use one canonical checkout root for discovery and path validation.
    recorded = state.get("code_hashes")  # Read the exact files used by the local image build.
    if not isinstance(recorded, dict) or not recorded:  # Require a source-bound local build first.
        raise CloudError(
            "Run the local stack configure/build/check steps before cloud configuration."
        )  # Preserve the intended workflow ordering.
    discovered = []  # Discover the complete current image-input set, including files added after the build.
    for folder in (
        "services/rag_service/src",
        "services/rag_service/tests",
        "data",
    ):  # Match the local stack's runtime, packaged-test, and data source selection.
        discovered.extend(
            (repo / folder).rglob("*.py")
        )  # Include nested new modules instead of checking only previously recorded paths.
    discovered.extend(
        repo / "services/rag_service" / name for name in ("Dockerfile", "pyproject.toml", "uv.lock")
    )  # Keep Docker packaging and locked dependencies in the same selection.
    current_names = {
        str(path.relative_to(repo)) for path in discovered
    }  # Compare the complete current set before comparing individual file bytes.
    if current_names != set(
        recorded
    ):  # A new or removed module invalidates the image evidence just as an edited module does.
        added = sorted(
            current_names - set(recorded)
        )  # Report newly selected files that are absent from the tested image identity.
        removed = sorted(set(recorded) - current_names)  # Report files no longer present in the selected source tree.
        raise CloudError(
            f"Source input set changed after image build (added={added}, removed={removed}); rebuild and recheck locally."  # noqa: E501
        )  # Refuse publication based on incomplete historical source maps.
    actual = {}  # Recompute every input from current bytes.
    for name, expected in recorded.items():  # Inspect only the selected code inputs.
        path = (repo / name).resolve()  # Resolve the relative source path beneath this checkout.
        if (
            not path.is_relative_to(repo) or not path.is_file()
        ):  # Reject missing inputs and paths outside the repository.
            raise CloudError(f"Missing or invalid source input: {name}")  # Identify the source mismatch.
        actual[name] = hashlib.sha256(path.read_bytes()).hexdigest()  # Hash the source without reading unrelated files.
        if actual[name] != expected:  # Refuse to publish an image after its source has changed.
            raise CloudError(
                f"Source changed after image build: {name}; rebuild and recheck locally."
            )  # Require new evidence for the new code.
    fingerprint = hashlib.sha256(
        json.dumps(actual, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()  # Use the local stack's canonical source identity.
    if fingerprint != state.get("code_sha256"):  # Detect inconsistent state even if individual hashes appear valid.
        raise CloudError("The local source selection fingerprint is inconsistent.")  # Stop before tagging or pushing.
    return actual  # Return the source list for Git validation.


def validate_local_evidence(
    state, check, restart
):  # Require HTTP and restart evidence that belongs to the selected image and configuration.
    if (
        check.get("status") != "CHROMA_HTTP_AND_RETRIEVAL_PASSED"
        or check.get("image_id") != state["image_id"]
        or check.get("code_sha256") != state["code_sha256"]
    ):  # Require a successful check of this particular local build.
        raise CloudError(
            "Complete the local HTTP/retrieval check for the selected image before cloud publication."
        )  # Avoid publishing a merely built but untested increment.
    if restart.get("status") != "CHROMA_HTTP_RESTART_PASSED" or restart.get("selection") != check.get(
        "selection"
    ):  # Require restart evidence for the same server configuration.
        raise CloudError(
            "Complete the local restart-check for the selected image before cloud publication."
        )  # Preserve the persisted-index acceptance boundary.


def validate_service(
    service, plan
):  # Protect existing services from an unrelated update and require invoker IAM enforcement.
    labels = service.get("metadata", {}).get(
        "labels", {}
    )  # Inspect resource ownership before changing an existing service.
    if (
        labels.get("landmarkers-component") != "chroma-http" or labels.get("landmarkers-owner") != plan["owner"]
    ):  # Protect services created for another purpose or local stack.
        raise CloudError(
            "Existing Cloud Run service has different ownership labels; choose a new service name."
        )  # Require an explicit destination rather than overwriting unrelated work.
    annotations = service.get("metadata", {}).get(
        "annotations", {}
    )  # Inspect the service-level authentication setting.
    if (
        str(annotations.get("run.googleapis.com/invoker-iam-disabled", "false")).lower() == "true"
    ):  # Do not claim privacy for a service with disabled IAM checks.
        raise CloudError(
            "Existing service has its invoker IAM check disabled; ask the service owner to correct it."
        )  # Keep this helper from silently changing access policy.


def validate_private_policy(
    policy,
):  # Reject broad invocation bindings while leaving policy changes to the resource owner.
    for binding in policy.get("bindings", []):  # Inspect each service-level role binding.
        if binding.get("role") == "roles/run.invoker" and set(binding.get("members", [])).intersection(
            {"allUsers", "allAuthenticatedUsers"}
        ):  # Detect broad invocation grants.
            raise CloudError(
                "The service has a broad public invoker binding; ask its owner to remove it before this private deployment."  # noqa: E501
            )  # Leave IAM changes to the team's chosen administrator.


def check_anonymous_rejection(url):  # Measure whether the actual service URL rejects a request carrying no credentials.
    try:  # Verify the deployed URL as an unauthenticated caller as well as inspecting IAM settings.
        with urlopen(url + "/api/v2/heartbeat", timeout=30) as response:  # Send no identity token or user credentials.
            status = response.status  # Record only the HTTP status, not provider response contents.
    except HTTPError as exc:  # A private Cloud Run service normally rejects this request before it reaches Chroma.
        if exc.code in (401, 403):  # Accept only an authentication or authorization denial as the privacy check.
            return exc.code  # Return the observed non-secret status for the deployment record.
        raise CloudError(
            f"Anonymous privacy check returned unexpected HTTP {exc.code}; inspect the service before sharing it."
        ) from None  # Do not confuse a missing or failed service with private access.
    raise CloudError(
        f"Anonymous Chroma heartbeat returned HTTP {status}; the service is callable without authentication."
    )  # Detect inherited public grants or disabled invoker checks.


def deploy_arguments(plan):  # Construct the explicit deployment request only after an image digest has been recorded.
    image = plan.get("published_image")  # Require a published immutable image identity.
    if not isinstance(image, str) or not re.fullmatch(
        re.escape(plan["image_uri"].rsplit(":", 1)[0]) + r"@sha256:[0-9a-f]{64}", image
    ):  # Reject a mutable tag at the deployment boundary.
        raise CloudError(
            "Publish the committed image first; no verified image digest is recorded."
        )  # Make the remaining action explicit.
    environment = {
        "RAG_GCP_PROJECT": PROJECT,
        "CHROMA_MANIFEST_URI": MANIFEST_URI,
        "CHROMA_MANIFEST_GENERATION": str(MANIFEST_GENERATION),
    }  # Pin the startup restoration inputs.
    return [  # Return individual CLI arguments so shell quoting cannot change their meaning.
        "run",
        "deploy",
        plan["service_name"],  # Create or update only the explicitly selected labelled service.
        "--region",
        plan["region"],  # Keep the service in the selected team region.
        "--image",
        image,  # Deploy the immutable registry digest produced by the publish step.
        "--service-account",
        plan["service_account"],  # Give the running server the selected existing GCS-reading identity.
        "--no-allow-unauthenticated",
        "--invoker-iam-check",  # Require authenticated callers without granting new invoker roles.
        "--min-instances",
        "0",
        "--max-instances",
        "1",  # Use one demo snapshot instance and allow scale-to-zero when idle.
        "--cpu",
        "2",
        "--memory",
        "2Gi",  # Allocate bounded startup memory and CPU for the restored index.
        "--concurrency",
        "8",  # Bound simultaneous requests for this small demonstration.
        "--port",
        "8000",
        "--timeout",
        "300",  # Match Chroma's configured listener and a bounded request duration.
        "--command",
        "uv",  # Use the same locked environment as the local verified image.
        "--args",
        "run,--no-sync,python,-m,src.chroma_server,--restore-dir,/tmp/chroma-state/server",  # Restore the pinned snapshot before starting Chroma.  # noqa: E501
        "--set-env-vars",
        ",".join(
            f"{key}={value}" for key, value in environment.items()
        ),  # Supply artifact pins rather than a floating latest pointer.
        "--labels",
        f"landmarkers-component=chroma-http,landmarkers-owner={plan['owner']}",  # Identify this workload before a subsequent update.  # noqa: E501
        "--startup-probe",
        "httpGet.path=/api/v2/heartbeat,httpGet.port=8000,periodSeconds=10,timeoutSeconds=3,failureThreshold=24",  # Require the actual Chroma process to listen after restoration.  # noqa: E501
        "--format=json",  # Receive machine-readable deployment results without copying credentials into evidence.
    ]


class CloudWorkflow:  # Keep the selected local build, cloud plan, and provider operations together.
    def __init__(self, args):  # Resolve checkout-local files and the named gcloud configuration for this invocation.
        self.repo = Path(args.repo).resolve()  # Work in the user's selected integration checkout.
        self.state_path = self.repo / args.state  # Read the existing local stack selection.
        self.plan_path = self.repo / "var/chroma-http/cloud.json"  # Keep operational cloud state outside Git.
        self.configuration = args.configuration  # Use the existing team CLI login without replacing ADC.

    def gcloud(self, args, **kwargs):  # Apply the same team project and CLI configuration to every gcloud subprocess.
        return command(
            ["gcloud", *args, "--configuration", self.configuration, "--project", PROJECT, "--quiet"],
            cwd=self.repo,
            **kwargs,
        )  # Pin project/configuration and suppress interactive API-enablement prompts.

    def local_state(
        self, require_commit=False
    ):  # Revalidate source files, Docker labels, and local evidence before a cloud step.
        state = read_json(self.state_path)  # Load the selected local build record.
        if state.get("project") != PROJECT or not re.fullmatch(
            r"[a-z][a-z0-9-]{0,62}", state.get("owner", "")
        ):  # Require the same project and a valid service ownership label.
            raise CloudError(
                "Local stack project or ownership identity is invalid."
            )  # Stop before touching cloud resources.
        paths = source_selection(self.repo, state)  # Require current source bytes to match the selected build.
        image = state.get("image_id", "")  # Use the local immutable image ID, never a floating tag.
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):  # Require a completed local image build.
            raise CloudError(
                "No built image ID is recorded; complete the local build and verification first."
            )  # Avoid publishing an unintended image.
        metadata = json.loads(command(["docker", "image", "inspect", image], cwd=self.repo))[
            0
        ]  # Inspect the actual Docker image selected for publication.
        labels = metadata.get("Config", {}).get("Labels") or {}  # Read only non-secret source and ownership labels.
        if (
            metadata.get("Id") != image
            or labels.get(IMAGE_LABEL) != state["code_sha256"]
            or labels.get(OWNER_LABEL) != state["owner"]
        ):  # Verify identity independently of the state file.
            raise CloudError(
                "Docker image identity or source labels do not match the selected local build."
            )  # Refuse an image substitution.
        if not state.get("last_check") or not state.get(
            "restart_check"
        ):  # Require completed local acceptance checkpoints before any cloud publication.
            raise CloudError(
                "Run the local check and restart-check before configuring the cloud handoff."
            )  # Keep the user's remaining work explicit.
        validate_local_evidence(
            state, read_json(state["last_check"]), read_json(state["restart_check"])
        )  # Reject evidence from a different image or configuration.
        if require_commit:  # Cloud publication should identify committed source code.
            command(
                ["git", "ls-files", "--error-unmatch", "--", *paths], cwd=self.repo
            )  # Require every selected source file to be tracked.
            dirty = command(
                ["git", "status", "--porcelain", "--", *paths], cwd=self.repo
            )  # Inspect only this image's source inputs.
            if dirty.strip():  # Detect staged or unstaged code that is not in the recorded commit.
                raise CloudError(
                    "Commit the tested source files before publishing the cloud image."
                )  # Preserve a reviewable image-to-code relationship.
            state["source_commit"] = command(
                ["git", "rev-parse", "HEAD"], cwd=self.repo
            ).strip()  # Record the actual source commit for the published image.
        return state  # Return only a verified local selection.

    def plan(self, require_image=True):  # Load the saved destination and reject drift from the local tested image.
        plan = read_json(self.plan_path)  # Read the explicit cloud destination and identity.
        validate_image_uri(plan.get("image_uri", ""))  # Revalidate manually edited state before cloud mutations.
        validate_service_account(
            plan.get("service_account", "")
        )  # Keep the chosen runtime identity within the team project.
        validate_service_name(plan.get("service_name", ""))  # Reject malformed service paths.
        if (
            plan.get("project") != PROJECT or plan.get("region") != REGION
        ):  # Keep this helper's selected deployment boundary consistent.
            raise CloudError(
                "Cloud plan project or region differs from the prepared M3 configuration."
            )  # Require a deliberate code/configuration update.
        if require_image:  # Operational steps must still match the locally tested image.
            state = self.local_state()  # Verify the image and source before publication, deployment, or checking.
            if any(
                plan.get(key) != state.get(key) for key in ("owner", "image_id", "code_sha256")
            ):  # Detect a rebuild since cloud configuration.
                raise CloudError(
                    "Local image selection changed; rerun cloud configure, publish, and deploy for the new image."
                )  # Avoid attributing old cloud results to new code.
        return plan  # Return the validated selected cloud operation.

    def service(
        self, plan, allow_missing=False
    ):  # Read one Cloud Run service and distinguish absence from a permission failure.
        args = [
            "gcloud",
            "run",
            "services",
            "describe",
            plan["service_name"],
            "--region",
            plan["region"],
            "--configuration",
            self.configuration,
            "--project",
            PROJECT,
            "--quiet",
            "--format=json",
        ]  # Perform a read-only lookup of the exact service.
        result = subprocess.run(
            args, cwd=self.repo, capture_output=True, text=True, timeout=120
        )  # Preserve the distinction between not-found and denied access.
        if result.returncode:  # Inspect the provider's failure before deciding the resource is absent.
            missing = (
                "NOT_FOUND" in result.stderr or "Cannot find service" in result.stderr
            )  # Accept only explicit not-found diagnoses.
            if (
                allow_missing and missing and "PERMISSION_DENIED" not in result.stderr
            ):  # Never interpret a 403 as permission to create or overwrite.
                return None  # A new labelled service can be created by the later explicit deploy step.
            raise CloudError(
                f"Could not inspect the selected Cloud Run service: {result.stderr.strip()}"
            )  # Keep denied access actionable.
        service = json.loads(result.stdout)  # Read the service's actual configuration.
        validate_service(service, plan)  # Check the expected workload and owner labels.
        policy = json.loads(
            self.gcloud(
                ["run", "services", "get-iam-policy", plan["service_name"], "--region", plan["region"], "--format=json"]
            )
        )  # Inspect broad invoker grants without modifying them.
        validate_private_policy(policy)  # Require authenticated invocation at this boundary.
        return service  # Return the observed service definition.

    def configure(
        self, args
    ):  # Inspect the requested repository and runtime account before saving the deployment plan.
        state = self.local_state()  # Require the already built and source-bound local image.
        repository = validate_image_uri(args.image_uri)  # Select a real Artifact Registry repository.
        validate_service_account(args.service_account)  # Require an explicit existing runtime identity.
        validate_service_name(args.service_name)  # Check the chosen destination name.
        if args.region != REGION:  # Keep this small deployment recipe aligned with the selected region.
            raise CloudError(
                "This bundle targets us-central1; confirm a different region with the team before adapting it."
            )  # Prevent an accidental regional migration.
        repository_info = json.loads(
            self.gcloud(
                ["artifacts", "repositories", "describe", repository, "--location", args.region, "--format=json"]
            )
        )  # Confirm the repository exists without creating one.
        if repository_info.get("format") != "DOCKER":  # A package repository cannot receive this image.
            raise CloudError(
                "The selected Artifact Registry repository is not a Docker repository."
            )  # Report a concrete destination mismatch.
        account = json.loads(
            self.gcloud(["iam", "service-accounts", "describe", args.service_account, "--format=json"])
        )  # Confirm the selected service account exists.
        if (
            account.get("disabled") or account.get("email") != args.service_account
        ):  # Require an active identity with the exact requested email.
            raise CloudError(
                "The selected runtime service account is disabled or differs from the request."
            )  # Do not silently substitute another account.
        plan = {
            "status": "CLOUD_CONFIGURED",
            "configured_utc": now(),
            "project": PROJECT,
            "region": REGION,
            "service_name": args.service_name,
            "service_account": args.service_account,
            "image_uri": args.image_uri,
            "image_id": state["image_id"],
            "owner": state["owner"],
            "code_sha256": state["code_sha256"],
            "code_hashes": state["code_hashes"],
            "manifest": {"uri": MANIFEST_URI, "generation": MANIFEST_GENERATION},
            "cache_dir": state["cache_dir"],
        }  # Record the destination without including credentials.
        self.service(plan, allow_missing=True)  # Check any existing service's ownership and access settings now.
        write_json(self.plan_path, plan)  # Save the reviewable plan; this step does not publish or deploy.
        print(json.dumps(plan, indent=2, sort_keys=True))  # Show only non-secret selected identities.

    def publish(self):  # Push the tested committed image and record the immutable digest returned by Docker.
        plan = self.plan()  # Verify the destination still matches the tested local image.
        state = self.local_state(require_commit=True)  # Require committed source before uploading an image.
        print(
            f"Publishing selected image to {plan['image_uri']} ...", flush=True
        )  # Show the current operation while Docker uploads its layers.
        command(
            ["docker", "tag", plan["image_id"], plan["image_uri"]], cwd=self.repo
        )  # Attach the selected remote tag to this exact local image.
        command(
            ["docker", "push", plan["image_uri"]], cwd=self.repo, timeout=1800
        )  # Upload only the explicit image; Docker credential helpers handle authentication.
        metadata = json.loads(command(["docker", "image", "inspect", plan["image_uri"]], cwd=self.repo))[
            0
        ]  # Read the digest Docker recorded after the successful push.
        prefix = (
            plan["image_uri"].rsplit(":", 1)[0] + "@sha256:"
        )  # Restrict the digest lookup to the selected image repository.
        digests = [
            item for item in metadata.get("RepoDigests", []) if item.startswith(prefix)
        ]  # Ignore unrelated repository aliases on the same image.
        if (
            metadata.get("Id") != plan["image_id"]
            or len(digests) != 1
            or not re.fullmatch(re.escape(prefix) + r"[0-9a-f]{64}", digests[0])
        ):  # Require one actual immutable published identity.
            raise CloudError(
                "Push finished but Docker did not record one matching repository digest; inspect the image before deploying."  # noqa: E501
            )  # Do not invent an image digest from a tag.
        plan.update(
            status="IMAGE_PUBLISHED",
            published_utc=now(),
            published_image=digests[0],
            source_commit=state["source_commit"],
        )  # Bind the uploaded artifact to the selected source commit.
        for key in (
            "service_url",
            "revision",
            "deployed_utc",
            "http_verification",
        ):  # Invalidate later checkpoints if publication was repeated.
            plan.pop(key, None)  # Require the published image to be deployed and queried again.
        write_json(self.plan_path, plan)  # Record publication only after the image digest is known.
        print(
            json.dumps({key: plan[key] for key in ("status", "published_image", "source_commit")}, indent=2)
        )  # Report image and source identities without noisy build logs.

    def deployed_identity(
        self, plan, service
    ):  # Match the ready revision, traffic, runtime account, and artifact pins to the plan.
        ready = service.get("status", {})  # Inspect the actual deployed service state.
        if not any(
            item.get("type") == "Ready" and str(item.get("status")).lower() == "true"
            for item in ready.get("conditions", [])
        ):  # Require a ready revision rather than merely successful submission.
            raise CloudError(
                "The selected Cloud Run service is not ready; inspect its revision logs."
            )  # Preserve a deployment failure as a failure.
        revision = ready.get("latestReadyRevisionName")  # Select the revision that actually became ready.
        if (
            not revision or ready.get("latestCreatedRevisionName") != revision
        ):  # Reject an older ready revision behind a failed new deployment.
            raise CloudError(
                "The newest Cloud Run revision has not become ready."
            )  # Avoid reporting an old deployment as the new result.
        current = json.loads(
            self.gcloud(["run", "revisions", "describe", revision, "--region", REGION, "--format=json"])
        )  # Resolve the immutable revision's image and runtime settings.
        spec = current.get("spec", {})  # Read this revision's actual container configuration.
        containers = spec.get("containers", [])  # Require the single-container service prepared by this helper.
        if (
            len(containers) != 1
            or containers[0].get("image") != plan["published_image"]
            or spec.get("serviceAccountName") != plan["service_account"]
        ):  # Detect an image or identity drift.
            raise CloudError(
                "The ready revision's image or runtime identity differs from the selected plan."
            )  # Do not attribute another workload's result to this image.
        environment = {
            item["name"]: item.get("value") for item in containers[0].get("env", [])
        }  # Inspect only explicit non-secret artifact pins.
        if environment.get("CHROMA_MANIFEST_URI") != MANIFEST_URI or environment.get(
            "CHROMA_MANIFEST_GENERATION"
        ) != str(
            MANIFEST_GENERATION
        ):  # Require the same pinned startup artifact.
            raise CloudError(
                "The ready revision does not restore the selected pinned manifest."
            )  # Reject an unversioned or different artifact handoff.
        traffic = [
            item for item in ready.get("traffic", []) if item.get("percent", 0) > 0
        ]  # Check where ordinary service requests will go.
        if (
            len(traffic) != 1 or traffic[0].get("percent") != 100 or traffic[0].get("revisionName") != revision
        ):  # Avoid querying a traffic split or older revision accidentally.
            raise CloudError(
                "The service URL is not routing 100% of requests to the selected ready revision."
            )  # Keep verification bound to one deployed image.
        url = ready.get("url", "")  # Use the provider-returned service URL, never guess it from the service name.
        parsed = urlsplit(url)  # Validate the endpoint before sending an identity token.
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.endswith(".run.app")
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.port not in (None, 443)
        ):  # Require the actual managed HTTPS origin.
            raise CloudError(
                "Cloud Run returned an unexpected service URL."
            )  # Prevent sending a token to an unrelated endpoint.
        return url.rstrip("/"), revision  # Return a concrete endpoint and revision for evidence.

    def deploy(self):  # Deploy the selected digest and record readiness while leaving database-query proof pending.
        plan = self.plan()  # Require the configured source and image selection.
        arguments = deploy_arguments(plan)  # Require an immutable published image before any cloud mutation.
        self.service(plan, allow_missing=True)  # Check destination ownership and privacy immediately before deployment.
        print(
            f"Deploying {plan['service_name']} in {REGION}; startup restores the pinned snapshot ...", flush=True
        )  # Explain the work performed while Cloud Run becomes ready.
        self.gcloud(
            arguments, timeout=1800
        )  # Publish one explicit private Cloud Run revision with the chosen runtime account.
        service = self.service(plan)  # Re-read the resource and its IAM policy after deployment.
        url, revision = self.deployed_identity(
            plan, service
        )  # Verify the image, artifact pins, runtime identity, readiness, and routing.
        anonymous_status = check_anonymous_rejection(
            url
        )  # Check actual anonymous access in addition to service-level IAM bindings.
        plan.update(
            status="CLOUD_DEPLOYED_QUERY_PENDING",
            deployed_utc=now(),
            service_url=url,
            revision=revision,
            anonymous_http_status=anonymous_status,
        )  # Distinguish deployment from a successful database query.
        plan.pop("http_verification", None)  # Require a fresh query after this deployment.
        write_json(self.plan_path, plan)  # Save only the actual observed deployed identities.
        print(
            json.dumps({key: plan[key] for key in ("status", "service_url", "revision", "published_image")}, indent=2)
        )  # Provide Nick's prospective HTTPS endpoint.

    def check(self):  # Verify the private deployed database using the current developer identity.
        plan = self.plan()  # Require the tested local client image to match the deployment plan.
        service = self.service(plan)  # Recheck service ownership and authentication before transmitting credentials.
        url, revision = self.deployed_identity(
            plan, service
        )  # Bind the upcoming query to the actual deployed revision.
        if url != plan.get("service_url") or revision != plan.get(
            "revision"
        ):  # Require a fresh deploy record after a resource change.
            raise CloudError(
                "The service changed since the recorded deployment; inspect and redeploy the selected image before checking."  # noqa: E501
            )  # Avoid inheriting another revision's evidence.
        print(
            f"Checking authenticated Chroma retrieval at {url} ...", flush=True
        )  # Show the endpoint being tested without printing credentials.
        anonymous_status = check_anonymous_rejection(url)  # Require the service to remain private at verification time.
        account = self.gcloud(
            ["config", "get-value", "account"]
        ).strip()  # Record the configured CLI account label; credential overrides can change the effective principal.
        cache = (
            Path(plan["cache_dir"]).expanduser().resolve()
        )  # Reuse the local MiniLM model cache for query embedding.
        cache.mkdir(parents=True, exist_ok=True)  # Allow the first verification to download its embedding model once.
        evidence_dir = (
            self.repo / "var/chroma-http/cloud-checks" / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        )  # Keep each completed check distinct.
        evidence_dir.mkdir(parents=True, exist_ok=False)  # Avoid overwriting prior verification evidence.
        with tempfile.TemporaryDirectory(
            prefix=".identity-", dir=self.plan_path.parent
        ) as temporary:  # Keep the short-lived token in an ignored private directory only while needed.
            token_path = (
                Path(temporary) / "id-token"
            )  # Mount a token file instead of exposing the value in command arguments.
            token = self.gcloud(
                ["auth", "print-identity-token"], secret_output=True
            ).strip()  # Capture the current developer's identity token without printing it.
            if len(token.split(".")) != 3 or any(
                character.isspace() for character in token
            ):  # Reject malformed output before a network request.
                raise CloudError(
                    "gcloud did not return a usable identity token."
                )  # Avoid writing unrelated command output to a credential file.
            descriptor = os.open(
                token_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
            )  # Make the token readable only by this operating-system user.
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:  # Close the file before Docker reads it.
                handle.write(token)  # Retain the token only for the authenticated verification process.
            del token  # Avoid retaining an unnecessary additional reference after writing the mounted file.
            mounts = [
                (token_path, "/credentials/id-token", True),
                (cache, "/tmp/rag-home/.cache/chroma", False),
                (evidence_dir, "/evidence", False),
            ]  # Grant the probe only its token, embedding cache, and small output directory.
            args = [
                "docker",
                "run",
                "--rm",
                "--user",
                f"{os.getuid()}:{os.getgid()}",
                "--env",
                "HOME=/tmp/rag-home",
                "--env",
                "XDG_CACHE_HOME=/tmp/rag-home/.cache",
                "--env",
                "UV_CACHE_DIR=/tmp/uv-cache",
            ]  # Run as the same local user with writable caches and without mounting ADC or the index.
            for source, destination, readonly in mounts:  # Add explicit narrowly scoped filesystem mounts.
                if "," in str(source):  # Docker's mount syntax cannot safely represent an unescaped comma here.
                    raise CloudError(
                        "Move the checkout/cache to a path without commas before the Docker probe."
                    )  # Report a local path issue before creating a container.
                args += [
                    "--mount",
                    f"type=bind,src={source},dst={destination}" + (",readonly" if readonly else ""),
                ]  # Keep token access read-only inside the container.
            args += [
                plan["image_id"],
                "uv",
                "run",
                "--no-sync",
                "python",
                "-m",
                "src.chroma_http_check",
                "--host",
                urlsplit(url).hostname,
                "--port",
                "443",
                "--ssl",
                "--id-token-file",
                "/credentials/id-token",
                "--output",
                "/evidence/http-check.json",
            ]  # Query Chroma's actual HTTPS API with the matching local embedding runtime.
            command(
                args, cwd=self.repo, timeout=900
            )  # Require every strict count, dimension, and retrieval check to pass.
        result = read_json(
            evidence_dir / "http-check.json"
        )  # Read the checker's actual output after the credential file has been removed.
        if result.get("status") != "CHROMA_HTTP_VERIFIED":  # Reject a partial or unexpected checker record.
            raise CloudError(
                "The cloud query did not produce completed HTTP verification evidence."
            )  # Preserve the remaining integration boundary.
        current_service = self.service(
            plan
        )  # Re-read the service after the query so an intervening deployment cannot inherit this result.
        if self.deployed_identity(plan, current_service) != (
            url,
            revision,
        ):  # Require the same image, artifact, runtime identity, URL, and revision after the probe.
            raise CloudError(
                "The Cloud Run service changed during the query check; rerun against the selected deployment."
            )  # Leave the old plan unverified rather than attributing the query to another revision.
        result.update(
            service_url=url,
            revision=revision,
            published_image=plan["published_image"],
            source_commit=plan["source_commit"],
            manifest=plan["manifest"],
            anonymous_http_status=anonymous_status,
            caller_account=account,
            caller_scope="Developer-authenticated probe container; Nick's deployed caller and full application request remain separate checks",  # noqa: E501
        )  # Bind the network result to deployment and source identity without overclaiming caller integration.
        write_json(evidence_dir / "http-check.json", result)  # Retain the completed, non-secret cloud evidence.
        plan.update(
            status="CLOUD_CHROMA_HTTP_VERIFIED",
            checked_utc=now(),
            http_verification=str(evidence_dir / "http-check.json"),
        )  # Record success only after live remote retrieval passes.
        write_json(self.plan_path, plan)  # Preserve the current cloud checkpoint.
        print(
            json.dumps(result, indent=2, sort_keys=True)
        )  # Show safe verification evidence and the remaining caller boundary.

    def collect(self):  # Export only validated cloud results and non-secret deployment identities into Git evidence.
        plan = self.plan()  # Require the current local source/image to match the recorded cloud deployment.
        if plan.get("status") != "CLOUD_CHROMA_HTTP_VERIFIED" or not plan.get(
            "http_verification"
        ):  # Require a completed remote query before preparing a successful handoff.
            raise CloudError(
                "Run the cloud check successfully before collecting cloud evidence."
            )  # Avoid presenting a successful deployment as a verified database query.
        result = read_json(
            plan["http_verification"]
        )  # Read only the exact result selected by the successful cloud checker.
        keys = (
            "service_url",
            "revision",
            "published_image",
            "source_commit",
            "manifest",
        )  # Bind the saved query to the selected deployment and artifact.
        if result.get("status") != "CHROMA_HTTP_VERIFIED" or any(
            result.get(key) != plan.get(key) for key in keys
        ):  # Reject old or unrelated verification evidence.
            raise CloudError(
                "Saved cloud query evidence belongs to a different deployment; rerun cloud check."
            )  # Keep the handoff tied to the observed configuration.
        service = self.service(
            plan
        )  # Recheck resource ownership and private invocation settings before sharing evidence.
        url, revision = self.deployed_identity(
            plan, service
        )  # Ensure the service still selects the tested image and manifest.
        if (url, revision) != (
            plan["service_url"],
            plan["revision"],
        ):  # Do not transfer an old query's success onto a replacement revision.
            raise CloudError(
                "The cloud service changed after verification; rerun cloud check before collecting evidence."
            )  # Make evidence freshness explicit.
        folder = (
            self.repo
            / "docs/evidence/milestone3/chroma-http"
            / ("cloud-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
        )  # Create a small shareable evidence increment.
        folder.mkdir(parents=True, exist_ok=False)  # Keep earlier handoffs intact.
        selected = (
            "status",
            "project",
            "region",
            "service_name",
            "service_account",
            "service_url",
            "revision",
            "published_image",
            "source_commit",
            "image_id",
            "code_sha256",
            "code_hashes",
            "manifest",
            "deployed_utc",
            "checked_utc",
            "anonymous_http_status",
        )  # Exclude local credential paths, caches, and logs.
        write_json(
            folder / "cloud-deployment.json", {key: plan[key] for key in selected if key in plan}
        )  # Preserve actual cloud and source identities without secrets.
        write_json(
            folder / "http-check.json", result
        )  # Copy the completed remote heartbeat, counts, dimension, and retrieval result.
        (
            folder / "README.md"
        ).write_text(  # Write a short evidence README describing what the recorded cloud check proves.
            "# Private Chroma Cloud Run verification\n\n"  # Label this folder as a private Cloud Run database verification record.  # noqa: E501
            "The selected Cloud Run revision served the pinned RAG snapshot and passed an authenticated Chroma HTTP query check.\n\n"  # Describe the artifact restoration and authenticated query that actually passed.  # noqa: E501
            "The probe used the recorded developer identity. Nick's deployed caller and the complete `/analyze` request remain separate checks. "  # Keep the developer probe distinct from the teammate workload and full application flow.  # noqa: E501
            "Anonymous heartbeat access was rejected during the recorded deployment/query checks. "  # Record that privacy was checked with an anonymous request.  # noqa: E501
            "The raw Chroma API supports writes for authorized callers; this workflow performs read-only queries against a versioned demo snapshot.\n\n"  # Explain that the raw API permits writes even though this workflow only queries it.  # noqa: E501
            "These records demonstrate deployment and retrieval boundaries, not retrieval relevance or model quality.\n",  # Avoid treating a transport check as a relevance or prediction-quality evaluation.  # noqa: E501
            encoding="utf-8",  # Use a consistent text encoding for the committed handoff README.
        )  # Explain the scope alongside the machine-readable results.
        print(f"CHROMA_CLOUD_HANDOFF_READY: {folder}")  # Show the exact folder to review and commit.


def main():  # Parse one explicit cloud operation and report failures with a nonzero exit code.
    parser = argparse.ArgumentParser(description=__doc__)  # Describe the optional explicit cloud workflow.
    parser.add_argument("--repo", default=".")  # Use the integration checkout from the current working directory.
    parser.add_argument("--state", default="var/chroma-http/state.json")  # Read the local stack's selected build.
    parser.add_argument(
        "--configuration", default="landmarkers-team"
    )  # Reuse the user's existing team gcloud configuration.
    commands = parser.add_subparsers(dest="step", required=True)  # Require one deliberate operation per invocation.
    configure = commands.add_parser(
        "configure"
    )  # Prepare and verify a concrete cloud destination without creating resources.
    configure.add_argument("--image-uri", required=True)  # Require the team's actual Artifact Registry image location.
    configure.add_argument("--service-account", required=True)  # Require the chosen existing runtime identity.
    configure.add_argument(
        "--service-name", default="landmarkers-chroma-m3"
    )  # Offer a clear service name while allowing an explicit alternative.
    configure.add_argument("--region", default=REGION)  # Show the selected region in the reviewable plan.
    for step in (
        "publish",
        "deploy",
        "check",
        "collect",
        "status",
    ):  # Keep mutations, verification, and evidence collection separate.
        commands.add_parser(step)  # Expose each explicit checkpoint in --help.
    args = parser.parse_args()  # Read commands without loading credentials or contacting cloud services.
    workflow = CloudWorkflow(args)  # Resolve local paths and the existing CLI configuration.
    try:  # Present failures as a useful terminal message instead of an opaque traceback.
        if args.step == "configure":  # Preparation records selected identities only.
            workflow.configure(args)  # Validate the existing repository and service account.
        elif args.step == "status":  # Read the latest recorded checkpoint without claiming a fresh cloud check.
            print(
                json.dumps(
                    (
                        read_json(workflow.plan_path)
                        if workflow.plan_path.exists()
                        else {"status": "CLOUD_NOT_CONFIGURED"}
                    ),
                    indent=2,
                    sort_keys=True,
                )
            )  # Keep status inspection read-only.
        else:  # Execute only the explicitly selected mutation or live check.
            getattr(workflow, args.step)()  # Run publish, deploy, or check in the documented order.
    except (
        CloudError,
        OSError,
        ValueError,
        subprocess.TimeoutExpired,
    ) as exc:  # Preserve failed operations and their diagnostic context.
        print(f"STOP: {exc}", file=sys.stderr)  # Report a concise corrective boundary.
        raise SystemExit(1)  # Keep shell pipefail and subsequent command blocks honest.


if __name__ == "__main__":  # Keep import-based focused tests free of cloud operations.
    main()  # Run the selected optional cloud step.
