# Postmortem: checkout outage, 11 March 2026

_Severity: SEV1 · Duration: 47 minutes · Owner: Ordering_

## Summary

A checkout release removed a database column that the previous version still used. Orders with a discount code started failing on every pod that hadn't been updated yet. Rolling back made it worse, because it put the old version, which needed the column, back everywhere. About 2,900 orders failed.

## Timeline (Pacific)

| Time | What happened |
|---|---|
| 12:04 | Release `v431` is promoted. Its migration drops `orders.discount_code`, then the canary starts. |
| 12:09 | `CheckoutErrorRateHigh` fires. Orders with a discount code are failing on the old version, `v430`. |
| 12:15 | On-call rolls back to `v430`. |
| 12:18 | Errors go up, not down. The only version that worked without the column is gone. |
| 12:31 | The team finds the missing column. |
| 12:44 | The column is added back, and its data is restored from the nightly backup. |
| 12:51 | Checkout is healthy again. |

## Why it happened

- The release switched the code and removed the column **at the same time**.
- The rollback command gave no warning that the release included a migration.
- The canary didn't stop the rollout, because it only watches the new version. The errors came from the old one.

## What we changed

- Columns can only be removed at least 7 days after the code stops using them. See [Database migrations](../deploys/database-migrations.md).
- The rollback page now says to check for migrations first.
- Done in January 2027: rolling back is now a pull request, and its template asks whether the release included a migration.
