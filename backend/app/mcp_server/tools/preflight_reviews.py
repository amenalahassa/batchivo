"""Preflight review tools: publish an analysis, read the operator's answers (specs 012, 013).

The agent publishes a review (meshes, sliced plates, findings, suggestions,
questions anchored on them) and reads back each item's status, decision history
and thread. It can reply in a thread but never decides: accepting or rejecting
is the operator's, and that API route refuses every token.

`publish_preflight_review` runs the API's steps from a manifest of local files
(create with parts → upload each mesh → upload each sliced file, whose plates
the API reads → upload each simulation video with its results → add the
items); `publish_review` is the same code for the import script.

A simulation video (spec 013) is the mp4 that ``sim.py render`` writes in
``<out>/videos/<scenario>.mp4``; its results and timed events are read from
``<scenario>.json`` beside it, and the variant's FEA table from ``<out>/fea.json``.

Names and codes (spec 014) come from Preflight's ``codes.yaml``: the model, its
sub-models, each piece and body (PSV3, PSV3-S2, PSV3-P03, PSV3-P03.2), mapped to
the review's parts by ``review_part_keys``.

A new review takes over the previous review of its idea (or model) by default:
parts and meshes, sliced files and plates, videos, the simulation report and
codes it does not supply; never items. Publish only what changed; a key given
again replaces the one taken over. ``carry_over=False`` starts empty;
``previous_review_id`` names another review to take over.
"""

import json
from pathlib import Path

import yaml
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


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_codes(path: str) -> dict[str, Any]:
    """The content of a codes.yaml (or .json) file, as a dict."""
    text = Path(path).expanduser().read_text(encoding="utf-8")
    data = json.loads(text) if path.lower().endswith(".json") else yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError(f"{path} does not hold a mapping of codes")
    return data


def video_upload(video: dict[str, Any], base_dir: Optional[str] = None) -> tuple[str, dict, dict]:
    """The file, form fields and extra files to upload one simulation video.

    ``video`` holds key, label, file (or file_path) and optionally variant,
    variant_label, scenario, sort_order, json, fea, poster and results. The
    scenario JSON defaults to the video's name with ``.json``; the FEA table to
    ``fea.json`` in the folder above ``videos/``. Values given win over the files.
    """
    file_path = _local(base_dir, video.get("file") or video.get("file_path") or "")
    mp4 = Path(file_path)
    sidecar = (
        Path(_local(base_dir, video["json"])) if video.get("json") else mp4.with_suffix(".json")
    )
    sim = _read_json(sidecar) if sidecar.is_file() else {}
    fea_path = (
        Path(_local(base_dir, video["fea"])) if video.get("fea") else mp4.parent.parent / "fea.json"
    )
    fea = _read_json(fea_path) if fea_path.is_file() else None
    if isinstance(fea, dict):
        fea = fea.get("parts") or fea.get("results") or [fea]
    results = video.get("results") if video.get("results") is not None else sim.get("results")
    data = {
        "key": video["key"],
        "label": video.get("label") or video["key"],
        "variant": video.get("variant") or sim.get("variant"),
        "variant_label": video.get("variant_label"),
        "scenario": video.get("scenario") or sim.get("scenario"),
        "sort_order": video.get("sort_order"),
        "duration_s": sim.get("duration_s"),
        "fps": sim.get("fps"),
        "results": json.dumps(results) if results is not None else None,
        "events": json.dumps(sim["events"]) if sim.get("events") is not None else None,
        "fea": json.dumps(fea) if fea is not None else None,
        "camera": json.dumps(sim["camera"]) if isinstance(sim.get("camera"), dict) else None,
    }
    extra = {"poster": _local(base_dir, video["poster"])} if video.get("poster") else {}
    return file_path, data, extra


