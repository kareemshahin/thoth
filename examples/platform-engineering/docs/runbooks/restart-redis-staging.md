# Runbook: restart Redis in staging

_Last updated: 2026-08-25 · Owner: Platform Engineering_

**This page is for `staging` only.** For production, see [Restart Redis in production](restart-redis-production.md). The steps are very different.

Restart the shared Redis when it's stuck, out of memory, or not accepting connections. In staging it's a single pod, and nobody depends on the data in it.

## Steps

1. Tell people in `#platform-help`, because every team's staging environment will be affected for about a minute.
2. Restart it:

   ```bash
   kubectl --context staging rollout restart statefulset/redis-shared -n data
   ```

3. Wait for it to come back:

   ```bash
   kubectl --context staging rollout status statefulset/redis-shared -n data
   ```

You can do this at any time, and you don't need anyone's approval. Carts and sessions in staging will be empty afterwards, which is expected.
