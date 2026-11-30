"""CPU inference for the pinned 64-dimensional Potion static embedding model."""
import json
import math
import mmap
import struct
from http.server import BaseHTTPRequestHandler, HTTPServer
from tokenizers import Tokenizer

tokenizer = Tokenizer.from_file("/model/tokenizer.json")
unknown = tokenizer.token_to_id("[UNK]")
with open("/model/model.safetensors", "rb") as source:
    weights = mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ)
header_size, = struct.unpack_from("<Q", weights)
tensor = json.loads(weights[8:8 + header_size])["embeddings"]
rows, dims = tensor["shape"]
assert tensor["dtype"] == "F32" and dims == 64
offset = 8 + header_size + tensor["data_offsets"][0]
row = struct.Struct("<64f")

def encode(text):
    vector = [0.0] * dims
    for token in tokenizer.encode(text, add_special_tokens=False).ids:
        if token != unknown:
            values = row.unpack_from(weights, offset + token * row.size)
            for j, value in enumerate(values):
                vector[j] += value
    # L2-normalizing the sum gives the same result as normalizing the mean.
    length = math.sqrt(sum(x*x for x in vector)) or 1.0
    return [x / length for x in vector]

class Encoder(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/embed":
            return self.send_error(404)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 1048576:
                return self.send_error(413)
            texts = json.loads(self.rfile.read(size))["inputs"]
            if isinstance(texts, str):
                texts = [texts]
            if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
                return self.send_error(400)
            body = json.dumps([encode(t) for t in texts]).encode()
        except (KeyError, ValueError, TypeError):
            return self.send_error(400)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

HTTPServer(("127.0.0.1", 8081), Encoder).serve_forever()
