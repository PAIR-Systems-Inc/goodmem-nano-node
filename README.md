# A self-contained semantic memory layer in 256 MiB

GoodMem 1.0.332, PostgreSQL 17 with pgvector, and a local Potion text encoder run together on one x86-64 vCPU with **256 MiB of guest RAM**. Docker runs inside the Alpine Linux guest. Linux zram compresses pages within that same RAM budget, with no disk swap. After checkout, the preloaded guest can ingest, embed, store and search text offline.

## Run the 256 MiB demo

On an x86-64 Linux host with KVM access, install QEMU, Git LFS, Python 3 and the GoodMem CLI (tested with 1.0.332). From the repository root, fetch the packaged VM and run the gRPC workload:

```bash
git lfs pull
sha256sum -c vm.sha256
python3 nano-256/benchmark.py
```

The benchmark uses a disposable VM snapshot and temporary CLI profile. [256 MiB configuration and cold-boot results](nano-256/README.md)

The client writes two short notes to the same space. One identifies a failed optical transceiver as the cause of packet loss. The other records the cafeteria breakfast beverage. It searches for each note with different wording, checks the first hit's ID and text, then repeats the network query after both notes have been indexed. All three service containers run inside the guest. The gRPC test client runs on the host.

## Retrieval quality on a small node

On the SciFact test set, the 64-dimensional Potion encoder retrieved a judged-relevant abstract in the top ten for **149 of 300 queries**. SQLite BM25 and PostgreSQL’s pg_textsearch each did so for **254**, MiniLM for **238**, and PostgreSQL’s built-in tsvector with ts_rank for **222**. Potion found evidence on five queries that SQLite BM25 missed. The linked table also covers ParadeDB, PGroonga and VectorChord BM25. Each PostgreSQL extension ran in its own 256 MiB database container. The 256 MiB VM test measures end-to-end operation on two short notes. [Benchmark methods and results](quality/scifact/README.md)

The small encoder missed a relevant abstract in the top ten on about half the queries. That matters when an agent relies on a single search to recover a past observation. Our next goal is to improve retrieval within the same 256 MiB budget. We plan to compare keyword, vector, and combined search on short agent memories, including cases where similar records mention the same device or symptom. We’ll report relevance alongside whole-node RAM and query latency as the demo evolves.

![SciFact top-1 hits, top-10 hits and nDCG@10 for all evaluated methods](quality/scifact/scifact-quality.png)

## Comparison with the no-swap baseline

Run `python3 benchmark.py 480` from the repository root to use the baseline without zram. The separate [PGlite experiment](pglite/README.md) documents database compatibility and startup memory.

| Configuration | Observation |
|---|---|
| MiniLM-L6-v2, CPU Text Embeddings Inference, 96 MiB JVM heap limit | The baseline passed at 608 MiB and recorded a 562.5 MiB sampled peak. A 592 MiB trial timed out. This baseline checked the network query. |
| Potion-base-2M, compact CPU encoder, 64 MiB JVM heap limit | 480 MiB passed three cold boots without swap. See the individual runs in results.json. |
| Smaller Potion guests | 456 MiB passed once and failed on retry. 460 MiB passed once. At 464 MiB two runs passed and a third failed. The 448 and 452 MiB packaged-image trials failed. The initial 416 MiB trial also failed. |
| Disk | About 1.85 GiB used inside the guest after ingestion. The portable disk image, kernel and initramfs total 1.05 GiB. The guest sees a 4 GiB virtual disk. |

RAM figures use Linux MemTotal minus MemAvailable, sampled once per second from just before container startup through ingestion, retrieval and a short idle interval. Idle is the median of the final ten samples. Kernel-reserved pages are outside MemTotal. Shorter peaks can fall between samples. The VM RAM allocation is the number to use for hardware sizing. Disk usage comes from df after sync and includes the installed model, Docker image layers and database. Provisioning used a larger RAM budget to import images. The delivered VM boots directly from the preloaded image.

This measures an English text workload with one sequential client and two short memories. A resident agent or LLM, concurrent requests, larger corpora and ARM hardware require separate measurements. The two-question lookup checks the wiring and ranking on those examples. It does not measure model quality relative to MiniLM.

## Keep memories between boots

The default launcher starts a disposable snapshot. For persistent memory, choose an overlay file and reuse that path on later boots. The image's only forwarded port is gRPC on the host loopback interface. TLS is disabled inside this local demonstration.

```bash
NANO_OVERLAY="$PWD/agent-memory.qcow2" ./boot.sh 512
```

From a second terminal, use a dedicated GoodMem profile and connect to the guest. Keep that profile to retain its access key.

```bash
export GOODMEM_HOME_DIR="$PWD/agent-profile"
goodmem --server http://127.0.0.1:29490 init
```

To close a persistent guest cleanly, enter the following at its serial shell. The two-boot check at 512 MiB wrote a memory, shut down the guest, and retrieved the same memory ID from the same overlay after reboot.

```sh
docker stop server encoder db
sync
poweroff -f
```

To move a configured node, stop it and flatten the overlay with `qemu-img convert -O qcow2 -c agent-memory.qcow2 moved-node.qcow2`. This includes its backing image and database. Bring the kernel and initramfs as well. Use the resulting disk as vm/node.qcow2 in a copy of the project. The client profile contains the credential used to access this node.

## Build inputs

The supplied image is ready to run. Verify it with `sha256sum -c vm.sha256`. For a fresh build, run `build/rebuild.sh` with Docker, curl, tar, xorriso, e2fsprogs, QEMU and KVM available. It creates a separate build directory and prints its location. Upstream OS packages can change between builds.

The compact encoder implements the local /embed endpoint using the published Potion-base-2M weights, the matching Hugging Face tokenizer, mean pooling and L2 normalization. It uses 64-dimensional vectors. The model revision is 389b9f64be5aa4ae7a6bc6fe95ef20ce485ae5da. The download script verifies the source files against the checksums from the measured build. [Potion model card](https://huggingface.co/minishlab/potion-base-2M)

The measured server image digest is sha256:46da4daec8965ac6a506a9df0176a8dd291910d945c252e5f380fc03960cae7f. The pgvector image digest is sha256:3e8b3adfd27b5707128f60956f62a793c3c9326ea8cfaf0eab7adccb5d700b21.
