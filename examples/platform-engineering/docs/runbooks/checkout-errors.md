# Runbook: checkout error rate is high

_Last updated: 2027-01-01 · Owner: Ordering_

**Alert:** `CheckoutErrorRateHigh` fires when more than 1% of checkout requests fail for 5 minutes. Checkout is tier 1, so treat this as a SEV1 until you know otherwise.

## 1. Was there a deploy in the last hour?

```bash
argocd app history checkout-prod-west
argocd app history payments-prod-west
```

If so, [roll it back](../deploys/rollbacks.md). Don't wait until you're sure. Check for a database migration first.

## 2. Is it the payment provider?

Look at the **Payments** dashboard. If errors are coming from the provider, there is nothing to roll back. Turn on the backup provider, which takes effect in about a minute:

```bash
acmectl flag set payments.use_backup_provider true
```

The backup provider charges higher fees, so turn it off again when the main one recovers.

## 3. Is it the database or Redis?

- **Database connections above 180 out of 200:** `checkout` has probably scaled up too far. Lower `maxReplicas` to 15 in `deploy-config`. Argo CD undoes changes made with `kubectl`.
- **Redis errors in the logs:** page the platform on-call. Don't restart Redis yourself.

## 4. Still failing?

Page the Payments on-call as well, and hand the coordination to an incident commander. See [Incident response](../on-call/incident-response.md).
