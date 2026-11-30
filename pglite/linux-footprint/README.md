# Alpine and PGlite startup memory

Three fresh x86-64 KVM guests used the nano-node kernel, initramfs, one vCPU, and 384 MiB logical zram. Each had a disposable disk snapshot. The Docker probe sampled MemAvailable before starting dockerd and again after docker info succeeded and the daemon idled for two seconds. In that 256 MiB guest, available memory decreased from 189800 KiB to 160868 KiB.

The other two guests started Node and the same PGlite database.mjs directly from the existing PGlite image's extracted filesystem using chroot. No Docker daemon, GoodMem JVM, or embedder was started in these guests. Both started from an empty data directory. At 256 MiB, the kernel killed Node before the database listened. At 1024 MiB, the socket opened and PGlite reported PostgreSQL 19. MemAvailable decreased from 867196 KiB just before Node started to 324076 KiB immediately after it began listening. This difference includes runtime and guest-wide initialization effects. It is neither a process RSS measurement nor a long-term idle measurement.

MemTotal excludes kernel-reserved memory. MemAvailable estimates how much the guest can allocate while reclaiming caches. Kernel logs label these counters kB and report them in KiB.
