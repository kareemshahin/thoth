# Incident severity

_Last updated: 2026-05-12 · Owner: Platform Engineering_

Severity depends on how customers are affected, not on how hard the problem is to fix. If you're torn between two levels, pick the more serious one. You can lower it later.

| Level | What it means | Examples | Who responds | Updates |
|---|---|---|---|---|
| **SEV1** | Customers can't order or pay | Checkout is down; a whole region is unreachable | Page on-call now, day or night, and assign an incident commander | Every 30 minutes |
| **SEV2** | Ordering works, but something important is broken or slow | Order confirmations are delayed; checkout takes 10 seconds | Page on-call now, day or night, and assign an incident commander | Every hour |
| **SEV3** | A small problem, or one with an easy workaround | One report fails; an admin page is slow | Open a ticket, and fix it during business hours | In the ticket |

## Changing the level

The incident commander can raise or lower the severity at any time. Post the change and the reason in the incident channel.

## Postmortems

Every SEV1 and SEV2 needs a postmortem within **5 business days**. They're optional for a SEV3.
