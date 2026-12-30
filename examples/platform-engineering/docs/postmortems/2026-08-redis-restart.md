# Postmortem: carts lost after a Redis restart, 19 August 2026

_Severity: SEV2 · Duration: 22 minutes · Owner: Platform Engineering_

## Summary

The primary Redis in `prod-west` was restarted directly while an engineer was fixing a memory alert. That emptied about 11,000 open carts. Customers could still order, but they had to fill their carts again.

## Timeline (Pacific)

| Time | What happened |
|---|---|
| 18:10 | An alert fires: Redis memory in `prod-west` is above 90%. |
| 18:16 | On-call searches the docs for "restart redis" and follows the first result. At the time, one page covered both environments, and the staging steps came first. |
| 18:18 | The primary restarts, and every cart in `prod-west` is lost. |
| 18:25 | Support reports customers with empty carts. |
| 18:40 | Memory is back to normal, and new carts are saving correctly. |

## Why it happened

- One page mixed the staging and production steps.
- Nothing stopped a direct restart of the primary.
- It happened during the dinner peak, when the most carts were open.

## What we changed

- There are now separate pages for [staging](../runbooks/restart-redis-staging.md) and [production](../runbooks/restart-redis-production.md).
- We added `acmectl redis failover`, which moves to a replica without losing data.
- Production restarts now need two people.
- `redis-shared` got 50% more memory, and the alert now fires at 75%.
