# Runbook: pod in CrashLoopBackOff

_Last updated: 2026-08-27 · Owner: Platform Engineering_

`CrashLoopBackOff` means a container keeps exiting and Kubernetes is waiting longer each time before restarting it. It's a symptom, so the job is to find out why the container exits.

## 1. Find the reason

```bash
kubectl describe pod <pod> -n <team>     # look at "Last State" and "Events"
kubectl logs <pod> -n <team> --previous  # logs from the run that crashed
```

## 2. Match it

| What you see | Likely cause | What to do |
|---|---|---|
| `OOMKilled`, exit code 137 | It went over its memory limit | Raise the limit and the request together. If memory climbs steadily, look for a leak. |
| `Error`, exit code 1, just after a deploy | A bug or missing setting in the new version | [Roll back](../deploys/rollbacks.md), then read the logs |
| `CreateContainerConfigError` | A secret or config map doesn't exist | Check the secret name and path in [Secrets](../access/secrets.md) |
| Killed after "Liveness probe failed" | The probe is too strict, or it checks a dependency | See [Health checks](../kubernetes/conventions.md#health-checks) |

## 3. If many services are crashing

One service crashing is that team's problem. If several teams' pods are crashing at once, suspect the cluster, `redis-shared`, or Vault, and page the platform on-call.
