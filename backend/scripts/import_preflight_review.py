"""Import a Preflight review from a manifest into a Batchivo shop (specs 012, 013, 014).

Same code as the MCP tool `publish_preflight_review`: create the review with its
parts, upload each mesh and sliced file, each simulation video (``videos``, with
the scenario JSON beside it and the variant's ``fea.json``; ``sim_report_path``
for ``sim/sim.md``), then add the items. With ``codes_path`` (the Preflight
``codes.yaml``) or ``codes`` in the manifest, the model, sub-models, pieces and
bodies get their codes right after creation, before the items. The token is read from
``--token`` or the ``BATCHIVO_API_TOKEN`` environment variable (never printed).

Usage (from backend/):
    poetry run python scripts/import_preflight_review.py \
        ../specs/012-preflight-review/demo/porte-sac-v3.review.json \
        --base ../preflight/work/porte-sac-v3 --api http://localhost:8001 [--idea-id ID]
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.mcp_server.client import BatchivoApiError, BatchivoClient  # noqa: E402
from app.mcp_server.tools.preflight_reviews import publish_review  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--base", type=Path, required=True, help="folder the file paths are in")
    parser.add_argument(
        "--api", default=os.environ.get("BATCHIVO_API_URL", "http://localhost:8001")
    )
    parser.add_argument("--token", default=os.environ.get("BATCHIVO_API_TOKEN"))
    parser.add_argument("--idea-id", help="attach to this idea instead of the manifest's")
    parser.add_argument("--no-idea", action="store_true", help="attach to no idea")
    args = parser.parse_args()
    if not args.token:
        print("No API token: pass --token or set BATCHIVO_API_TOKEN", file=sys.stderr)
        return 2
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if args.no_idea:
        manifest["idea_id"] = None
    elif args.idea_id:
        manifest["idea_id"] = args.idea_id
    client = BatchivoClient(args.api, args.token, timeout=120.0)
    try:
        summary = await publish_review(client, manifest, str(args.base))
    except BatchivoApiError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1
    finally:
        await client.aclose()
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
