# Primary references checked while implementing the adapters

- Google Gen AI Python SDK: https://googleapis.github.io/python-genai/
- Gemini embedding model: https://ai.google.dev/gemini-api/docs/models/gemini-embedding-001
- Gemini embedding API: https://ai.google.dev/api/embeddings
- Vertex embedding requests: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/embeddings/get-text-embeddings
- Structured output limits: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/control-generated-output
- Chroma collection configuration: https://docs.trychroma.com/docs/collections/configure
- LPC official rules download: https://www.nyc.gov/assets/lpc/downloads/pdf/Rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf
- LPC rules/resources landing page: https://www.nyc.gov/site/lpc/applications/rules-guides.page

Checked 2026-10-10. Installed package versions are pinned in uv.lock. The code
requests explicit query/document embedding tasks, output dimensionality and
normalizes vectors before handing embeddings to Chroma. It does not use Chroma's
default embedding model. A single text is sent per embedding request for
compatibility with Vertex's gemini-embedding-001 input limitation.

The synthesis model default is the model identifier in the teammate snapshot,
not an assertion of access in every project/region. Change it in .env when the
team's authorized provider/model availability requires that.

## Structured output compatibility — 0.2.2 (2026-10-11)

The user's live Vertex request with `gemini-3.1-flash-lite` returned HTTP 400
`INVALID_ARGUMENT` when given the full Pydantic `Answer` response schema.
A controlled retry with the same saved prompt, model, client and temperature
succeeded after replacing only the provider schema with a compact explicit
schema. The returned answer also passed the unchanged local `Answer` validation
and citation-structure checks. The exact offending schema constraint was not
isolated; do not assume every length constraint is unsupported.

`build_response_schema()` now sends the tested compact schema: all five answer
fields are required, empty top-level arrays are allowed, and claim fields and
enums are retained. Length constraints and extra-field rejection remain enforced
locally by `Answer`; `validate_answer()` still checks evidence IDs and types.
The prompt and embedding/index behavior are unchanged by this correction.

The successful diagnostic is evidence for this generation request, not proof of
retrieval quality or full Docker/team integration. Rerun the service pipeline
after applying the update to collect an actual service response and trace.

## Portable Chroma container — 0.2.3 (2026-10-11)

In the user's local amd64 environment, the pulled `chromadb/chroma:1.5.9` image
contained an empty `/usr/bin/dumb-init`, including after a new pull. The cause of
that image-specific result was not established. Running the installed Chroma CLI
from the successfully built RAG image in a separate container recovered the
service. The user then completed a 0.2.2 container pipeline and API run with 349
real rule chunks and Gemini using the base, recovery and Vertex override files.

The default Compose file now gives both `chroma` and `rag` their own build
definition using the same Dockerfile and lockfile. Chroma runs via
`/app/.venv/bin/chroma run --host 0.0.0.0 --port 8000 --path /data`. Docker supplies
the init process (`init: true`); this configuration does not use the affected
prebuilt image's `dumb-init`. Chroma's HTTP heartbeat health check controls the
RAG startup dependency. RAG's health check uses `/health`; `/ready` remains the
separate index check.

The project name, loopback ports and named-volume destinations are unchanged.
The 0.2.3 configuration removes the dependency on an ignored recovery override or
a previously built image tag. After the static checks, the user verified its
source-built Chroma container, real Docker pipeline and API on their machine.
See [LIVE_ACCEPTANCE_v023.md](LIVE_ACCEPTANCE_v023.md) for the recorded version,
run/index identities and unresolved semantic finding. Docker remains unavailable
in the implementation environment; this is user-side runtime evidence.

Primary references checked 2026-10-11:

- [Chroma CLI server and persistence options](https://docs.trychroma.com/docs/cli/run)
- [Compose build, entrypoint, init, healthcheck and healthy dependencies](https://docs.docker.com/reference/compose-file/services/)
- [Compose one-off run command](https://docs.docker.com/reference/cli/docker/compose/run/)
- [Compose explicit service builds](https://docs.docker.com/reference/cli/docker/compose/build/)

The documented first-build/update procedure explicitly builds `chroma` and then
`rag` before the pipeline command. Docker's build reference supports naming multiple
services and describes their default project/service tags. The run reference
documents `--build` and dependency startup, but does not explicitly settle the
fresh dependent-image build case here. This package therefore does not rely on
that implicit behavior or claim to have runtime-tested it. After image setup,
the `pipeline` command still executes all Person 2 processing stages in one run.

## Automated grounding review — 0.2.4 (2026-10-12)

This release reuses the existing Google Gen AI client and structured-output
mechanism for a second call that reviews a nonempty generated draft. Local
coverage and cited-quote checks, plus a bounded property-identity guard, constrain
what can be retained. Failed items are withheld; technical review failure exposes
no generated claims. Retained text is not rewritten. The source, embedding,
index, Chroma and dependency versions do not change.

The reviewer is another fallible model call, not a supported-semantic-proof API.
`grounding_review` continues to require manual review and reports
`semantic_verification=false`. Stage usage is recorded separately before
aggregation. Fake-provider tests exercise the guard/filter/failure contract, not
a real-world faithfulness benchmark. See
[GROUNDING_UPDATE_v024.md](GROUNDING_UPDATE_v024.md) for the motivating live v0.2.3
audit and the v0.2.4 live check that still needs the user's credentials/environment.
