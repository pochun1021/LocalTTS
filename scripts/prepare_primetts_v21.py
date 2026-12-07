"""Download only the pinned PrimeTTS v2.1 inference assets; no product setup."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import zipfile

from huggingface_hub import hf_hub_download, snapshot_download
import nltk

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "models" / "primetts-v2.1"
PRIME_REV = "7c47a46121d7006b2fc3cf7c49349fe5a86a9c5d"
G2PW_REV = "fb4784f7dce8466a53dd4f3552f5a4c5b657b90c"
BERT_REV = "8f23c25b06e129b6c986331a13d8d025a92cf0ea"
PRIME_FILES = (
    "v21_mbistft_16k/primetts_v21_3voice.onnx",
    "scripts/frontend_bopomofo.py",
    "scripts/text_norm.py",
    "README.md",
)
MODEL_SHA256 = "0cf64ad010a9b92201222533900ece31562a0181e7a8e435e5de83b3d72b4bdf"
G2PW_SHA256 = "699f3c1fd7fb0e2c2d49ed2486826fd5bff233fee7759350a91c3b49aedc4ed2"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checked(path: Path, expected: str) -> None:
    actual = sha256(path)
    if actual != expected:
        raise ValueError(f"SHA256 mismatch for {path}: {actual}")


def extract_g2pw(archive: Path, target: Path) -> None:
    if (target / "version").exists():
        return
    with zipfile.ZipFile(archive) as zf:
        members = zf.infolist()
        roots = {Path(item.filename).parts[0] for item in members if item.filename}
        if len(roots) != 1:
            raise ValueError(f"Unexpected g2pW archive roots: {roots}")
        target.mkdir(parents=True, exist_ok=True)
        root = next(iter(roots))
        for item in members:
            parts = Path(item.filename).parts
            if not parts or parts[0] != root or any(part == ".." for part in parts):
                raise ValueError(f"Unsafe archive member: {item.filename}")
            relative = Path(*parts[1:])
            if not relative.parts:
                continue
            destination = target / relative
            if item.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(item) as source, destination.open("wb") as output:
                    import shutil
                    shutil.copyfileobj(source, output)
    if not (target / "version").exists():
        raise ValueError("g2pW archive did not contain a version marker")


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HOME"] = str(ASSETS / "hf")
    os.environ["NLTK_DATA"] = str(ASSETS / "nltk_data")
    model_dir = ASSETS / "PrimeTTS"
    for filename in PRIME_FILES:
        hf_hub_download(
            repo_id="Luigi/PrimeTTS",
            filename=filename,
            revision=PRIME_REV,
            local_dir=model_dir,
        )
    checked(model_dir / PRIME_FILES[0], MODEL_SHA256)
    archive = Path(hf_hub_download(
        repo_id="YC-Chen/g2pW",
        filename="G2PWModel-v2-onnx.zip",
        revision=G2PW_REV,
        local_dir=ASSETS / "g2pw-download",
    ))
    checked(archive, G2PW_SHA256)
    extract_g2pw(archive, ASSETS / "G2PWModel")
    tokenizer_dir = Path(snapshot_download(
        repo_id="bert-base-chinese",
        revision=BERT_REV,
        allow_patterns=["config.json", "tokenizer_config.json", "vocab.txt"],
        cache_dir=ASSETS / "hf" / "hub",
    ))
    # g2pw's config names the moving 'main' alias; point it to our fixed local snapshot.
    config_path = ASSETS / "G2PWModel" / "config.py"
    config_text = config_path.read_text(encoding="utf-8")
    patched, count = re.subn(
        r"(?m)^model_source = .*?$",
        f"model_source = {str(tokenizer_dir)!r}",
        config_text,
    )
    if count != 1:
        raise ValueError("Unexpected g2pW config model_source")
    config_path.write_text(patched, encoding="utf-8")
    for package in ("cmudict", "averaged_perceptron_tagger", "averaged_perceptron_tagger_eng"):
        if not nltk.download(package, download_dir=str(ASSETS / "nltk_data"), quiet=True):
            raise RuntimeError(f"NLTK download failed: {package}")
    manifest = {
        "prime_repo": "Luigi/PrimeTTS",
        "prime_revision": PRIME_REV,
        "g2pw_repo": "YC-Chen/g2pW",
        "g2pw_revision": G2PW_REV,
        "bert_repo": "bert-base-chinese",
        "bert_revision": BERT_REV,
        "files_sha256": {
            name: sha256(model_dir / name) for name in PRIME_FILES
        } | {
            "G2PWModel-v2-onnx.zip": sha256(archive),
            "G2PWModel/config.py (local tokenizer path)": sha256(config_path),
        },
    }
    (ASSETS / "asset_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
