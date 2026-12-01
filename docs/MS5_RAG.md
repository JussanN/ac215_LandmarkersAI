# Verify Liam’s RAG service on GKE

Use the private RAG service to check a deployment before opening the booth. The public Research Desk check in [MS5_ACCEPTANCE.md](MS5_ACCEPTANCE.md) covers the longer path through prediction, report, and chat.

In a terminal connected to the team’s GKE cluster, start a loopback tunnel. Leave it running during this check.

```bash
kubectl config current-context
kubectl -n landmarkers-ms5 rollout status deployment/rag-service --timeout=15m
kubectl -n landmarkers-ms5 port-forward service/rag-service 18001:8001
```

In a second terminal at the repository root, run this command with Python 3.12.

```bash
python3 scripts/ms5_rag_check.py \
  --output "var/ms5/evidence/rag-$(date -u +%Y%m%dT%H%M%SZ).json"
```

The command checks the observed build ID, version, and count twice, once through `GET /health` and once through `POST /retrieve`. It asks about window replacement and requires both a rule citation and a permit docket. It also verifies that the response identifies generation as skipped. Stop the tunnel with Ctrl+C afterward.

The expected index comes from the team's checked-in restore receipt. It contains **21,127 records** from build `rag-20261101-174719-62c46847`. That figure describes the pinned MS4 artifact. Use the new, timestamped output for MS5 evidence. If the team intentionally releases a different index, update the deployment pin and pass its matching producer-verified restore receipt with `--receipt`. Changing an expected count alone can mask a deployment mistake.

| Symptom | What to check |
|---|---|
| Pod fails before readiness | Inspect `kubectl -n landmarkers-ms5 logs deployment/rag-service --tail=100`. Check the manifest URI, object generation, and bucket-read identity. |
| Health passes and first retrieval times out | Chroma may need to download the query embedding model on a new pod. Check pod egress and logs, then rerun. |
| Retrieval passes, report is skipped in the public app | Check the classifier status on the same analysis. The orchestrator can retain evidence when prediction is unavailable. |
| Retrieval passes, report or quick review fails | Check the Gemini model ID, project, location, quota, and runtime identity for the service making that call. Quick review also needs the Research Desk identity. |
