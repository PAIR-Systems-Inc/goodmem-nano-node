# GoodMem with 256 MiB of guest RAM

Run `python3 benchmark.py` in this directory. Each cold boot uses a disposable snapshot of the small QCOW2 overlay and the parent VM. Docker, PostgreSQL, pgvector, GoodMem and the Potion encoder run inside one guest. The gRPC test client runs on the host.

The guest enables a 384 MiB logical zram swap device with zstd compression before starting Docker. All compressed pages consume guest RAM. There is no disk swap in this profile. The benchmark waits for the data API before ingesting. It writes two short notes and checks the top result for three semantic queries. The JSON files record three independent successful cold boots.

The original 256 MiB control timed out initializing. A separate control with a 384 MiB disk swap device passed and used about 245 MiB of that device. An initial zram run attempted ingestion before the data API accepted requests. Throughput, larger corpora, concurrent clients and a resident agent or LLM are unmeasured.
