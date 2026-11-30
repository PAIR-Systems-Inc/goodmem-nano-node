# GoodMem on PGlite

GoodMem 1.0.332 successfully ingested two text memories, embedded them locally, and retrieved the expected text and memory ID for three searches. The host test also retrieved the same memory ID after restarting the database, encoder and server. A second Compose project passed on a clean database. Two simultaneous clients exposed protocol errors. The stock PostgreSQL profile is the demonstrated 256 MiB configuration.

## Compatibility findings

| Test | Observed outcome |
|---|---|
| Stock GoodMem on a fresh PGlite database | JDBC detected PostgreSQL 19. The main thread waited on a JDBC read inside Flyway migration while Flyway held its transactional advisory lock. We stopped that run. |
| One-shot migration with session-level Flyway locking | All 25 original migrations through version 1.25 applied. The pinned Flyway driver selects one connection when transactional locking is disabled. |
| Default JDBC after pre-migration | Server startup failed with SQLSTATE 42P05, prepared statement S_1 already exists. |
| JDBC simple query mode | Server started and listed spaces. Embedder creation failed during the permission check with the PostgreSQL error “operator does not exist: text = smallint”. |
| Extended protocol with prepareThreshold=0 | Server started and the functional and restart checks passed on the host. The runtime uses typed parameters and disables named prepared statements. |
| Two simultaneous client workloads | One passed and the other reported an authentication error while creating a memory. GoodMem logged unnamed-statement parameter count mismatches and an unrunnable portal during overlapping work. This is consistent with the socket bridge sharing a backend across logical connections. The test did not establish the precise cause of every individual RPC failure. |

The database used PGlite 0.6.1, socket bridge 0.3.1 and pgvector package 0.1.1 with UUID-OSSP, pgcrypto, pg_trgm and btree_gist registered. The Go client, server and local 64-dimensional Potion encoder matched the original VM study. One early encoder connectivity failure followed a Docker namespace restart. After reattaching it, a direct embedding request returned all 64 dimensions.

## Whole-VM test

Every trial used one x86-64 vCPU, the original Alpine VM, and 384 MiB of logical zram swap inside the guest. Image import was a separate provisioning step.

| Guest RAM | Outcome |
|---|---|
| 256 MiB, empty database | The guest OOM killer terminated the PGlite container's main process before database startup completed. |
| 256 MiB, preinitialized and migrated database | The kernel again killed the main process at startup. |
| 768 MiB, empty database | The database process was killed while starting. |
| 1,024 MiB, empty database | All migrations and the two-document, three-query test passed on a repeat. A previous run reached the application but returned an internal error on retrieval. The successful run showed about 209 MiB in zram swap at shutdown. |

These are tested configurations. A minimum RAM threshold and production throughput were outside this experiment. Docker stats on the unrestricted host showed about 364 MiB for the PGlite container, 279 MiB for GoodMem, and 19 MiB for the encoder at one observation. These are container observations, separate from the physical VM limits.

## Reproduce on the host

Use Docker Compose, JDK 21, Python 3, and the GoodMem CLI. The local image goodmem-nano-potion:2m comes from the parent experiment. The database socket stays inside the shared container network namespace. Only the guest application’s gRPC port is published on host loopback.

```bash
./prepare.sh
docker compose up --build -d
python3 check.py
docker compose stop server encoder db
docker compose up -d
python3 verify-restart.py
docker compose down
```

Wait for the GoodMem gRPC service before running the checks. The first check uses a fresh database and writes a local CLI profile in .client plus synthetic record identifiers in test-memory.json. Compose retains its named volume on shutdown. To repeat check.py with an existing database, set NANO_EMBEDDER_ID to the previously registered encoder UUID. Set NANO_PORT consistently for Compose and the client to choose another host port.

PGlite’s TCP bridge multiplexes connections onto one backend. GoodMem uses separate connection pools for foreground operations and background workers. A reliable integration would need to verify transaction ownership and serialize complete PostgreSQL protocol exchanges across these pools, then retest overlapping reads and writes. [PGlite socket documentation](https://pglite.dev/docs/pglite-socket)
