# Deploy pipeline

_Last updated: 2027-01-01 · Owner: Platform Engineering_

Every service deploys the same way: GitHub Actions builds it, a pull request in `deploy-config` releases it, and Argo CD rolls it out. New to this? Start with [GitOps with Argo CD](gitops.md).

## From merge to production

1. **Merge your code to `main`.** GitHub Actions runs the tests, builds an image, and pushes it to the registry.
2. **Staging.** GitHub Actions puts the new version in `checkout/staging` in `deploy-config`. Argo CD deploys it, then the service's smoke tests run.
3. **Promote.** When you're happy with staging, open the promotion pull request:

   ```bash
   gh workflow run promote.yaml --repo acme/deploy-config -f service=checkout
   ```

   It copies the version from `checkout/staging` to `checkout/production`.
4. **Get it approved and merge it.** See [Who approves a production deploy](#who-approves-a-production-deploy).
5. **Canary.** Argo CD starts the rollout. The new version gets 10% of traffic in both production clusters for 15 minutes.
6. **Full rollout.** If the canary is healthy, the new version gets the rest of the traffic.

A normal deploy takes about 20 minutes from merging the promotion to finished.

## Who approves a production deploy

Someone else on your own team, who has the `deployer` role, approves the promotion pull request. You don't need approval from Platform Engineering. To get the role, see [Requesting access](../access/requesting-access.md).

There are also times when nobody should deploy: see [Deploy freezes](deploy-freezes.md).

## When the canary fails

Argo Rollouts stops the rollout by itself if the canary's error rate goes above 2%, or if its p95 latency is 50% worse than the current version. Traffic goes back to the old version, and the author gets a message in Slack.

Customers are safe at that point, but Git still lists the new version, so the app shows as `Degraded`. Revert the promotion to clear it: see [Rolling back a release](rollbacks.md).

The canary only sees 10% of traffic for 15 minutes, so it can miss problems in rarely used features. Watch your dashboards after the full rollout too.

## Watching a deploy

```bash
argocd app get checkout-prod-west
kubectl argo rollouts get rollout checkout -n ordering --context prod-west --watch
```

To stop a canary that looks bad, without waiting for the checks:

```bash
kubectl argo rollouts abort checkout -n ordering --context prod-west
```

Do the same for `prod-east`, then revert the promotion.
