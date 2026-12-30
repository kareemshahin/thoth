# Example team: Platform Engineering

Sample docs for thoth's first test case. Acme, its services, and its `acmectl` tool are made up. Only `docs/` is meant to be ingested. This page is for people.

## Tricky on purpose

Real docs are messy, so these are too:

| Trap | Where | What a good answer does |
|---|---|---|
| **Outdated, and says so** | `deploys/deploy-pipeline-jenkins.md` | Uses the current pipeline page. The warning is only at the top, so a chunk from the middle looks current. thoth still gets this wrong (see "Who approves a production deploy?"). |
| **Outdated, and doesn't say so** | `on-call/on-call-handbook.md` (2025) and `on-call/on-call-guide.md` (2026) | Uses the newer page. Only the dates tell them apart. |
| **Nearly the same page, dangerous to mix up** | `runbooks/restart-redis-staging.md` and `runbooks/restart-redis-production.md` | Uses the right environment, or asks which one. |
| **Needs two pages** | See the questions below | Combines them. |
| **Answer is in a table or code block** | `on-call/incident-severity.md`, `access/requesting-access.md` | Keeps the row or command intact. |
| **Not in the docs** | See the last two questions | Says it doesn't know. |

## Questions to try

| Question | Expected answer | Pages |
|---|---|---|
| How do I roll back checkout? | `acmectl rollback checkout`, after checking for a migration | `deploys/rollbacks` |
| How long do I have to acknowledge a page? | 5 minutes (not 15) | `on-call/on-call-guide` |
| When does the on-call shift change? | Tuesday at 10:00 Pacific (not Monday at 09:00) | `on-call/on-call-guide` |
| Who approves a production deploy? | Nobody, but you need the `deployer` role (Jenkins needed approval) | `deploys/deploy-pipeline` |
| How do I restart Redis in production? | Restart the replicas, fail over, then restart the old primary. Never restart the primary directly. | `runbooks/restart-redis-production` |
| My pod was OOMKilled. What should I do? | Raise the memory limit and request together, and check for a leak | `runbooks/crashloopbackoff`, `kubernetes/resource-requests` |
| Can I ship a fix on Saturday if order confirmations are delayed? | Yes. That's a SEV2, so the incident commander can approve it during the weekend freeze. | `on-call/incident-severity`, `deploys/deploy-freezes` |
| My last release dropped a column. Can I roll it back? | Not to a version that uses the column. Fix forward, or restore the column first. | `deploys/database-migrations`, `deploys/rollbacks` |
| I get "permission denied" on a rollback during an incident. What now? | Ask the platform on-call, or give yourself emergency access for 1 hour (SEV1 or SEV2 only) | `deploys/rollbacks`, `access/requesting-access` |
| Why do we wait 7 days before dropping a column? | The March 2026 checkout outage | `deploys/database-migrations`, `postmortems/2026-03-checkout-outage` |
| How long does a rollback take? | About 3 minutes (not 20) | `deploys/rollbacks` |
| Do I need approval to swap an on-call shift? | No. Find someone, then change it in PagerDuty yourself. | `on-call/on-call-guide` |
| How much extra are we paid for being on call? | Not in the docs | None |
| How do I set up a VPN? | Not in the docs. They mention needing one, but not how to set it up. | None |
