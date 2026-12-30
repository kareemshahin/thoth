# Deploying with Jenkins

> **Deprecated.** Jenkins was switched off in February 2026. Use the [current deploy pipeline](deploy-pipeline.md).

_Last updated: 2025-05-14 · Owner: Platform Engineering_

Services deploy to production through a shared Jenkins job.

## Deploying to production

1. Merge your change and wait for the `build-and-test` job to go green.
2. Open the `deploy-production` job in Jenkins and pick your service and build number.
3. Ask in `#platform-help` for approval. Someone from Platform Engineering has to approve every production deploy.
4. Once approved, press **Deploy**. The new version goes to `prod-west` and `prod-east` at the same time.

A deploy takes about 15 minutes. There is no canary, so watch your error rate closely.

## Rolling back

Open the `deploy-production` job, find the last build that worked, and press **Rebuild**. You need approval for this as well. A rollback takes about 20 minutes, because the image is built again from scratch.

## Common problems

- **The job is stuck in the queue.** Jenkins runs one production deploy at a time. Wait for the current one, or ask in `#platform-help`.
- **The deploy fails with `ImagePullBackOff`.** The registry password on the Jenkins worker has expired. Ask Platform Engineering to renew it.
