# Incident response

_Last updated: 2026-05-12 · Owner: Platform Engineering_

What to do from the first page until the postmortem.

## 1. Start the incident

In `#incidents`, run `/incident new` and pick a [severity](incident-severity.md). This creates a channel and a timeline, and pages the right people.

## 2. Pick an incident commander

For a SEV1 or SEV2, one person coordinates and doesn't debug. They decide what to try, post updates, and approve emergency deploys. It's the primary on-call by default. Hand it over as soon as someone else joins, so that the primary can work on the fix.

## 3. Stop the damage

Get customers working again before you look for the cause. In order:

1. Undo the most recent change. See [Rolling back a release](../deploys/rollbacks.md).
2. Turn off the broken feature with a flag.
3. Move traffic to the healthy region: `acmectl traffic shift --to prod-east`.

## 4. Keep people informed

Post updates in the incident channel as often as the severity requires, even when nothing has changed. The support team turns them into messages for customers, so leave out jargon.

## 5. Close it

The incident is over when customers have been fine for 30 minutes. Run `/incident close`, then schedule the postmortem.

## Postmortems

We look for what made the mistake possible, not who made it. Every action item needs an owner and a date.
