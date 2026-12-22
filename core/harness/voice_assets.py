"""Fetch the pinned browser assets for the voice features into static/vendor/.

    .venv/bin/python -m core.harness.voice_assets          # download + verify (idempotent)
    .venv/bin/python -m core.harness.voice_assets --check  # verify only; exit 1 if missing

The wake word runs entirely in the browser: onnxruntime-web (WebAssembly) runs
openWakeWord's two feature models (melspectrogram + speech embedding), and the
browser matches the result against wake phrases the user trained on that device.
No audio leaves the device until the wake phrase is heard.

Also fetched: livekit-client (Apache-2.0) for the opt-in KB Assistant Live call (static/live.js).
It is tracked separately, so the wake word's availability never depends on it.

Every file is pinned by SHA-256; a mismatch is deleted and reported, never served.
static/vendor/ is git-ignored (about 14 MB). Licences: onnxruntime-web MIT;
openWakeWord code and its feature models Apache-2.0 (github.com/dscripka/openWakeWord).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

VENDOR = Path(__file__).resolve().parent / "static" / "vendor"

OWW = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"
ORT_TGZ = "https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.22.0.tgz"
ORT_TGZ_SHA = "e293551f9d36d003e293d0f2937fee7b3dfdcef76d71d1449b55e2d4157c7aea"

LIVEKIT_TGZ = "https://registry.npmjs.org/livekit-client/-/livekit-client-2.26.3.tgz"
LIVEKIT_TGZ_SHA = "b6a855c72ebdb865d02c50f7d82ade5df1515ad31dc3039f5cc425860ae936c9"
# relative path in static/vendor -> path inside the npm tarball
LIVEKIT_MEMBERS = {
    "livekit/livekit-client.umd.js": "package/dist/livekit-client.umd.js",
    "livekit/LICENSE": "package/LICENSE",
}

# relative path -> sha256
FILES = {
    "oww/melspectrogram.onnx": "ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f",
    "oww/embedding_model.onnx": "70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f",
    "ort/ort.wasm.min.js": "65e09376df69107e881b5c34d2d37aed333a366b6d941073ec518168e269b87d",
    "ort/ort-wasm-simd-threaded.wasm": "71aef04959c5c1b6de461b6538e2058e306610034a85aad2742d0c7fd4533fe4",
    "ort/ort-wasm-simd-threaded.mjs": "30dd851d9c00622940500f71ddd2ff8820c5cb65270816080175b958705385a8",
}
LIVE_FILES = {
    "livekit/livekit-client.umd.js": "d82d9d2075fd0b0dfb28d3f00f2e6149932f2f04289f00c29f0bbb18cc246eac",
    "livekit/LICENSE": "09e8a9bcec8067104652c168685ab0931e7868f9c8284b66f5ae6edae5f1130b",
}
PINS = {**FILES, **LIVE_FILES}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def missing(files: dict[str, str] | None = None) -> list[str]:
    """Files that are absent or don't match their pin (default: the wake-word files)."""
    bad = []
    for rel, sha in (FILES if files is None else files).items():
        p = VENDOR / rel
        if not p.is_file() or _sha(p.read_bytes()) != sha:
            bad.append(rel)
    return bad


_verified = False


def available() -> bool:
    """Cached once true: hashing ~13 MB on every /api/voice/info call would be wasteful."""
    global _verified
    if not _verified:
        _verified = not missing()
    return _verified


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "kb-harness-voice-assets"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _write(rel: str, data: bytes) -> None:
    if _sha(data) != PINS[rel]:
        raise SystemExit(f"checksum mismatch for {rel}; refusing to install it")
    p = VENDOR / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    print(f"  ok  {rel} ({len(data) // 1024} KB)")


def fetch() -> None:
    todo = missing(PINS)
    if not todo:
        print("voice assets: all present and verified")
        return
    print(f"voice assets: fetching {len(todo)} file(s) into {VENDOR}")
    for rel in [r for r in todo if r.startswith("oww/")]:
        _write(rel, _get(OWW + rel.split("/", 1)[1]))
    ort = [r for r in todo if r.startswith("ort/")]
    if ort:
        tgz = _get(ORT_TGZ)
        if _sha(tgz) != ORT_TGZ_SHA:
            raise SystemExit("onnxruntime-web tarball checksum mismatch")
        with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as tf:
            for rel in ort:
                member = tf.extractfile("package/dist/" + rel.split("/", 1)[1])
                if member is None:
                    raise SystemExit(f"{rel} not found in the onnxruntime-web package")
                _write(rel, member.read())
    live = [r for r in todo if r in LIVEKIT_MEMBERS]
    if live:
        tgz = _get(LIVEKIT_TGZ)
        if _sha(tgz) != LIVEKIT_TGZ_SHA:
            raise SystemExit("livekit-client tarball checksum mismatch")
        with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as tf:
            for rel in live:
                member = tf.extractfile(LIVEKIT_MEMBERS[rel])
                if member is None:
                    raise SystemExit(f"{rel} not found in the livekit-client package")
                _write(rel, member.read())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="verify only")
    args = ap.parse_args(argv)
    if args.check:
        bad = missing(PINS)
        print("voice assets: " + ("all present and verified" if not bad else "missing or bad: " + ", ".join(bad)))
        return 1 if bad else 0
    fetch()
    return 0 if not missing(PINS) else 1


if __name__ == "__main__":
    sys.exit(main())
