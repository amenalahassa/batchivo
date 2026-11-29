"""Preflight review API (specs 012 and 013, contracts/api.md).

Viewers read; members and above publish, reply and decide. Deciding (accept,
reject, reopen) and deleting stay JWT-only: the operator decides, the agent
only reads the decisions back (`app/auth/api_token_policy.py`). Files are served
only to signed-in users of the shop (``Cache-Control: private``).
"""

import json
from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)

from app.auth.api_tokens import token_context
from app.auth.dependencies import CurrentTenant, CurrentUser, RequireMember, TenantDB
from app.schemas.preflight_review import (
    KEY_PATTERN,
    CodesIn,
    DecisionIn,
    EventResponse,
    FeedbackList,
    ItemResponse,
    ModelVocabulary,
    ItemsIn,
    NoteIn,
    PartResponse,
    PartsIn,
    ReplyIn,
    ReviewCreate,
    ReviewDetail,
    ReviewList,
    ReviewUpdate,
    SliceFileResponse,
    VideoResponse,
)
from app.services.preflight_review_service import PreflightReviewService, ReviewError

router = APIRouter()

PREFIX = "/preflight-reviews"
PRIVATE = {"Cache-Control": "private, max-age=3600"}


def _error(exc: ReviewError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


def _service(request: Request, db, tenant, user) -> PreflightReviewService:
    source = "agent" if token_context(request) is not None else "app"
    return PreflightReviewService(db, tenant, user, source=source)


@router.post(PREFIX, response_model=ReviewDetail, status_code=status.HTTP_201_CREATED)
async def create_review(
    data: ReviewCreate,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> ReviewDetail:
    """Create a review, optionally with its part definitions."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.create(data)
    except ReviewError as exc:
        raise _error(exc) from exc
    await db.commit()
    return await service.detail(review.id)


@router.get(PREFIX, response_model=ReviewList)
async def list_reviews(
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
    idea_id: Optional[UUID] = None,
    model_id: Optional[UUID] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> ReviewList:
    """Reviews, newest first, by idea or model."""
    service = _service(request, db, tenant, user)
    rows, total = await service.list_reviews(idea_id, model_id, skip, limit)
    return ReviewList(items=await service.summaries(rows), total=total)


@router.get(PREFIX + "/vocabulary", response_model=ModelVocabulary)
async def get_model_vocabulary(
    model_id: UUID, request: Request, user: CurrentUser, tenant: CurrentTenant, db: TenantDB
) -> ModelVocabulary:
    """How a model's parts are named: its codes, from its most recent coded review (015)."""
    try:
        return await _service(request, db, tenant, user).vocabulary(model_id)
    except ReviewError as exc:
        raise _error(exc) from exc


@router.get(PREFIX + "/{review_id}", response_model=ReviewDetail)
async def get_review(
    review_id: UUID, request: Request, user: CurrentUser, tenant: CurrentTenant, db: TenantDB
) -> ReviewDetail:
    """A review with its parts, plates, items, anchors and threads."""
    service = _service(request, db, tenant, user)
    try:
        return await service.detail(review_id)
    except ReviewError as exc:
        raise _error(exc) from exc


@router.patch(PREFIX + "/{review_id}", response_model=ReviewDetail)
async def update_review(
    review_id: UUID,
    data: ReviewUpdate,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> ReviewDetail:
    """Change a review's title, summary, report or links."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        await service.update(review, data)
    except ReviewError as exc:
        raise _error(exc) from exc
    await db.commit()
    return await service.detail(review_id)


@router.delete(PREFIX + "/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(
    review_id: UUID,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> Response:
    """Delete a review with everything in it."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        await service.delete(review)
    except ReviewError as exc:
        raise _error(exc) from exc
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    PREFIX + "/{review_id}/parts",
    response_model=list[PartResponse],
    status_code=status.HTTP_201_CREATED,
)
async def add_parts(
    review_id: UUID,
    data: PartsIn,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> list[PartResponse]:
    """Add part definitions (their meshes are uploaded one by one)."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        rows = await service.add_parts(review, data.parts)
    except ReviewError as exc:
        raise _error(exc) from exc
    await db.commit()
    return [service.part_response(r) for r in rows]


@router.put(PREFIX + "/{review_id}/parts/{key}/file", response_model=PartResponse)
async def upload_part_file(
    review_id: UUID,
    key: str,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
    file: UploadFile = File(...),
) -> PartResponse:
    """Attach (or replace) a part's STL mesh."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        await service.save_part_file(review, key, file)
        await db.commit()
        review = await service.get(review_id)
        return service.part_response(service._part(review, key))
    except ReviewError as exc:
        raise _error(exc) from exc


@router.get(PREFIX + "/{review_id}/parts/{key}/file")
async def get_part_file(
    review_id: UUID,
    key: str,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
) -> Response:
    """A part's STL mesh."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        content, filename = await service.open_part_file(review, key)
    except ReviewError as exc:
        raise _error(exc) from exc
    return Response(
        content=content,
        media_type="model/stl",
        headers={**PRIVATE, "Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.post(
    PREFIX + "/{review_id}/slice-files",
    response_model=SliceFileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_slice_file(
    review_id: UUID,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
    file: UploadFile = File(...),
    key: str = Form(..., pattern=KEY_PATTERN),
    label: str = Form(..., min_length=1, max_length=200),
    variant: Optional[str] = Form(None, max_length=64),
    sort_order: int = Form(0),
) -> SliceFileResponse:
    """Upload a Bambu Studio .gcode.3mf; its plates are read from it."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        sliced = await service.add_slice_file(review, key, label, variant, file, sort_order)
        sliced_id = sliced.id
        await db.commit()
        review = await service.get(review_id)
    except ReviewError as exc:
        raise _error(exc) from exc
    sliced = next(s for s in review.slice_files if s.id == sliced_id)
    return service.slice_file_response(sliced)


@router.get(PREFIX + "/{review_id}/slice-files/{key}/file")
async def get_slice_file(
    review_id: UUID,
    key: str,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
) -> Response:
    """A sliced project, as uploaded."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        content, filename = await service.open_slice_file(review, key)
    except ReviewError as exc:
        raise _error(exc) from exc
    return Response(
        content=content,
        media_type="application/vnd.ms-package.3dmanufacturing-3dmodel+xml",
        headers={**PRIVATE, "Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get(PREFIX + "/{review_id}/plates/{plate_id}/image")
async def get_plate_image(
    review_id: UUID,
    plate_id: UUID,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
) -> Response:
    """The slicer's image of a plate."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        content = await service.open_plate_image(review, plate_id)
    except ReviewError as exc:
        raise _error(exc) from exc
    return Response(content=content, media_type="image/png", headers=PRIVATE)


@router.put(PREFIX + "/{review_id}/codes", response_model=ReviewDetail)
async def set_review_codes(
    review_id: UUID,
    data: CodesIn,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> ReviewDetail:
    """Set Preflight's names and codes (the content of codes.yaml) on a review (spec 014)."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        await service.apply_codes(review, data)
    except ReviewError as exc:
        raise _error(exc) from exc
    await db.commit()
    return await service.detail(review_id)


def _json_field(raw: Optional[str], name: str, kind: type, limit: int = 1_000_000):
    """A JSON form field of a multipart upload, of the given type, or None."""
    if raw is None or raw == "":
        return None
    if len(raw) > limit:
        raise HTTPException(status_code=422, detail=f"{name} is too large")
    try:
        value = json.loads(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"{name} is not valid JSON") from exc
    if not isinstance(value, kind):
        raise HTTPException(
            status_code=422, detail=f"{name} must be a JSON {'object' if kind is dict else 'list'}"
        )
    return value


@router.post(
    PREFIX + "/{review_id}/videos",
    response_model=VideoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_video(
    review_id: UUID,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
    file: UploadFile = File(...),
    poster: Optional[UploadFile] = File(None),
    key: str = Form(..., pattern=KEY_PATTERN),
    label: str = Form(..., min_length=1, max_length=200),
    variant: Optional[str] = Form(None, max_length=64),
    variant_label: Optional[str] = Form(None, max_length=200),
    scenario: Optional[str] = Form(None, max_length=64),
    sort_order: int = Form(0),
    duration_s: Optional[float] = Form(None, ge=0),
    fps: Optional[float] = Form(None, gt=0, le=1000),
    results: Optional[str] = Form(None),
    events: Optional[str] = Form(None),
    fea: Optional[str] = Form(None),
    camera: Optional[str] = Form(None),
) -> VideoResponse:
    """Upload a rendered simulation scenario (mp4) with what the simulation recorded."""
    fields = {
        "results": _json_field(results, "results", dict),
        "events": _json_field(events, "events", list),
        "fea": _json_field(fea, "fea", list),
        "camera": _json_field(camera, "camera", dict),
    }
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        video = await service.add_video(
            review,
            key=key,
            label=label,
            upload=file,
            variant=variant,
            variant_label=variant_label,
            scenario=scenario,
            sort_order=sort_order,
            duration_s=duration_s,
            fps=fps,
            poster=poster,
            **fields,
        )
    except ReviewError as exc:
        raise _error(exc) from exc
    await db.commit()
    await db.refresh(video)
    return service.video_response(video)


@router.get(PREFIX + "/{review_id}/videos/{key}/file")
async def get_video_file(
    review_id: UUID,
    key: str,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
) -> Response:
    """A simulation video, as uploaded."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        content, filename = await service.open_video(review, key)
    except ReviewError as exc:
        raise _error(exc) from exc
    headers = {**PRIVATE, "Content-Disposition": f'inline; filename="{filename}"'}
    return Response(content=content, media_type="video/mp4", headers=headers)


@router.get(PREFIX + "/{review_id}/videos/{key}/poster")
async def get_video_poster(
    review_id: UUID,
    key: str,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
) -> Response:
    """The poster image of a simulation video."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        content, media_type = await service.open_video_poster(review, key)
    except ReviewError as exc:
        raise _error(exc) from exc
    return Response(content=content, media_type=media_type, headers=PRIVATE)


@router.post(
    PREFIX + "/{review_id}/notes",
    response_model=ItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_note(
    review_id: UUID,
    data: NoteIn,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> ItemResponse:
    """Add a note (N1, N2…), e.g. at the current time of a video; its text opens its thread."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        note = await service.add_note(review, data)
        note_id = note.id
    except ReviewError as exc:
        raise _error(exc) from exc
    await db.commit()
    return await service.item_response(review, note_id)


@router.post(
    PREFIX + "/{review_id}/items",
    response_model=list[ItemResponse],
    status_code=status.HTTP_201_CREATED,
)
async def add_items(
    review_id: UUID,
    data: ItemsIn,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> list[ItemResponse]:
    """Add findings, suggestions or questions with their anchors."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        rows = await service.add_items(review, data.items)
        ids = [r.id for r in rows]
        await db.commit()
        detail = await service.detail(review_id)
    except ReviewError as exc:
        raise _error(exc) from exc
    by_id = {i.id: i for i in detail.items}
    return [by_id[i] for i in ids]


@router.post(
    PREFIX + "/{review_id}/items/{item_id}/replies",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reply_to_item(
    review_id: UUID,
    item_id: UUID,
    data: ReplyIn,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> EventResponse:
    """Reply in an item's thread."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        event = await service.reply(review, item_id, data.body, data.video_key, data.time_s)
    except ReviewError as exc:
        raise _error(exc) from exc
    await db.commit()
    await db.refresh(event)
    return await service.event_response(event, review)


@router.post(PREFIX + "/{review_id}/items/{item_id}/decision", response_model=ItemResponse)
async def decide_item(
    review_id: UUID,
    item_id: UUID,
    data: DecisionIn,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    _member: RequireMember,
    db: TenantDB,
) -> ItemResponse:
    """Accept, reject or reopen an item; the decision is kept in its history."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        await service.decide(review, item_id, data.status, data.reason)
        await db.commit()
        return await service.item_response(review, item_id)
    except ReviewError as exc:
        raise _error(exc) from exc


@router.get(PREFIX + "/{review_id}/events", response_model=FeedbackList)
async def list_review_events(
    review_id: UUID,
    request: Request,
    user: CurrentUser,
    tenant: CurrentTenant,
    db: TenantDB,
    since: Optional[datetime] = None,
) -> FeedbackList:
    """Replies and decisions, oldest first; only those after ``since`` when given."""
    service = _service(request, db, tenant, user)
    try:
        review = await service.get(review_id)
        events = await service.feedback(review, since)
    except ReviewError as exc:
        raise _error(exc) from exc
    return FeedbackList(review_id=review_id, items=events)
