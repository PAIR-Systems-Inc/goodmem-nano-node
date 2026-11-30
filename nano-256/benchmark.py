"""Cold boot the supplied VM, verify two semantic lookups, and measure the guest."""
import base64
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parent
RAM = 256
PORT = int(os.environ.get("NANO_PORT", 29000 + RAM))
OBSERVATIONS = [
    ("A failing optical transceiver caused packet loss at the eastern gateway.",
     "What caused the dropped network packets?"),
    ("The cafeteria serves green tea for breakfast.", "What beverage is served in the morning?"),
]

def wait_for(check, timeout, message):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(1)
    raise RuntimeError(message)

def measure(directory):
    env = dict(os.environ, GOODMEM_HOME_DIR=str(directory / "profile"), NANO_PORT=str(PORT))
    env.pop("NANO_OVERLAY", None)
    env.pop("GOODMEM_API_KEY", None)
    def cli(*args):
        return subprocess.run(["goodmem", "--server", f"http://127.0.0.1:{PORT}", *args],
                              capture_output=True, text=True, env=env, timeout=45)
    def command(*args):
        result = cli(*args)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return result.stdout
    log = directory / "console.log"
    def console():
        return log.read_text(errors="replace")
    with log.open("w") as output:
        guest = subprocess.Popen([str(ROOT / "boot.sh"), str(RAM)], stdin=subprocess.PIPE,
                                 stdout=output, stderr=subprocess.STDOUT, env=env)
        def serial(cmd):
            guest.stdin.write((cmd + "\n").encode())
            guest.stdin.flush()
        try:
            def booted():
                if guest.poll() is not None:
                    raise RuntimeError(console()[-1000:])
                return "NANO_STARTED" in console()
            wait_for(booted, 90, "Guest startup timed out")
            def ready():
                if "Killed process" in console():
                    raise RuntimeError("Guest OOM")
                return cli("init").returncode == 0
            wait_for(ready, 120, "GoodMem initialization timed out")
            wait_for(lambda: cli("space", "list").returncode == 0, 90, "Data API readiness timed out")
            encoder, space = str(uuid.uuid4()), str(uuid.uuid4())
            command("embedder", "create", "--id", encoder, "--display-name", "Local Potion",
                    "--provider-type", "TEI", "--endpoint-url", "http://127.0.0.1:8081",
                    "--model-identifier", "potion-base-2M", "--dimensionality", "64")
            command("space", "create", "--id", space, "--name", "Incident 42", "--embedder-id", encoder)
            documents = []
            for text, question in OBSERVATIONS:
                memory = uuid.uuid4()
                command("memory", "create", "--id", str(memory), "--space-id", space, "--content", text)
                documents.append((memory, text, question))
            def ranks_first(memory, text, question):
                raw = command("memory", "retrieve", question, "--space-id", space, "--max-results", "1",
                              "--no-abstract", "--fetch-content", "--format", "json")
                hits = json.loads(raw).get("retrieved") or []
                if not hits:
                    return False
                chunk = hits[0]["Result"]["Chunk"]["chunk"]
                return base64.b64decode(chunk["memory_id"]) == memory.bytes and chunk["chunk_text"].strip() == text
            for doc in documents:
                wait_for(lambda: ranks_first(*doc), 60, "Expected top result missing")
            # Repeat the first query after both memories have been indexed.
            assert ranks_first(*documents[0]), "Network observation lost its top rank"
            time.sleep(12)
            serial("sync; df -k /; cat /proc/swaps; cat /sys/block/zram0/mm_stat 2>/dev/null; docker ps --format '{{.Names}}'; echo METRICS_COMPLETE")
            wait_for(lambda: re.search(r'^METRICS_COMPLETE\s*$', console(), re.M), 8, "Guest metrics missing")
            data = console()
            if re.search(r'Out of memory: Killed process', data, re.I):
                raise RuntimeError("Guest ran out of memory")
            samples = [int(x) / 1024 for x in re.findall(r'used_kib (\d+)', data)]
            disk = int(re.findall(r'/dev/vda\s+\d+\s+(\d+)\s+', data)[-1])
            return dict(guest_mib=RAM, vcpus=1, top1_queries_passed=3,
                        idle_mib=round(statistics.median(samples[-10:]), 1),
                        peak_sampled_mib=round(max(samples), 1), guest_disk_used_kib=disk)
        finally:
            if guest.poll() is None:
                serial("dmesg | grep -i -E 'out of memory|killed process' | tail -2; cat /proc/swaps")
                time.sleep(0.3)
                serial("poweroff -f")
                try:
                    guest.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    guest.terminate()
                    guest.wait(timeout=10)

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="goodmem-nano-") as tmp:
        print(json.dumps(measure(Path(tmp)), indent=2))
