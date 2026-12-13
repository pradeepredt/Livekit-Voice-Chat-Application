"""Prepare private local configuration and the opt-in offline English recognizer."""

import argparse
import hashlib
from pathlib import Path
import secrets
import shutil
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
MODEL = "vosk-model-small-en-us-0.15"
DIGEST = "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498"


def configure():
    (ROOT / "secrets").mkdir(exist_ok=True)
    for folder in ("", "frontend", "backend"):
        target = ROOT / folder / ".env"
        if target.exists():
            continue
        content = target.with_suffix(".example").read_text(encoding="utf-8")
        if not folder:
            for key in ("LIVEKIT_API_SECRET", "INTERNAL_SERVICE_TOKEN"):
                content = content.replace(key + "=", key + "=" + secrets.token_hex(32))
        with target.open("x", encoding="utf-8") as stream:
            stream.write(content)
        print("Created", target.relative_to(ROOT))


def model():
    target = ROOT / "frontend/public/english.tar.gz"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return
    print("Downloading English speech model from Alpha Cephei")
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        archive = Path(folder) / "model.zip"
        with (
            urllib.request.urlopen(
                f"https://alphacephei.com/vosk/models/{MODEL}.zip", timeout=120
            ) as response,
            archive.open("wb") as stream,
        ):
            shutil.copyfileobj(response, stream)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST:
            raise ValueError("Unexpected speech model digest")
        with zipfile.ZipFile(archive) as files:
            files.extractall(folder)
        packed = archive.with_name("model.tar.gz")
        with tarfile.open(packed, "w:gz", compresslevel=5) as tar:
            tar.add(Path(folder) / MODEL, arcname="model")
        packed.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-wake", action="store_true")
    args = parser.parse_args()
    configure()
    if not args.skip_wake:
        model()
    print("Setup complete. Existing settings were preserved. Credentials were not validated.")
