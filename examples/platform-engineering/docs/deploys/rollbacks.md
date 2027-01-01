# Rolling back a release

_Last updated: 2027-01-01 · Owner: Platform Engineering_

If a release is hurting customers, roll back first and find the cause later. You roll back by reverting the promotion in `deploy-config`. Argo CD does the rest.

## Before you roll back

Check whether the release included a database migration. A rollback changes the code, but **it does not undo migrations**. If the release removed or renamed a column, the old code may not work with the new database. Read [Database migrations](database-migrations.md#rolling-back) first.

## Roll back

1. Find the promotion you want to undo:

   ```bash
   gh pr list --repo acme/deploy-config --state merged --search "promote checkout"
   ```

2. Open a pull request that reverts it, using its number:

   ```bash
   gh pr revert 1234 --repo acme/deploy-config
   ```

3. Merge the new pull request. Rollbacks don't need a review.
4. During a [deploy freeze](deploy-freezes.md), automatic syncs are off, so start it yourself:

   ```bash
   argocd app sync checkout-prod-west checkout-prod-east
   ```

5. Wait until both clusters are healthy:

   ```bash
   argocd app wait checkout-prod-west checkout-prod-east --health
   ```

A rollback takes about 3 minutes after you merge it. Going back to one of the last 3 releases skips the canary.

## Don't use `argocd app rollback`

Argo CD refuses it while automatic sync is on, and it's on for all our apps. Git would still list the bad version anyway. Always revert in `deploy-config`.

## After you roll back

- Revert the change on `main` in the service's own repository too. Otherwise the next promotion ships it again.
- Post in `#incidents` with the service, the bad version, and what you saw.

## Permission denied

Rolling back needs the same `deployer` role as promoting, both to merge in `deploy-config` and to run `argocd app sync` on a production app. If you don't have it during an incident, ask the platform on-call to run the commands for you, or use emergency access. See [Requesting access](../access/requesting-access.md#emergency-access).
