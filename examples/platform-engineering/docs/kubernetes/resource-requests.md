# CPU and memory

_Last updated: 2026-06-18 · Owner: Platform Engineering_

Every container must set a CPU request, a memory request, and a memory limit. CI rejects manifests without them.

## What to set

- **Memory:** set the limit equal to the request. A container that goes over its limit is killed (`OOMKilled`), so leave about 25% above its normal peak.
- **CPU request:** what the service uses at normal load.
- **CPU limit:** don't set one. CPU limits slow a container down even when the node has CPU to spare. That caused most of our unexplained latency in 2025.

```yaml
resources:
  requests:
    cpu: 250m
    memory: 512Mi
  limits:
    memory: 512Mi
```

If you're not sure, start with `100m` CPU and `256Mi` of memory, then adjust after a week using the **Right-sizing** dashboard in Grafana.

## Maximums

One pod can request up to **4 CPUs and 8 GiB of memory**. For more, open a `PLAT` ticket that includes a graph of current usage. Requests are usually approved within two business days.

## Java services

Java doesn't always notice the container's memory limit. Set `-XX:MaxRAMPercentage=75` so the heap leaves room for everything else.
