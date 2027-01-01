# Example team: Platform Engineering

Sample docs for thoth's first test case. Acme, its services, and its `acmectl` tool are made up. The Argo CD, Argo Rollouts, and GitHub commands are real. Only `docs/` is meant to be ingested. This page is for people.

## Tricky on purpose

Real docs are messy, so these are too:

| Trap | Where | What a good answer does |
|---|---|---|
| **Outdated, and says so** | `deploys/deploy-pipeline-jenkins.md` | Uses the current pipeline page. The warning is only at the top, so a chunk from the middle looks current. thoth still gets this wrong (see "Who approves a production deploy?"). |
| **Outdated, and doesn't say so** | `on-call/on-call-handbook.md` (2025) and `on-call/on-call-guide.md` (2026) | Uses the newer page. Only the dates tell them apart. |
| **Nearly the same page, dangerous to mix up** | `runbooks/restart-redis-staging.md` and `runbooks/restart-redis-production.md` | Uses the right environment, or asks which one. |
| **Needs two pages** | See [the questions](#questions-to-try) | Combines them. |
| **Answer is in a table or code block** | `on-call/incident-severity.md`, `access/requesting-access.md` | Keeps the row or command intact. |
| **Not in the docs** | See the last two of [the questions](#questions-to-try) | Says it doesn't know. |

## Questions to try

[questions.toml](questions.toml) has 17 questions, with the pages and facts a right answer needs. `make eval` asks them all and scores the answers.
