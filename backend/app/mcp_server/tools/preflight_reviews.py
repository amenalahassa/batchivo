"""Preflight review tools: publish an analysis, read the operator's answers (spec 012 over 010).

The agent publishes a review (meshes, sliced plates, findings, suggestions,
questions anchored on them) and reads back each item's status, decision history
and thread. It can reply in a thread but never decides: accepting or rejecting
is the operator's, and that API route refuses every token.

`publish_preflight_review` runs the API's four steps from a manifest of local
files (create with parts → upload each mesh → upload each sliced file, whose
plates the API reads → add the items); `publish_review` is the same code for
the import script.
"""

from pathlib import Path
from typing import Any, Literal, Optional

from mcp.server.mcpserver.exceptions import ToolError

from app.mcp_server.client import BatchivoApiError, BatchivoClient
from app.mcp_server.tools.base import ToolSpec, call_api, read_tool, with_extra, write_tool

ItemKind = Literal["finding", "suggestion", "question"]

BASE = "/preflight-reviews"


class PublishError(Exception):
    """A publishing step failed; the message names the step."""


def _local(base_dir: Optional[str], file_path: str) -> str:
    path = Path(file_path).expanduser()
    if not path.is_absolute() and base_dir:
        path = Path(base_dir).expanduser() / path
    return str(path)


async def publish_review(
    client: BatchivoClient, manifest: dict[str, Any], base_dir: Optional[str] = None
) -> dict[str, Any]:
    """Create a review from a manifest and upload everything in it; return what was made.

    Raises `BatchivoApiError` (the failed step named at the end of its detail) on the first refusal.
    """
    parts = list(manifest.get("parts") or [])
    slices = list(manifest.get("slice_files") or [])
    items = list(manifest.get("items") or [])
    body = {
        k: manifest.get(k)
        for k in ("title", "idea_id", "model_id", "source_label", "summary", "report_md")
    }
    if manifest.get("report_path") and not body.get("report_md"):
        body["report_md"] = Path(_local(base_dir, manifest["report_path"])).read_text(
            encoding="utf-8"
        )
    body["parts"] = [{k: v for k, v in p.items() if k != "file_path"} for p in parts]

    async def step(label: str, operation):
        try:
            return await operation
        except BatchivoApiError as exc:
            raise BatchivoApiError(exc.status_code, f"{exc.detail} (step: {label})") from None

    review = await step("create review", client.post(BASE, json=with_extra(body, None)))
    review_id = review["id"]
    meshes = 0
    for part in parts:
        if part.get("file_path"):
            await step(
                f"upload mesh of part {part['key']}",
                client.upload(
                    f"{BASE}/{review_id}/parts/{part['key']}/file",
                    "file",
                    _local(base_dir, part["file_path"]),
                    method="PUT",
                ),
            )
            meshes += 1
    plates = 0
    for order, sliced in enumerate(slices):
        made = await step(
            f"upload sliced file {sliced['key']}",
            client.upload(
                f"{BASE}/{review_id}/slice-files",
                "file",
                _local(base_dir, sliced["file_path"]),
                data={
                    "key": sliced["key"],
                    "label": sliced["label"],
                    "variant": sliced.get("variant"),
                    "sort_order": sliced.get("sort_order", order),
                },
            ),
        )
        plates += len(made.get("plates", []))
    added = []
    if items:
        added = await step(
            "add items", client.post(f"{BASE}/{review_id}/items", json={"items": items})
        )
    return {
        "review_id": review_id,
        "parts": len(parts),
        "meshes_uploaded": meshes,
        "slice_files": len(slices),
        "plates": plates,
        "items": len(added),
    }


