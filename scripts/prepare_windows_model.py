"""Download pinned BreezyVoice assets into the ignored local model directory."""

import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "models/breezyvoice-p0b2"
SOURCE_REV = "d592c9d3e8927a0f53f68616387060dcd32a05ea"
MODEL_REV = "e33b502e0ac21c16b0ee0d00df66ac3fa737393d"
G2PW_REV = "fb4784f7dce8466a53dd4f3552f5a4c5b657b90c"
BERT_REV = "8f23c25b06e129b6c986331a13d8d025a92cf0ea"
G2PW_SHA256 = "699f3c1fd7fb0e2c2d49ed2486826fd5bff233fee7759350a91c3b49aedc4ed2"
MODEL_FILES = ["cosyvoice.yaml", "campplus.onnx", "speech_tokenizer_v1.onnx",
               "spk2info.pt", "llm.pt", "flow.pt", "hift.pt"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_g2pw(archive, target):
    if target.exists():
        raise FileExistsError(f"Refusing to replace existing g2pW assets: {target}")
    with zipfile.ZipFile(archive) as source:
        members = source.infolist()
        roots = {Path(item.filename).parts[0] for item in members if item.filename}
        if len(roots) != 1:
            raise ValueError(f"Unexpected g2pW archive roots: {roots}")
        root = next(iter(roots))
        target.mkdir(parents=True)
        for item in members:
            parts = Path(item.filename).parts
            if not parts or parts[0] != root or ".." in parts:
                raise ValueError(f"Unsafe archive member: {item.filename}")
            relative = Path(*parts[1:])
            if not relative.parts:
                continue
            destination = target / relative
            if item.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with source.open(item) as stream, destination.open("wb") as output:
                    import shutil
                    shutil.copyfileobj(stream, output)
    if not (target / "version").is_file():
        raise RuntimeError("g2pW version marker missing")


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    source = ASSETS / "source"
    if not source.exists():
        subprocess.run(["git", "clone", "https://github.com/mtkresearch/BreezyVoice.git", str(source)], check=True)
        subprocess.run(["git", "-C", str(source), "checkout", "--detach", SOURCE_REV], check=True)
    if subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip() != SOURCE_REV:
        raise RuntimeError("Existing BreezyVoice source revision differs; preserving existing files")
    prior = json.loads((ROOT / "docs/evaluations/breezyvoice-p0b3-b1-audio/manifest.json").read_text())
    checkpoint = ASSETS / "checkpoint"
    for name in MODEL_FILES:
        existing = checkpoint / name
        if existing.exists() and digest(existing) != prior["model_files_sha256"][name]:
            raise RuntimeError(f"Existing model file differs; preserving it: {existing}")
    snapshot_download(repo_id="MediaTek-Research/BreezyVoice", revision=MODEL_REV,
                      local_dir=checkpoint, allow_patterns=MODEL_FILES, max_workers=2)
    archive = Path(hf_hub_download(repo_id="YC-Chen/g2pW", filename="G2PWModel-v2-onnx.zip",
                                   revision=G2PW_REV, local_dir=ASSETS / "g2pw-download"))
    if digest(archive) != G2PW_SHA256:
        raise RuntimeError("g2pW archive SHA256 mismatch")
    if not (ASSETS / "G2PWModel/version").exists():
        extract_g2pw(archive, ASSETS / "G2PWModel")
    snapshot_download(repo_id="google-bert/bert-base-chinese", revision=BERT_REV,
                      local_dir=ASSETS / "bert-base-chinese",
                      allow_patterns=["config.json", "tokenizer_config.json", "vocab.txt"])
    config = ASSETS / "G2PWModel/config.py"
    original = config.read_text(encoding="utf-8")
    patched, count = re.subn(r"(?m)^model_source = .*?$",
                             f"model_source = {str(ASSETS / 'bert-base-chinese')!r}", original)
    if count != 1:
        raise RuntimeError("Unexpected g2pW config format")
    config.write_text(patched, encoding="utf-8")
    hashes = {name: digest(ASSETS / "checkpoint" / name) for name in MODEL_FILES}
    if hashes != prior["model_files_sha256"] or digest(source / "data/example.wav") != prior["prompt_audio_sha256"]:
        raise RuntimeError("模型或參考聲音 SHA256 與既有基準不符")
    print("Pinned model assets prepared and hashes verified")


if __name__ == "__main__":
    main()
