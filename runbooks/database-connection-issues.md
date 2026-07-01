# Database Connection Issues

This runbook covers PostgreSQL connection pool exhaustion, timeout errors, and
idle connection buildup. Follow the steps in order.

## Symptoms

- Application logs show `too many connections` or `FATAL: remaining connection slots are reserved`
- `pg_stat_activity` shows hundreds of idle connections
- API response times degrade or requests start failing with 500 errors
- Health check endpoint reports database unhealthy

## Diagnosis

### Check active connection count

Connect to the database and run:

```sql
SELECT count(*), state
FROM pg_stat_activity
WHERE datname = 'your_db_name'
GROUP BY state;
```

Compare the result against `max_connections` (default 100):

```sql
SHOW max_connections;
```

If active + idle connections exceed 80% of `max_connections`, proceed to resolution.

### Identify long-running queries

```sql
SELECT pid, now() - pg_stat_activity.query_start AS duration, query, state
FROM pg_stat_activity
WHERE (now() - pg_stat_activity.query_start) > interval '5 minutes'
  AND state != 'idle';
```

### Check connection pooler status

If PgBouncer is in use, check its admin console:

```bash
psql -p 6432 -U pgbouncer pgbouncer -c "SHOW POOLS;"
```

Look for `cl_waiting` > 0, which indicates clients are queued.

## Resolution

### Terminate idle connections

To reclaim connections held by idle clients (safe in most cases):

```sql
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE datname = 'your_db_name'
  AND state = 'idle'
  AND query_start < now() - interval '10 minutes';
```

### Kill blocking long-running queries

```sql
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE pid = <pid_from_diagnosis>;
```

### Restart connection pooler

If PgBouncer is the bottleneck, reload its config without dropping existing connections:

```bash
sudo systemctl reload pgbouncer
```

For a full restart (drops all connections — use with caution):

```bash
sudo systemctl restart pgbouncer
```

### Scale up max_connections (temporary fix)

Edit `/etc/postgresql/14/main/postgresql.conf`:

```
max_connections = 200
```

Then reload (no restart required for most settings):

```bash
sudo systemctl reload postgresql
```

Note: increasing `max_connections` increases memory usage. Prefer fixing the root
cause (connection leaks, missing pooler) over raising this limit.

## Escalation

If connections remain exhausted after the above steps:

1. Check for application-level connection leaks (missing `conn.close()` calls)
2. Verify PgBouncer `pool_size` matches expected application concurrency
3. Page the database admin team if the issue persists beyond 15 minutes
4. Open a P2 incident ticket with `db-oncall` as the assignee
