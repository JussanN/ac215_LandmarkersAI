# Research Desk

The Research Desk serves the proposal form and linked chat. Its Python API sends each live proposal to the orchestrator, saves the result for that browser session, and uses that result to answer follow-up questions. The browser code lives in `ui/`.

## Start and stop the UI

Run these commands from the **repository root** in WSL, Linux, or Windows Git Bash. First-time setup requires Docker with Compose v2, Python 3, the Google Cloud CLI, and an authorized Google account with application default credentials. [Team setup and troubleshooting](../../docs/milestone4/research-desk/TEAM_RUN.md)

```bash
bash scripts/m4-compose.sh up -d
```

Open [the Research Desk](http://127.0.0.1:18100/) once the launcher returns. The launcher starts the Desk, orchestrator, property resolver and RAG service together. Live predictions and generated answers can incur cloud charges.

| Task | Command from the repository root |
| --- | --- |
| Show container status | `bash scripts/m4-compose.sh status` |
| Check health and retrieval without sending a live proposal | `bash scripts/m4-compose.sh check` |
| Follow service logs | `bash scripts/m4-compose.sh logs` |
| Stop the stack and preserve its named volumes | `bash scripts/m4-compose.sh down` |

## Where to make a change

| File or directory | Purpose |
| --- | --- |
| `app.py` | FastAPI routes for the pages, proposal analysis, saved results and chat. Manages the session cookie and calls the orchestrator. |
| `context.py` | Converts the orchestrator response into a saved snapshot of the proposal, prediction and sources. Holds results and conversation turns in memory. |
| `council.py` | Runs Quick Answer and Research Council, validates model replies and their citations, and implements the scripted demo chat. |
| `grounded_fallback.py` | Builds a response from the saved result and its available sources when a live answer is incomplete. |
| `precedents.py` | Builds the comparison shown for each proposal from its retrieved permits. Also loads the archived hearing examples for their own page. |
| `sample.json` | Saved 17 King Street analysis used by demo mode. |
| `data/walton-avenue.json`, `data/door-case.json` | Curated 711 Walton Avenue and 249 Church Street hearings, with recorded outcomes and sources. The optional **Historical examples** page displays these. Live permit comparisons come from the current proposal’s retrieval results. |
| `ui/index.html`, `ui/main.js` | Main proposal form, validation, submission and result display. |
| `ui/chat.html`, `ui/chat.js` | Linked research chat page, suggested questions and follow-up answers. |
| `ui/precedents.js`, `ui/precedent-example.html`, `ui/precedent-example.js` | Render retrieved permit comparisons and the separate historical examples page. |
| `ui/door-check.html`, `ui/door-check.js` | Run and export the two live 420 West 45th Street walkthrough cases. |
| `ui/common.js`, `ui/styles.css` | Shared browser helpers and page styling. |
| `tests/` | Python tests for gateway behavior, model responses and precedents, plus the browser walkthrough. |
| `Dockerfile`, `.dockerignore` | Define the service image and which local files are excluded from its build context. |
| `pyproject.toml`, `uv.lock` | Declare Python dependencies and pin their resolved versions for repeatable installs. |
| `__init__.py` | Marks the Research Desk as an importable Python package. |
