# Autoscaling

_Last updated: 2026-07-09 · Owner: Platform Engineering_

Autoscaling adds pods when a service is busy and removes them when it's quiet. We recommend it for every tier 1 service.

## Turning it on

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: checkout
spec:
  minReplicas: 3
  maxReplicas: 20
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
```

- **`minReplicas`** can't be lower than the minimum in [Kubernetes conventions](conventions.md#replicas).
- **70% CPU** is a good target for most services. Go lower if yours starts slowly.
- Remove `replicas` from the deployment. If both are set, every deploy resets the number of pods.

## It isn't scaling

- **The target shows `<unknown>`.** The container has no CPU request, so there is nothing to compare usage with. See [CPU and memory](resource-requests.md).
- **It's stuck at the maximum.** Raise `maxReplicas`, but check the database first. Each pod opens up to 10 connections, and a service's database allows 200.
- **It scales too late.** New nodes take about 3 minutes to join. For a planned spike, such as a big promotion, raise `minReplicas` the day before.
