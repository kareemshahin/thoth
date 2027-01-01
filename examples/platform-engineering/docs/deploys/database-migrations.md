# Database migrations

_Last updated: 2027-01-01 · Owner: Platform Engineering_

Argo CD runs migrations as a job before the new version starts (a `PreSync` hook). If the job fails, the deploy stops and the old version keeps running. During the canary, old and new code run side by side, so **every migration must work with both**.

## Expand, then contract

Never change or remove something in one step. Split it up:

1. **Expand.** Add the new column or table. It must be nullable or have a default.
2. **Migrate.** Release code that writes to both the old and new places, and copy the existing data over.
3. **Switch.** Release code that only uses the new one.
4. **Contract.** Remove the old one in a separate release.

Wait **at least 7 days** between steps 3 and 4. That way, any release you might need to roll back to still finds the column it expects. This rule came out of the [March 2026 checkout outage](../postmortems/2026-03-checkout-outage.md).

## Rolling back

Reverting a promotion never undoes a migration. What that means depends on the step:

| The release you want to undo... | Safe to roll back? |
|---|---|
| Added a column or table (expand) | Yes. The old code ignores it. |
| Changed code only (migrate, switch) | Yes. |
| Removed or renamed something (contract) | **No**, not to a version that still uses it. |

If a contract migration has already run and you have to go back past it, don't roll back. Either fix the problem in a new release, or first add the column back and restore its data from the nightly backup. Page the platform on-call for help with a restore.

## Large tables

On tables with more than 10 million rows, adding an index the normal way blocks writes. Use `CREATE INDEX CONCURRENTLY`, and copy data in batches of 5,000 rows or fewer.
