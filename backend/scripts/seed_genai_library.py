"""Add the objects of a Preflight ``assets.yaml`` to a shop's object library (spec 016).

Each object of the file (``objets:``) names a generated photo and its cut-out, both
already stored as genai assets of the shop. Each becomes a library object (English
name, the file's description, tags ``object`` + its own). An object already in the
library (409) is skipped, so the script can be run again. The token is read from
``--token`` or ``BATCHIVO_API_TOKEN`` (never printed); it needs the ``genai`` scope.

Usage (from backend/):
    poetry run python scripts/seed_genai_library.py \
        ../preflight/work/assets_objets/assets.yaml --api http://localhost:8001
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.mcp_server.client import BatchivoApiError, BatchivoClient  # noqa: E402

#: English name and own tags of the known objects; others keep their key as name.
KNOWN: dict[str, tuple[str, list[str]]] = {
    "telephone": ("Phone", ["phone", "electronics"]),
    "ecouteurs_boitier": ("Earbuds case", ["earbuds", "electronics"]),
    "sac_magnesie": ("Chalk bag", ["chalk bag", "climbing"]),
    "gourde_1l": ("1 L bottle", ["bottle", "water"]),
}


def library_entries(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    """The POST /genai/library bodies for the objects of an ``assets.yaml``."""
    entries = []
    for key, obj in (manifest.get("objets") or {}).items():
        photo = (obj.get("photo") or {}).get("asset_id")
        if not photo:
            raise ValueError(f"Object {key} has no photo asset_id")
        name, tags = KNOWN.get(key, (key.replace("_", " ").capitalize(), []))
        body: dict[str, Any] = {
            "asset_id": str(photo),
            "name": name,
            "description": obj.get("description"),
            "tags": ["object", *tags],
            # Generated outputs are AI-made already; the flag only matters for uploads.
            "ai_generated": True,
        }
        cutout = (obj.get("detoure") or {}).get("asset_id")
        if cutout:
            body["cutout_asset_id"] = str(cutout)
        entries.append(body)
    return entries


async def seed(client: BatchivoClient, entries: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Add each entry; an object already in the library is reported as skipped."""
    summary: dict[str, list[str]] = {"added": [], "skipped": []}
    for body in entries:
        try:
            await client.post("/genai/library", json=body)
            summary["added"].append(body["name"])
        except BatchivoApiError as exc:
            if exc.status_code != 409:
                raise
            summary["skipped"].append(body["name"])
    return summary


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("assets", type=Path, help="the Preflight assets.yaml")
    parser.add_argument(
        "--api", default=os.environ.get("BATCHIVO_API_URL", "http://localhost:8001")
    )
    parser.add_argument("--token", default=os.environ.get("BATCHIVO_API_TOKEN"))
    args = parser.parse_args()
    if not args.token:
        print("No API token: pass --token or set BATCHIVO_API_TOKEN", file=sys.stderr)
        return 2
    entries = library_entries(yaml.safe_load(args.assets.read_text(encoding="utf-8")))
    client = BatchivoClient(args.api, args.token)
    try:
        summary = await seed(client, entries)
    except BatchivoApiError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1
    finally:
        await client.aclose()
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
