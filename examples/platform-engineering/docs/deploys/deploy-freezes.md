# Deploy freezes

_Last updated: 2026-10-01 · Owner: Platform Engineering_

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

Anything else waits, including fixes for SEV3 incidents. `acmectl promote` refuses to run during a freeze. Once you have approval, add `--override-freeze` with the incident or ticket number.
