import base64
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

PORT = int(os.environ.get("NANO_PORT", "35590"))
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


def check():
    env = dict(os.environ, GOODMEM_HOME_DIR=str(Path(".client").resolve()))
    env.pop("GOODMEM_API_KEY", None)
    def command(*args):
        result = subprocess.run(["goodmem", "--server", f"http://127.0.0.1:{PORT}", *args],
                                env=env, capture_output=True, text=True, timeout=65)
        if result.returncode:
            raise RuntimeError(f"{args[0]} {args[1:2]}: {result.stderr}")
        return result.stdout
    command("init")
    def data_ready():
        try:
            command("space", "list")
            return True
        except RuntimeError as error:
            if "Server is not accepting new requests" in str(error):
                return False
            raise
    wait_for(data_ready, 60, "Data API was unavailable")
    encoder, space = str(uuid.uuid4()), str(uuid.uuid4())
    if os.environ.get("NANO_EMBEDDER_ID"):
        encoder = os.environ["NANO_EMBEDDER_ID"]
    else:
        command("embedder", "create", "--id", encoder, "--display-name", "Local Potion",
            "--provider-type", "TEI", "--endpoint-url", "http://127.0.0.1:8081",
            "--model-identifier", "potion-base-2M", "--dimensionality", "64")
    command("space", "create", "--id", space, "--name", "Incident " + space, "--embedder-id", encoder)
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

    Path("test-memory.json").write_text(json.dumps({"space": space, "memory": str(documents[0][0]), "text": documents[0][1], "query": documents[0][2]}))
    print("PASS: two ingested memories, three top-1 checks by ID and text.")

if __name__ == "__main__":
    check()
