# Deploy freezes

_Last updated: 2027-01-01 · Owner: Platform Engineering_

A freeze means no promotions to production. Staging deploys carry on as usual. All times are Pacific.

## Weekly freeze

From **Friday 15:00 to Monday 08:00**. Restaurants are busiest at the weekend, and fewer of us are around to fix things.

## Holiday freezes

| Holiday | Starts | Ends |
|---|---|---|
| Thanksgiving 2026 | 20 November | 1 December |
| Year end 2026 | 18 December | 4 January 2027 |

## Exceptions

- **Rollbacks are always allowed.** You never need permission to undo a bad release.
- **Fixes for a SEV1 or SEV2 incident** can go out during a freeze. The incident commander approves them in the incident channel.
- **Security patches** rated critical can go out with approval from the platform on-call.

Anything else waits, including fixes for SEV3 incidents.

Once you have approval, put the incident or ticket number in the promotion pull request, merge it, and start the sync yourself:

```bash
argocd app sync checkout-prod-west checkout-prod-east
```

## How Argo CD enforces a freeze

A sync window blocks automatic syncs, but allows manual ones. If you merge a promotion during a freeze, the app stays `OutOfSync`, and Argo CD deploys it when the freeze ends. Platform Engineering keeps the windows in `deploy-config`. This is the weekly one:

```yaml
syncWindows:
  - kind: deny
    schedule: "0 15 * * 5" # Friday 15:00
    duration: 65h # until Monday 08:00
    timeZone: America/Los_Angeles
    applications: ["*-prod-*"]
    manualSync: true # approved fixes and rollbacks
```
