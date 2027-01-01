# Platform overview

_Last updated: 2027-01-01 · Owner: Platform Engineering_

Acme makes online ordering software for restaurants. Platform Engineering runs the shared infrastructure that product teams build on, so they can ship without managing servers.

## What we run

- **Kubernetes clusters.** There are three: `staging`, `prod-west`, and `prod-east`. Every service runs in all three.
- **The deploy pipeline.** GitHub Actions builds and tests, and Argo CD deploys whatever is in the `deploy-config` repository. See [Deploy pipeline](deploys/deploy-pipeline.md) and [GitOps with Argo CD](deploys/gitops.md).
- **Shared data stores.** Each service has its own Postgres database. All services share one Redis per cluster, called `redis-shared`.
- **Secrets, access, and observability.** Vault, the Access Portal, and Grafana.

Product teams own their services, including alerts, dashboards, and on-call for them.

## Service tiers

| Tier | Meaning | Services |
|---|---|---|
| 1 | Customers can't order without it | `checkout`, `payments`, `menu` |
| 2 | Ordering works, but something is degraded | `notifications`, `loyalty`, `search` |
| 3 | Internal only | `reports`, `admin` |

## Getting help

- **Questions:** ask in `#platform-help`. We answer within one business day.
- **Something is broken in production:** page the platform on-call through PagerDuty. Don't rely on Slack for this.
- **Bigger requests**, such as a new data store: open a ticket in the `PLAT` project. We review them every Wednesday.
