# Kubernetes conventions

_Last updated: 2026-08-11 · Owner: Platform Engineering_

These rules apply to every service in every cluster. A policy check in CI enforces the ones marked **required**.

## Names and namespaces

- Each team has one namespace, named after the team: `ordering`, `payments`, `growth`. **Required.**
- Name a deployment after its service, with no team or environment in it: `checkout`, not `ordering-checkout-prod`.
- Don't create anything in the `default` namespace. **Required.**

## Labels

Every workload needs these labels. **Required.**

| Label | Example | Used for |
|---|---|---|
| `app` | `checkout` | Dashboards and logs |
| `team` | `ordering` | Paging the right people, and cost reports |
| `tier` | `1` | Alert urgency and eviction order |

## Health checks

- **Readiness probe: required.** It decides whether a pod gets traffic. It should fail when the pod can't serve requests, for example before it has connected to its database.
- **Liveness probe: optional.** It restarts a pod that is stuck. Never check a dependency in it. If the database goes down, every pod restarts at once and makes things worse.
- **Startup probe:** use one if the service takes more than 30 seconds to start.

## Replicas

- At least **2 replicas** in each production cluster. **Required.**
- Tier 1 services need at least **3**.
- One replica is fine in staging.
- Add a PodDisruptionBudget with `maxUnavailable: 1`, so that node upgrades don't take the service down.

## Shutting down

Kubernetes sends `SIGTERM` and waits 30 seconds before killing a pod. Stop taking new requests, finish the ones in progress, then exit. If you need longer, raise `terminationGracePeriodSeconds`, up to 120.

## Images

- Use the version tag that CI creates. The `latest` tag is blocked. **Required.**
- Pull only from Acme's registry. Images from elsewhere have to be mirrored first: ask in `#platform-help`.
- Don't run as root. **Required.**
