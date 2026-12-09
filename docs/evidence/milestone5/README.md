# Milestone 5 evidence

## Kubernetes scaling

- [Completed GKE 1 → 2 → 1 demonstration](gke-scale-20261203T033445Z.txt): commands, Ready pod counts, and private/public route results at both replica counts.
- [December 8 rerun and recovery](gke-scale-20261209T024303Z.txt): scale-up reached two Ready pods. The script then stopped because the local release bundle's Git SHA did not match the checkout. Manual scale-down restored one Ready pod; the commands and resulting state are recorded in the log.

The earlier completed run supplies the full scaling demonstration. The rerun records the current cluster action and its limitation without representing the stopped script as a successful end-to-end verification.

## Main-merge deployment

The local `deploy-app.yaml` now runs its CI → publish → deploy path on every push to `main`; `deployment/README.md` describes that trigger. The workflow YAML parses and `git diff --check` passes. These edits are uncommitted, so there is no new GitHub Actions run or deployed SHA to cite yet. Add those results here after the change is merged.
