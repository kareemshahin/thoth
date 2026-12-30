# Rolling back a release

_Last updated: 2026-09-22 · Owner: Platform Engineering_

If a release is hurting customers, roll back first and find the cause later.

## Before you roll back

Check whether the release included a database migration. A rollback changes the code, but **it does not undo migrations**. If the release removed or renamed a column, the old code may not work with the new database. Read [Database migrations](database-migrations.md#rolling-back) first.

## Roll back

```bash
acmectl rollback checkout
```

This returns both production clusters to the previous release at the same time. It skips the canary and takes about 3 minutes.

To go back further, name the version. We keep the last 10 releases:

```bash
acmectl releases checkout
acmectl rollback checkout --to v482
```

## After you roll back

- Automatic deploys to staging carry on, but promoting to production is paused for that service. Turn it back on with `acmectl resume checkout` once the fix is ready.
- Post in `#incidents` with the service, the bad version, and what you saw.
- Revert the change on `main`. Otherwise the next deploy ships it again.

## Permission denied

Rolling back needs the same `deployer` role as promoting. If you don't have it during an incident, ask the platform on-call to run the command for you, or use emergency access. See [Requesting access](../access/requesting-access.md#emergency-access).
