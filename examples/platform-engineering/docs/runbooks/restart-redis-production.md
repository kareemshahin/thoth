# Runbook: restart Redis in production

_Last updated: 2026-08-25 · Owner: Platform Engineering_

**This page is for `prod-west` and `prod-east`.** For staging, see [Restart Redis in staging](restart-redis-staging.md).

The shared Redis holds customers' carts and sessions. In production it has one primary and two replicas. **Never restart the primary directly.** Doing so empties every open cart, as in the [August 2026 incident](../postmortems/2026-08-redis-restart.md).

## Before you start

- Page the secondary on-call, so that two people are present.
- Do one cluster at a time.
- Avoid the lunch and dinner peaks, 11:00 to 14:00 and 17:00 to 21:00 local time, unless Redis is already down.

## Steps

1. Restart the replicas one at a time, and wait for each to catch up:

   ```bash
   acmectl redis restart-replica 1 --cluster prod-west
   acmectl redis restart-replica 2 --cluster prod-west
   acmectl redis status --cluster prod-west   # both should say "in sync"
   ```

2. Make a replica the new primary. Connections drop for about 5 seconds, and services reconnect by themselves:

   ```bash
   acmectl redis failover --cluster prod-west
   ```

3. Restart the old primary, which is now a replica.
4. Watch the **Carts** dashboard for 10 minutes before you start on the other cluster.

## If the failover doesn't work

Stop, and don't restart anything else. Open a SEV1, because checkout is at risk.
