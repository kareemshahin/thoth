# Secrets

_Last updated: 2026-06-30 · Owner: Platform Engineering_

Passwords, API keys, and certificates live in Vault. Never put them in git, in a ticket, or in Slack.

## Adding a secret

Store it at `secret/<team>/<service>/<environment>`:

```bash
vault kv put secret/ordering/checkout/staging STRIPE_KEY=...
```

Then list it in your service's `secrets.yaml`. It's copied into Kubernetes every **15 minutes**.

## Changing a secret

Pods only read secrets when they start. After the copy has happened, restart your service so it picks up the new value:

```bash
kubectl rollout restart deployment/checkout -n ordering
```

## Rotation

- Rotate every secret at least every **90 days**. The Vault dashboard shows what's due.
- Database passwords rotate by themselves, and you don't need to restart anything.

## If a secret leaks

1. **Rotate it straight away.** Do this before you clean up the leak. Deleting a commit doesn't help, because someone may already have a copy.
2. Page the security on-call.
3. Check the logs for use of the old value.

Treat anything pushed to git as leaked, even in a private repository and even if you removed it seconds later.
