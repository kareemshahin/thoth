# On-call guide

_Last updated: 2026-07-28 · Owner: Platform Engineering_

This is how on-call works for the platform team. Product teams run their own rotations, and most of them follow the same rules.

## The rotation

- A shift lasts **one week**. It starts and ends on **Tuesday at 10:00 Pacific**.
- There are two people: a **primary**, who gets paged first, and a **secondary**, who backs them up.
- Last week's secondary becomes this week's primary, so they already know what's going on.

## When you're paged

- Acknowledge the page within **5 minutes**, at any hour.
- If the primary hasn't responded after 10 minutes, PagerDuty pages the secondary. After 20 minutes, it pages the engineering manager.
- Decide how serious it is using [Incident severity](incident-severity.md), then follow [Incident response](incident-response.md).

## Handing over

Meet for 15 minutes on Tuesday. The person finishing covers:

- incidents that are still open, and any that might come back
- alerts that fired without needing action, so we can fix or delete them
- risky changes planned for the week

## Swapping shifts

Find someone to swap with, then change it in PagerDuty yourself. You don't need approval. Do it at least a day ahead if you can.

## After a bad night

If you were paged between 22:00 and 06:00, start late the next day or take the morning off. Tell the team in Slack. You don't need to ask.
