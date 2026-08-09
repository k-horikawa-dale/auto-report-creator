# Migrating the API to async

**User:** Our FastAPI service times out under load. Should we move the database calls to async?

**Assistant:** Yes. The blocking psycopg2 calls hold the event loop, so every slow query stalls all concurrent requests. Let's switch to asyncpg with a connection pool. The plan is to migrate the repository layer first, then the routers.

```python
pool = await asyncpg.create_pool(dsn, min_size=5, max_size=20)
```

**User:** What about the ORM? We use SQLAlchemy 1.4. Is that a blocker?

**Assistant:** SQLAlchemy 2.0 supports async natively through AsyncSession. We will upgrade to 2.0 and use AsyncSession everywhere. You should add pytest-asyncio to the test suite so the async tests actually run. Next, we will benchmark with locust to confirm the latency win.

**User:** Ok, we hit an error during the load test: asyncpg.exceptions.TooManyConnectionsError

**Assistant:** The issue was pool sizing per worker. Fixed by lowering max_size to 10 and running 4 uvicorn workers. Root cause: 20 connections x 8 workers exceeded the Postgres limit of 100. Still unclear whether pgbouncer is needed at higher traffic, so we should investigate that before the next release.

**User:** Great, latency dropped from 1.8s to 240ms at p95. Anything else to watch?

**Assistant:** Two things. Monitor connection saturation in Grafana, and make sure to set statement_timeout so a single slow query cannot hold a pooled connection forever. I'll add both to the runbook.
