import base64, json, os, subprocess, uuid
from pathlib import Path
m=json.loads(Path("test-memory.json").read_text())
out=subprocess.check_output(["goodmem","--server","http://127.0.0.1:" + os.environ.get("NANO_PORT","35590"),"memory","retrieve",m["query"],"--space-id",m["space"],"--max-results","1","--no-abstract","--fetch-content","--format","json"],env=dict(os.environ,GOODMEM_HOME_DIR=str(Path(".client").resolve())),timeout=65)
chunk=json.loads(out)["retrieved"][0]["Result"]["Chunk"]["chunk"]
assert uuid.UUID(bytes=base64.b64decode(chunk["memory_id"]))==uuid.UUID(m["memory"])
assert chunk["chunk_text"].strip()==m["text"]
print("PASS: same memory ID and text after database and application restart.")