def build_tools(client: BatchivoClient) -> list[ToolSpec]:
    """The Preflight review tool group."""

    async def publish_preflight_review(
        title: str,
        idea_id: Optional[str] = None,
        model_id: Optional[str] = None,
        source_label: Optional[str] = None,
        summary: Optional[str] = None,
        report_md: Optional[str] = None,
        report_path: Optional[str] = None,
        base_dir: Optional[str] = None,
        parts: Optional[list[dict[str, Any]]] = None,
        slice_files: Optional[list[dict[str, Any]]] = None,
        items: Optional[list[dict[str, Any]]] = None,
    ) -> Any:
        manifest = {
            "title": title,
            "idea_id": idea_id,
            "model_id": model_id,
            "source_label": source_label,
            "summary": summary,
            "report_md": report_md,
            "report_path": report_path,
            "parts": parts,
            "slice_files": slice_files,
            "items": items,
        }
        try:
            return await call_api(publish_review(client, manifest, base_dir))
        except OSError as exc:
            raise ToolError(f"A local file could not be read: {exc}") from None

    async def upload_preflight_review_part(review_id: str, part_key: str, file_path: str) -> Any:
        return await call_api(
            client.upload(
                f"{BASE}/{review_id}/parts/{part_key}/file", "file", file_path, method="PUT"
            )
        )

    async def upload_preflight_review_slice(
        review_id: str,
        key: str,
        label: str,
        file_path: str,
        variant: Optional[str] = None,
        sort_order: int = 0,
    ) -> Any:
        return await call_api(
            client.upload(
                f"{BASE}/{review_id}/slice-files",
                "file",
                file_path,
                data={"key": key, "label": label, "variant": variant, "sort_order": sort_order},
            )
        )

    async def add_preflight_review_items(review_id: str, items: list[dict[str, Any]]) -> Any:
        return await call_api(client.post(f"{BASE}/{review_id}/items", json={"items": items}))

    async def reply_preflight_review_item(review_id: str, item_id: str, body: str) -> Any:
        return await call_api(
            client.post(f"{BASE}/{review_id}/items/{item_id}/replies", json={"body": body})
        )

    async def get_preflight_review(review_id: str) -> Any:
        return await call_api(client.get(f"{BASE}/{review_id}"))

    async def list_preflight_reviews(
        idea_id: Optional[str] = None, model_id: Optional[str] = None
    ) -> Any:
        return await call_api(client.get(BASE, params={"idea_id": idea_id, "model_id": model_id}))

    async def get_preflight_review_feedback(review_id: str, since: Optional[str] = None) -> Any:
        return await call_api(client.get(f"{BASE}/{review_id}/events", params={"since": since}))

    return [
        write_tool(
            "publish_preflight_review",
            "Publish a Preflight analysis for the operator to review visually: title, idea or "
            "model it belongs to, report (report_md, or report_path to a local check.md), "
            "parts [{key, label, kind unit|part, placement assembly|standalone, members, "
            "figures, file_path (.stl)}], slice_files [{key, label, variant, file_path "
            "(.gcode.3mf)}] whose plates (time, grams, supports, objects) are read by Batchivo, "
            "and items [{kind finding|suggestion|question, number, title, body, severity "
            "blocking|high|medium|low|info, rule_ids, measured_value, answers (finding numbers, "
            "suggestions only), anchors [{part_key, position [x,y,z] mm, normal} or {plate_key "
            "'<slice key>#<N>', object_name, layer}]}]. Relative file paths are read from "
            "base_dir. Returns the review id and counts.",
            publish_preflight_review,
        ),
        write_tool(
            "upload_preflight_review_part",
            "Attach (or replace) a local STL mesh for a part key of a review.",
            upload_preflight_review_part,
        ),
        write_tool(
            "upload_preflight_review_slice",
            "Add a local Bambu Studio .gcode.3mf to a review; its plates are read from the file "
            "and keyed '<key>#<N>' for anchors.",
            upload_preflight_review_slice,
        ),
        write_tool(
            "add_preflight_review_items",
            "Add findings, suggestions or open questions to a review, with their anchors on "
            "parts (point) and plates (object, layer). Numbers are unique per kind.",
            add_preflight_review_items,
        ),
        write_tool(
            "reply_preflight_review_item",
            "Reply in an item's thread (recorded as from the agent). Accepting or rejecting is "
            "the operator's decision and is not available to the agent.",
            reply_preflight_review_item,
        ),
        read_tool(
            "get_preflight_review",
            "A review with its parts, sliced plates, items, anchors, each item's status "
            "(open/accepted/rejected, who and when) and thread.",
            get_preflight_review,
        ),
        read_tool(
            "list_preflight_reviews",
            "List Preflight reviews, newest first, by idea or model, with status counts.",
            list_preflight_reviews,
        ),
        read_tool(
            "get_preflight_review_feedback",
            "The operator's replies and decisions on a review, oldest first; only those after "
            "`since` (ISO time) when given. Each names its item (kind, number, title, current "
            "status), the author, the source (app or agent) and the status before and after.",
            get_preflight_review_feedback,
        ),
    ]
