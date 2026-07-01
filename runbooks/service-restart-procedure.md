# Service Restart Procedure

Safe procedure for restarting microservices in production. Always follow these
steps to minimize downtime and avoid data loss.

## When to Restart

Restart a service only when:

- The service is unresponsive and does not recover after 2 minutes
- Memory usage exceeds the configured limit and the pod is OOMKilled
- You have just applied a config change that requires a restart
- On-call escalation explicitly instructs a restart

Do NOT restart if the service is degraded but still handling traffic — prefer a
rolling restart to avoid full downtime.

## Pre-Restart Checks

### Verify current service health

```bash
kubectl get pods -n <namespace> -l app=<service-name>
kubectl describe pod <pod-name> -n <namespace>
```

Note the number of currently healthy replicas. You need at least one healthy replica
at all times for customer-facing services.

### Drain in-flight requests

For stateful services (workers, queue consumers), pause the consumer first:

```bash
# RabbitMQ consumer pause (example)
curl -u guest:guest -X DELETE http://rabbitmq:15672/api/consumers/<consumer-tag>
```

Wait for `queue depth = 0` before restarting the consumer pods.

### Notify the team

Post in `#ops-alerts` Slack channel:

```
[Restart] Restarting <service-name> in <env> at <time>. Reason: <reason>.
Expected downtime: <rolling / ~30s>. Contact: <your-name>
```

## Rolling Restart (Preferred)

A rolling restart replaces pods one at a time — zero downtime for services with
multiple replicas.

```bash
kubectl rollout restart deployment/<service-name> -n <namespace>
```

Monitor the rollout:

```bash
kubectl rollout status deployment/<service-name> -n <namespace>
```

The rollout is complete when the command exits with `successfully rolled out`.

### Verify health after rolling restart

```bash
kubectl get pods -n <namespace> -l app=<service-name>
```

All pods should show `Running` status and `1/1` ready containers.

Check application logs for errors:

```bash
kubectl logs -l app=<service-name> -n <namespace> --since=2m
```

## Full Restart (Last Resort)

Only use a full restart if the rolling restart is stuck or the service has a single
replica with no redundancy.

```bash
kubectl scale deployment/<service-name> --replicas=0 -n <namespace>
# Wait for all pods to terminate
kubectl get pods -n <namespace> -l app=<service-name>
kubectl scale deployment/<service-name> --replicas=<original-count> -n <namespace>
```

This causes a hard downtime window. Confirm with your team lead before proceeding.

## Post-Restart Verification

### Functional smoke test

Run the smoke test suite against the restarted service:

```bash
pytest tests/smoke/ -v --env=production
```

### Check error rate in Grafana

Open the service dashboard and verify:

- Error rate returns to baseline (< 1% for most services)
- P95 latency is within SLA bounds
- No new alerts firing

### Update the incident ticket

Add a comment to the active incident with:

1. Time of restart
2. Outcome (success / failure)
3. Next steps if still degraded

## Escalation

- If the service does not come up healthy within 5 minutes post-restart, escalate to the service owner
- If the restart causes a cascade failure in dependent services, declare a P1 incident
- If you had to perform a full restart during peak hours, a postmortem is required
