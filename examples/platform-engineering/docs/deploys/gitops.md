# GitOps with Argo CD

_Last updated: 2027-01-01 · Owner: Platform Engineering_

What runs in our clusters is whatever the `deploy-config` repository says. To change something, you change Git, and Argo CD makes the cluster match. Nobody deploys by hand.

## Where things live

Each service has one folder in `acme/deploy-config`:

| Folder | What's in it |
|---|---|
| `checkout/base` | Everything the environments share |
| `checkout/staging` | The version and settings for `staging` |
| `checkout/production` | The version and settings for `prod-west` and `prod-east` |

Argo CD has one app per cluster for each service: `checkout-staging`, `checkout-prod-west`, and `checkout-prod-east`. Code stays in the service's own repository.

## Changes made by hand are undone

Argo CD puts back anything you change with `kubectl edit` or `kubectl scale`, usually within seconds. This is called self-healing. Make the change in `deploy-config` instead. That includes replicas, memory limits, and environment variables.

Restarting pods is fine, because it doesn't change what's in Git.

## Checking an app

```bash
argocd app get checkout-prod-west    # version, sync status, and health
argocd app diff checkout-prod-west   # what differs between Git and the cluster
```

| Status | Meaning | What to do |
|---|---|---|
| `Synced` and `Healthy` | The cluster matches Git, and it works | Nothing |
| `OutOfSync` | Git has a change that isn't in the cluster yet | Wait a minute. If it stays, check for a [deploy freeze](deploy-freezes.md) |
| `Progressing` | A rollout is running | Wait for the canary to finish |
| `Degraded` | The new version isn't healthy, or its canary failed | [Roll it back](rollbacks.md) |
| Sync failed | Kubernetes rejected the change, or a migration failed | Read the error in `argocd app get` |
