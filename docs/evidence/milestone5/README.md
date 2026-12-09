# Milestone 5 evidence

## Kubernetes scaling

- [Completed GKE 1 → 2 → 1 demonstration](gke-scale-20261209T024303Z.txt): scale-up reached two Ready pods. The script then stopped because the local release bundle's Git SHA did not match the checkout. Manual scale-down restored one Ready pod; the commands and resulting state are recorded in the log.

The earlier completed run supplies the full scaling demonstration. The rerun records the current cluster action and its limitation without representing the stopped script as a successful end-to-end verification.

## Main-merge deployment

Commit `1b3a5a7` started the CI → publish → deploy path on a push to `main`. The Deploy release to GKE job failed before applying Kubernetes resources: `gke-gcloud-auth-plugin` invoked `gcloud config config-helper`, which reported no active CLI account. The toolchain now activates the GitHub OIDC credential with `gcloud auth login --cred-file` and checks `config-helper` before deployment. Local shell syntax and credential-handoff checks passed; a new GitHub run is needed to demonstrate a successful rollout and record its deployed SHA.
