# High CPU Alert

Triggered when CPU utilization on any application node exceeds 85% for more than
5 minutes. This runbook walks through diagnosis and remediation.

## Symptoms

- PagerDuty alert: `CPU > 85% on node <hostname>`
- Slow response times reported by users or uptime monitor
- Load average in `top` or `htop` significantly above number of CPU cores
- Kubernetes pod may be throttled (`kubectl top pods` shows high CPU)

## Triage

### Confirm severity

Check how many nodes are affected:

```bash
kubectl top nodes
```

- 1 node: likely a runaway process — follow single-node diagnosis
- Multiple nodes: possible traffic spike or batch job — check deployment history first

### Check recent deployments

```bash
kubectl rollout history deployment/<service-name>
git log --oneline -10
```

If a deployment happened within the last 30 minutes, that is the most likely cause.
Proceed to rollback if service health is degraded.

## Diagnosis

### Identify the top CPU consumers

On the affected node:

```bash
top -b -n 1 | head -20
```

Or using `ps`:

```bash
ps aux --sort=-%cpu | head -15
```

### Check for runaway worker processes

For Python/Gunicorn services:

```bash
ps aux | grep gunicorn
```

For Java services, check thread dumps:

```bash
jstack <pid> | grep -A 5 "RUNNABLE"
```

### Check for CPU-intensive database queries

```sql
SELECT pid, query, cpu_user_ms, cpu_sys_ms
FROM pg_stat_activity
JOIN pg_stat_bgwriter ON true
WHERE state = 'active'
ORDER BY cpu_user_ms DESC
LIMIT 10;
```

### Check Kubernetes resource limits

```bash
kubectl describe pod <pod-name> | grep -A 4 "Limits"
```

If there are no CPU limits set, a single pod can starve the node.

## Resolution

### Restart the runaway process

If a single PID is consuming excessive CPU:

```bash
kill -SIGTERM <pid>
```

Wait 30 seconds. If the process does not exit gracefully:

```bash
kill -SIGKILL <pid>
```

### Scale out horizontally

If the issue is load-driven (not a bug), add replicas:

```bash
kubectl scale deployment/<service-name> --replicas=<current+2>
```

Monitor CPU after scaling:

```bash
watch kubectl top pods
```

### Roll back a bad deployment

```bash
kubectl rollout undo deployment/<service-name>
kubectl rollout status deployment/<service-name>
```

Confirm the rollback is complete before closing the alert.

### Enable CPU limits on the pod

Edit the deployment manifest and add resource limits:

```yaml
resources:
  requests:
    cpu: "250m"
  limits:
    cpu: "1000m"
```

Apply the change:

```bash
kubectl apply -f deployment.yaml
```

## Escalation

- If CPU does not drop below 70% within 15 minutes of the above steps, escalate to the service owner
- If the affected service is customer-facing and error rate exceeds 5%, declare a P1 incident
- Add a postmortem ticket if the root cause was a code change or missing resource limits
