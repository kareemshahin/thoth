# Requesting access

_Last updated: 2027-01-01 · Owner: Platform Engineering_

Access to clusters and tools goes through the **Access Portal**, at `access.acme.example`.

## Roles

| Role | What you can do | Who gets it |
|---|---|---|
| `viewer` | Read logs, dashboards, and pod status everywhere | Every engineer, from day one |
| `developer` | Change anything in your team's staging namespace | Every engineer, from day one |
| `deployer` | Approve, promote, and roll back your team's services in production | On request |
| `platform-admin` | Change anything, in any cluster | Platform Engineering only |

## Asking for a role

1. Open the Access Portal and choose **Request role**.
2. Pick the role and your team, and say why you need it.
3. Your manager approves it. For `deployer`, you also need to finish the 20-minute deploy training.

It usually takes **one business day**. Roles expire after 6 months, and the portal emails you two weeks before that.

## Emergency access

During a SEV1 or SEV2, you can give yourself `deployer` without waiting for approval:

```bash
acmectl access emergency --incident INC-1234
```

It lasts for **1 hour**. Everything you do is logged, and Platform Engineering reviews it the next day. It doesn't work without an open incident.

## Direct shell access

Nobody has a standing shell into production pods. If you need one, the platform on-call can open a session for you and stay on the call.
