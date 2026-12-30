# Deploy pipeline

_Last updated: 2026-09-22 · Owner: Platform Engineering_

Every service deploys the same way: GitHub Actions builds it, and Argo CD rolls it out.

## From merge to production

1. **Merge to `main`.** GitHub Actions runs the tests, builds an image, and pushes it to the registry.
2. **Staging.** Argo CD deploys the new image to `staging` automatically, then runs the service's smoke tests.
3. **Promote.** When you're happy with staging, run:

   ```bash
   acmectl promote checkout
   ```

4. **Canary.** The new version gets 10% of `prod-west` traffic for 15 minutes.
5. **Full rollout.** It then goes to all of `prod-west`, and to `prod-east` 30 minutes later.

A normal deploy takes about an hour from promotion to finished.

## When the canary fails

The rollout stops by itself if the canary's error rate goes above 2%, or if its p95 latency is 50% worse than the current version. Traffic goes back to the old version, and the author gets a message in Slack. Nothing needs rolling back in that case.

The canary only sees 10% of traffic for 15 minutes, so it can miss problems in rarely used features. Watch your dashboards after the full rollout too.

## Watching a deploy

```bash
acmectl status checkout          # versions running in each cluster
acmectl status checkout --watch  # follow a rollout
```

## Who can deploy

Promoting to production needs the `deployer` role. See [Requesting access](../access/requesting-access.md). There are also times when nobody should deploy: see [Deploy freezes](deploy-freezes.md).
