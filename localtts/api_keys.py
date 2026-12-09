"""Local client credentials. The key file contains hashes, never bearer secrets."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode("ascii")).hexdigest()


class ApiKeys:
    def __init__(self, digests: dict[str, str]):
        if not digests or any(not client or len(value) != 64 or
                              any(ch not in "0123456789abcdef" for ch in value)
                              for client, value in digests.items()):
            raise ValueError("at least one valid client digest is required")
        self._digests = dict(digests)

    @classmethod
    def load(cls, path: Path) -> "ApiKeys":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
            raise ValueError("invalid API key file")
        return cls(data)

    def owner(self, bearer: str) -> str | None:
        if not isinstance(bearer, str) or not bearer.startswith("Bearer "):
            return None
        key = bearer[7:]
        if len(key) != 64 or not all(ch in "0123456789abcdefABCDEF" for ch in key):
            return None
        digest = _digest(key)
        owner = None
        for client, expected in self._digests.items():
            if hmac.compare_digest(digest, expected):
                owner = client
        return owner


def add_client(path: Path, client: str) -> str:
    if not client or not client.isascii() or not all(ch.isalnum() or ch in "_-" for ch in client):
        raise ValueError("client ID must use ASCII letters, digits, _ or -")
    if path.exists():
        values = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(values, dict):
            raise ValueError("invalid API key file")
    else:
        values = {}
    if client in values:
        raise ValueError("client already exists")
    key = secrets.token_hex(32)
    values[client] = _digest(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    try:
        with temp.open("x", encoding="utf-8") as stream:
            os.chmod(temp, 0o600)
            json.dump(values, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return key


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision a local API caller")
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--client", required=True)
    args = parser.parse_args()
    key = add_client(args.file, args.client)
    print(f"Client: {args.client}\nAPI key (shown once): {key}")


if __name__ == "__main__":
    main()
