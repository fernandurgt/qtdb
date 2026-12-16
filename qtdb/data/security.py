"""Privacy masking + SHA-256 integrity manifest.

Principles:
- Mask before persistence: raw synthetic identifiers never reach disk.
  E-mails become a salted-looking SHA-256 pseudonym (deterministic, so
  joins/group-bys still work); hostnames keep only their zone suffix.
- Integrity is verifiable: every persisted file is hashed into a manifest
  whose own hash chains the sorted entries. Tampering with any file, or
  with the manifest, breaks verification.
- No eval, no pickle, no secrets in code or data.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import polars as pl

_MASK_DOMAIN = "masked.invalid"


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def mask_email(value: str) -> str:
    """Deterministic pseudonym: ``u_<16 hex>@masked.invalid``."""
    return f"u_{_sha256_text(value.lower())[:16]}@{_MASK_DOMAIN}"


def mask_host(value: str) -> str:
    """Keep only the zone: ``db-12345.simulated.internal`` -> ``*.simulated.internal``."""
    parts = value.split(".", 1)
    return f"*.{parts[1]}" if len(parts) == 2 else "*.masked.invalid"


def mask_sensitive(frame: pl.DataFrame) -> pl.DataFrame:
    """Return a copy with owner_email/host pseudonymised (vectorised map)."""
    emails = frame["owner_email"].to_list()
    hosts = frame["host"].to_list()
    email_map = {e: mask_email(e) for e in set(emails)}
    host_map = {h: mask_host(h) for h in set(hosts)}
    return frame.with_columns(
        pl.Series("owner_email", [email_map[e] for e in emails]),
        pl.Series("host", [host_map[h] for h in hosts]),
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(root: Path, files: list[Path], rows: int, seed: int) -> dict:
    """Hash every persisted file; chain entries into one manifest hash."""
    entries = [
        {
            "path": str(path.relative_to(root)),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in sorted(files)
    ]
    chain = _sha256_text(
        "".join(f"{e['path']}:{e['sha256']}\n" for e in entries)
    )
    return {
        "algorithm": "sha256",
        "rows": rows,
        "seed": seed,
        "files": entries,
        "manifest_sha256": chain,
    }


def write_manifest(root: Path, manifest: dict) -> Path:
    path = root / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def verify_manifest(root: Path) -> bool:
    """Re-hash every listed file and the chain; False on any mismatch."""
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        return False
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest.get("files", [])
    for entry in entries:
        path = root / entry["path"]
        if not path.exists() or sha256_file(path) != entry["sha256"]:
            return False
        if path.stat().st_size != entry["bytes"]:
            return False
    chain = _sha256_text(
        "".join(f"{e['path']}:{e['sha256']}\n" for e in entries)
    )
    return chain == manifest.get("manifest_sha256")