async def publish_review(
    client: BatchivoClient, manifest: dict[str, Any], base_dir: Optional[str] = None
) -> dict[str, Any]:
    """Create a review from a manifest and upload everything in it; return what was made.

    Raises `BatchivoApiError` (the failed step named at the end of its detail) on the first refusal.
    """
    parts = list(manifest.get("parts") or [])
    slices = list(manifest.get("slice_files") or [])
    items = list(manifest.get("items") or [])
    videos = list(manifest.get("videos") or [])
    codes = manifest.get("codes")
    if codes is None and manifest.get("codes_path"):
        codes = read_codes(_local(base_dir, manifest["codes_path"]))
    body = {
        k: manifest.get(k)
        for k in (
            "title",
            "idea_id",
            "model_id",
            "source_label",
            "summary",
            "report_md",
            "sim_report_md",
            "previous_review_id",
        )
    }
    if manifest.get("carry_over") is not None:
        body["carry_over"] = bool(manifest["carry_over"])
    for path_key, text_key in (("report_path", "report_md"), ("sim_report_path", "sim_report_md")):
        if manifest.get(path_key) and not body.get(text_key):
            body[text_key] = Path(_local(base_dir, manifest[path_key])).read_text(encoding="utf-8")
    body["parts"] = [{k: v for k, v in p.items() if k != "file_path"} for p in parts]

    async def step(label: str, operation):
        try:
            return await operation
        except BatchivoApiError as exc:
            raise BatchivoApiError(exc.status_code, f"{exc.detail} (step: {label})") from None

    review = await step("create review", client.post(BASE, json=with_extra(body, None)))
    review_id = review["id"]
    if codes is not None:
        await step("set codes", client.put(f"{BASE}/{review_id}/codes", json=codes))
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
    for order, video in enumerate(videos):
        file_path, data, extra = video_upload({"sort_order": order, **video}, base_dir)
        await step(
            f"upload video {video['key']}",
            client.upload(
                f"{BASE}/{review_id}/videos", "file", file_path, data=data, extra_files=extra
            ),
        )
    added = []
    if items:
        added = await step(
            "add items", client.post(f"{BASE}/{review_id}/items", json={"items": items})
        )
    carried = {
        "parts": sum(1 for p in review.get("parts", []) if p.get("carried")),
        "slice_files": sum(1 for s in review.get("slice_files", []) if s.get("carried")),
        "videos": sum(1 for v in review.get("videos", []) if v.get("carried")),
    }
    return {
        "review_id": review_id,
        "previous_review_id": review.get("previous_review_id"),
        "carried_at_create": carried,
        "parts": len(parts),
        "meshes_uploaded": meshes,
        "slice_files": len(slices),
        "plates": plates,
        "videos": len(videos),
        "codes": codes is not None,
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
        videos: Optional[list[dict[str, Any]]] = None,
        sim_report_md: Optional[str] = None,
        sim_report_path: Optional[str] = None,
        codes: Optional[dict[str, Any]] = None,
        codes_path: Optional[str] = None,
        carry_over: bool = True,
        previous_review_id: Optional[str] = None,
    ) -> Any:
        manifest = {
            "carry_over": carry_over,
            "previous_review_id": previous_review_id,
            "codes": codes,
            "codes_path": codes_path,
            "videos": videos,
            "sim_report_md": sim_report_md,
            "sim_report_path": sim_report_path,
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
        except (OSError, ValueError, yaml.YAMLError) as exc:
            raise ToolError(f"A local file could not be read: {exc}") from None

    async def update_preflight_review_codes(
        review_id: str,
        codes: Optional[dict[str, Any]] = None,
        codes_path: Optional[str] = None,
    ) -> Any:
        if (codes is None) == (codes_path is None):
            raise ToolError("Give either codes (the content of codes.yaml) or codes_path")
        if codes is None:
            try:
                codes = read_codes(codes_path or "")
            except (OSError, ValueError, yaml.YAMLError) as exc:
                raise ToolError(f"The codes file could not be read: {exc}") from None
        return await call_api(client.put(f"{BASE}/{review_id}/codes", json=codes))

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

    async def upload_preflight_review_video(
        review_id: str,
        key: str,
        label: str,
        file_path: str,
        variant: Optional[str] = None,
        scenario: Optional[str] = None,
        variant_label: Optional[str] = None,
        results: Optional[dict[str, Any]] = None,
        json_path: Optional[str] = None,
        fea_path: Optional[str] = None,
        poster_path: Optional[str] = None,
        sort_order: int = 0,
    ) -> Any:
        spec = {
            "key": key,
            "label": label,
            "file": file_path,
            "variant": variant,
            "scenario": scenario,
            "variant_label": variant_label,
            "results": results,
            "json": json_path,
            "fea": fea_path,
            "poster": poster_path,
            "sort_order": sort_order,
        }
        try:
            path, data, extra = video_upload(spec)
        except (OSError, ValueError) as exc:
            raise ToolError(f"The scenario files could not be read: {exc}") from None
        return await call_api(
            client.upload(f"{BASE}/{review_id}/videos", "file", path, data=data, extra_files=extra)
        )

    async def add_preflight_review_items(review_id: str, items: list[dict[str, Any]]) -> Any:
        return await call_api(client.post(f"{BASE}/{review_id}/items", json={"items": items}))

    async def reply_preflight_review_item(
        review_id: str,
        item_id: str,
        body: str,
        video_key: Optional[str] = None,
        time_s: Optional[float] = None,
    ) -> Any:
        payload: dict[str, Any] = {"body": body}
        if video_key is not None:
            payload |= {"video_key": video_key, "time_s": time_s}
        return await call_api(
            client.post(f"{BASE}/{review_id}/items/{item_id}/replies", json=payload)
        )

    async def get_preflight_review(review_id: str) -> Any:
        return await call_api(client.get(f"{BASE}/{review_id}"))

    async def list_preflight_reviews(
        idea_id: Optional[str] = None, model_id: Optional[str] = None
    ) -> Any:
        return await call_api(client.get(BASE, params={"idea_id": idea_id, "model_id": model_id}))

    async def get_preflight_review_feedback(review_id: str, since: Optional[str] = None) -> Any:
        return await call_api(client.get(f"{BASE}/{review_id}/events", params={"since": since}))

    async def get_model_vocabulary(model_id: str) -> Any:
        return await call_api(client.get(f"{BASE}/vocabulary", params={"model_id": model_id}))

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
            "'<slice key>#<N>', object_name, layer, optional position [x,y,z] mm on the bed} or {video_key, time_s, label} or "
            "{code} alone; any anchor may carry the code it is about]}], "
            "simulation videos [{key, label, variant, variant_label, scenario, file (.mp4), "
            "json (default <file>.json), fea (default ../fea.json), poster}] and "
            "sim_report_path (sim/sim.md), and names and codes: codes (content of Preflight's "
            "codes.yaml) or codes_path (codes.yaml), applied to the parts its "
            "review_part_keys names. Relative file paths are read from base_dir. "
            "By default the new review takes over the newest review of the same idea (or model): "
            "its parts and meshes, sliced files and plates, videos, sim report and codes, never "
            "its items; send only what changed, a key sent again replaces the one taken over. "
            "carry_over=false starts empty; previous_review_id takes over another review. "
            "Returns the review id, the review it took over, what it carried and counts.",
            publish_preflight_review,
        ),
        write_tool(
            "update_preflight_review_codes",
            "Set Preflight's names and codes on a review from codes.yaml (codes_path, YAML or "
            "JSON) or its content (codes): model {code, name}, submodels [{code, name, pieces}], "
            "pieces and tests [{code, name, submodel, bodies [{code, name, solid_index}]}] and "
            "review_part_keys {part key: code}. Codes look like PSV3, PSV3-S2, PSV3-P03, "
            "PSV3-P03.2 (and zones PSV3-P03.2:col in text). Applying the same file again "
            "changes nothing. Cite codes in item titles, bodies and replies: the app links them "
            "to their pieces.",
            update_preflight_review_codes,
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
            "upload_preflight_review_video",
            "Add a rendered simulation scenario (local .mp4 from `sim.py render`, max 200 MB) "
            "to a review. Its results and timed events are read from the scenario JSON beside "
            "it (or json_path), the variant's FEA table from ../fea.json (or fea_path); "
            "`results` overrides the JSON's. Optional poster image (PNG/JPEG). Anchor items on "
            "it with {video_key: key, time_s}.",
            upload_preflight_review_video,
        ),
        write_tool(
            "add_preflight_review_items",
            "Add findings, suggestions or open questions to a review, with their anchors on "
            "parts (point), plates (object, layer) and simulation videos (video_key, time_s, "
            "label), sketches of the review's idea (sketch_entry_id, position [x, y] in 0-1) "
            "or a Preflight code alone ({code: 'PSV3-P03.2:col'}: on the piece holding it). "
            "Any anchor may also carry the code it is about. An item can carry several kinds "
            "of anchors. Numbers are unique per kind.",
            add_preflight_review_items,
        ),
        write_tool(
            "reply_preflight_review_item",
            "Reply in an item's thread (recorded as from the agent), optionally at a time of a "
            "simulation video (video_key, time_s). Accepting or rejecting is the operator's "
            "decision and is not available to the agent.",
            reply_preflight_review_item,
        ),
        read_tool(
            "get_preflight_review",
            "A review with its parts, sliced plates, simulation videos (results, events, FEA), "
            "items (findings, suggestions, questions and the operator's notes), anchors, each "
            "item's status (open/accepted/rejected, who and when) and thread.",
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
            "status), the author, the source (app or agent), the status before and after, and "
            "video_key/time_s when made while watching a simulation video. The operator's notes "
            "(item kind note: comments on the 3D model, a plate, a sketch or the whole review) "
            "appear as their first comment; item_anchors says where each item sits: part_key "
            "and position [x,y,z], plate_key/object_name/layer (and the clicked point on the bed, position [x,y,z] mm), sketch_entry_id and position "
            "[x,y] (0-1), video_key/time_s, and the Preflight code it is about. No anchor means "
            "the whole review. Resolve codes with codes.yaml before acting.",
            get_preflight_review_feedback,
        ),
        read_tool(
            "get_model_vocabulary",
            "How a Batchivo model's parts are named: its Preflight model code and name, "
            "sub-models, and pieces and test pieces (code, name, review part key, sub-model, "
            "CAD bodies), from the model's most recent review with codes. 404 when none.",
            get_model_vocabulary,
        ),
    ]
