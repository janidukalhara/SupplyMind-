"""Fetch the pinned public FreshRetailNet files without changing existing inputs."""

import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REVISION = "c374e85975c82816c495acfa904cc55ab14a47d3"
URL = (
    "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K/resolve/"
    + REVISION
    + "/data/"
)
HASHES = {
    "train.parquet": "6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d",
    "eval.parquet": "1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e",
}


def digest(p):
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(p, expected):
    if digest(p) != expected:
        raise ValueError(
            f"Checksum mismatch for {p.name}. Move the suspect file aside and check the source."
        )
    print("SHA-256 OK", p.name, flush=True)


def fetch(name):
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / name
    if path.exists():
        verify(path, HASHES[name])
        return
    print("Downloading", name, flush=True)
    with tempfile.NamedTemporaryFile(dir=DATA, suffix=".part", delete=False) as tmp:
        partial = Path(tmp.name)
    try:
        with urlopen(URL + name, timeout=120) as source, partial.open("wb") as dest:
            shutil.copyfileobj(source, dest, length=1024 * 1024)
        if digest(partial) != HASHES[name]:
            raise ValueError("Downloaded bytes did not match the published checksum.")
        if path.exists():
            verify(path, HASHES[name])
        else:
            os.replace(partial, path)
            print("SHA-256 OK", name, flush=True)
    finally:
        partial.unlink(missing_ok=True)


if __name__ == "__main__":
    for item in HASHES:
        try:
            fetch(item)
        except (OSError, ValueError) as e:
            print(str(e).split("?")[0], file=sys.stderr)
            sys.exit(
                "Download manually from "
                + URL
                + item
                + " into "
                + str(DATA)
                + " and retry."
            )
    print("Ready. Evaluation labels have not been opened.")
