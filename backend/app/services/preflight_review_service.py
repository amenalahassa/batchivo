"""Preflight reviews: publish, read, reply, decide (specs 012 and 013).

Rules:
- Every row belongs to the shop; an idea, model, part, plate or item of another
  shop answers 404, like one that does not exist.
- Parts and sliced files are named by a key unique in the review; a plate's key
  is ``<sliced file key>#<N>``. Anchors name keys, and an anchor on an object
  must name an object the plate lists.
- A reply or a decision is an immutable event. A decision also sets the item's
  current status, who set it and when, in the same transaction; the history is
  the list of decision events, never rewritten.
- Simulation videos (spec 013) are mp4 files with what the simulation recorded
  (results, timed events, the variant's FEA table), stored as uploaded. An item
  can be anchored at a time of a video, a reply can be made at a time, and an
  operator can add a note (an item of kind ``note``) whose text opens its thread.
- Codes (spec 014) follow Preflight's nomenclature: the model, its sub-models,
  each part (piece or test coupon) and its CAD bodies. ``apply_codes`` takes the
  content of ``codes.yaml`` and sets them on the parts its ``review_part_keys`` names.
- Files go through ``ImageStorage`` under the ``preflight_reviews`` owner type and
  are served to signed-in users of the shop only.
- A new review takes over the previous review of its idea (or model): parts and
  meshes, sliced files and plates, videos, the simulation report and the codes it
  does not supply itself; never items. Taken-over rows are ``carried`` and share
  the stored files; supplying a carried key again replaces that row. A stored file
  is deleted only when no row of the shop references it any more.
"""

import logging
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Iterable, Optional

from fastapi import UploadFile
from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models.idea import Idea, IdeaEntry
from app.models.model import Model
from app.models.preflight_review import (
    PreflightReview,
    PreflightReviewAnchor,
    PreflightReviewEvent,
    PreflightReviewItem,
    PreflightReviewPart,
    PreflightReviewPlate,
    PreflightReviewSliceFile,
    PreflightReviewVideo,
)
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.model_file_version import PersonRef
from app.schemas.preflight_review import (
    AnchorResponse,
    EventResponse,
    FeedbackEvent,
    CodesIn,
    ModelVocabulary,
    SketchResponse,
    SubmodelResponse,
    VocabularyPiece,
    ItemIn,
    ItemResponse,
    NoteIn,
    PartIn,
    PartResponse,
    PlateResponse,
    ReviewCreate,
    ReviewDetail,
    ReviewSummary,
    ReviewUpdate,
    SliceFileResponse,
    StatusCounts,
    VideoResponse,
)
from app.services.image_storage import ImageStorage, ImageStorageError, get_image_storage
from app.services.preflight_review_slices import SlicedFileError, read_sliced_file

logger = logging.getLogger(__name__)

OWNER_TYPE = "preflight_reviews"
STL_MAX_BYTES = 100 * 1024 * 1024
SLICE_MAX_BYTES = 100 * 1024 * 1024
VIDEO_MAX_BYTES = 200 * 1024 * 1024
POSTER_MAX_BYTES = 5 * 1024 * 1024
POSTER_TYPES = {b"\x89PNG": ("image/png", ".png"), b"\xff\xd8\xff": ("image/jpeg", ".jpg")}
# What supplying a carried part's key again replaces (the mesh stays until a new upload).
REPLACED_PART_FIELDS = (
    "label",
    "kind",
    "placement",
    "members",
    "figures",
    "sort_order",
    "code",
    "name",
    "submodel_code",
    "bodies",
)


class ReviewError(Exception):
    """A request the service refuses; ``status_code`` is the HTTP status to answer."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def looks_like_stl(content: bytes) -> bool:
    """A binary STL (80-byte header, count, 50 bytes per triangle) or an ASCII one."""
    if len(content) >= 84:
        count = int.from_bytes(content[80:84], "little")
        if count > 0 and len(content) == 84 + 50 * count:
            return True
    head = content[:512].lstrip().lower()
    return head.startswith(b"solid") and b"facet" in content[:4096].lower()


async def _read_upload(upload: UploadFile, limit: int) -> bytes:
    content = await upload.read(limit + 1)
    if len(content) > limit:
        raise ReviewError(f"File too large: the limit is {limit // (1024 * 1024)} MB", 413)
    if not content:
        raise ReviewError("The file is empty")
    return content


def looks_like_mp4(content: bytes) -> bool:
    """An ISO base media file: its first box is ``ftyp``."""
    return len(content) >= 12 and content[4:8] == b"ftyp"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PreflightReviewService:
    """A tenant's Preflight reviews."""

    def __init__(
        self,
        db: AsyncSession,
        tenant: Tenant,
        user: Optional[User] = None,
        storage: Optional[ImageStorage] = None,
        source: str = "app",
    ):
        self.db = db
        self.tenant = tenant
        self.user = user
        self.storage = storage or get_image_storage()
        self.source = source

    # ------------------------------------------------------------- loading

    async def _owned(self, model, row_id: Optional[uuid.UUID], label: str) -> None:
        if row_id is None:
            return
        found = await self.db.scalar(
            select(model.id).where(model.id == row_id, model.tenant_id == self.tenant.id)
        )
        if found is None:
            raise ReviewError(f"{label} not found", 404)

    async def get(self, review_id: uuid.UUID) -> PreflightReview:
        review = await self.db.scalar(
            select(PreflightReview)
            .where(PreflightReview.id == review_id, PreflightReview.tenant_id == self.tenant.id)
            .options(
                selectinload(PreflightReview.parts),
                selectinload(PreflightReview.slice_files).selectinload(
                    PreflightReviewSliceFile.plates
                ),
                selectinload(PreflightReview.videos),
                selectinload(PreflightReview.items).selectinload(PreflightReviewItem.anchors),
                selectinload(PreflightReview.items).selectinload(PreflightReviewItem.events),
            )
            .execution_options(populate_existing=True)
        )
        if review is None:
            raise ReviewError("Review not found", 404)
        return review

    def _part(self, review: PreflightReview, key: str) -> PreflightReviewPart:
        for part in review.parts:
            if part.key == key:
                return part
        raise ReviewError(f"Part '{key}' not found in this review", 404)

    def _slice_file(self, review: PreflightReview, key: str) -> PreflightReviewSliceFile:
        for sliced in review.slice_files:
            if sliced.key == key:
                return sliced
        raise ReviewError(f"Sliced file '{key}' not found in this review", 404)

    def _video(self, review: PreflightReview, key: str) -> PreflightReviewVideo:
        for video in review.videos:
            if video.key == key:
                return video
        raise ReviewError(f"Video '{key}' not found in this review", 404)

    def _item(self, review: PreflightReview, item_id: uuid.UUID) -> PreflightReviewItem:
        for item in review.items:
            if item.id == item_id:
                return item
        raise ReviewError("Item not found in this review", 404)

    # --------------------------------------------------------------- review

    async def create(self, data: ReviewCreate) -> PreflightReview:
        await self._owned(Idea, data.idea_id, "Idea")
        await self._owned(Model, data.model_id, "Model")
        if data.previous_review_id is not None and not data.carry_over:
            raise ReviewError("previous_review_id needs carry_over")
        if data.parts:
            self._check_new_keys([], [p.key for p in data.parts], "part")
            self._check_part_codes([], [p.code for p in data.parts if p.code])
        source = await self._source_review(data)
        review = PreflightReview(
            tenant_id=self.tenant.id,
            idea_id=data.idea_id,
            model_id=data.model_id,
            title=data.title.strip(),
            source_label=data.source_label,
            summary=data.summary,
            report_md=data.report_md,
            sim_report_md=data.sim_report_md,
            model_code=data.model_code,
            model_name=data.model_name,
            submodels=[{"code": s.code, "name": s.name} for s in data.submodels],
            created_by_user_id=self.user.id if self.user else None,
        )
        self.db.add(review)
        await self.db.flush()
        if source is not None:
            self._carry(review, source, data)
            await self.db.flush()
        if data.parts:
            await self.add_parts(await self.get(review.id), data.parts)
        logger.info(
            f"Created Preflight review {review.id} for tenant {self.tenant.id}"
            + (f", taking over review {source.id}" if source is not None else "")
        )
        return review

    async def _source_review(self, data: ReviewCreate) -> Optional[PreflightReview]:
        """The review a new one takes over: the one named, else the newest of its idea/model."""
        if not data.carry_over:
            return None
        if data.previous_review_id is not None:
            return await self.get(data.previous_review_id)
        query = select(PreflightReview.id).where(PreflightReview.tenant_id == self.tenant.id)
        if data.idea_id is not None:
            query = query.where(PreflightReview.idea_id == data.idea_id)
        elif data.model_id is not None:
            query = query.where(PreflightReview.model_id == data.model_id)
        else:
            return None
        found = await self.db.scalar(
            query.order_by(PreflightReview.created_at.desc(), PreflightReview.id.desc()).limit(1)
        )
        return await self.get(found) if found is not None else None

    def _carry(self, review: PreflightReview, source: PreflightReview, data: ReviewCreate) -> None:
        """Copy the source's rows into the new review; the stored files are shared, not copied."""
        review.previous_review_id = source.id
        if data.sim_report_md is None:
            review.sim_report_md = source.sim_report_md
        if data.model_code is None:
            review.model_code = source.model_code
            review.model_name = data.model_name or source.model_name
            if not data.submodels:
                review.submodels = list(source.submodels or [])
        same = ("label", "sort_order", "file_url", "original_filename", "file_size")
        for part in source.parts:
            self.db.add(
                PreflightReviewPart(
                    tenant_id=self.tenant.id,
                    review_id=review.id,
                    key=part.key,
                    kind=part.kind,
                    placement=part.placement,
                    members=list(part.members or []),
                    figures=dict(part.figures or {}),
                    code=part.code,
                    name=part.name,
                    submodel_code=part.submodel_code,
                    bodies=list(part.bodies or []),
                    carried=True,
                    **{name: getattr(part, name) for name in same},
                )
            )
        for sliced in source.slice_files:
            copy = PreflightReviewSliceFile(
                tenant_id=self.tenant.id,
                review_id=review.id,
                key=sliced.key,
                variant=sliced.variant,
                slicer=sliced.slicer,
                carried=True,
                **{name: getattr(sliced, name) for name in same},
            )
            copy.plates = [
                PreflightReviewPlate(
                    tenant_id=self.tenant.id,
                    review_id=review.id,
                    plate_index=plate.plate_index,
                    key=plate.key,
                    print_time_s=plate.print_time_s,
                    weight_g=plate.weight_g,
                    support_used=plate.support_used,
                    layer_count=plate.layer_count,
                    max_z_mm=plate.max_z_mm,
                    warnings=list(plate.warnings or []),
                    objects=list(plate.objects or []),
                    image_url=plate.image_url,
                )
                for plate in sliced.plates
            ]
            self.db.add(copy)
        for video in source.videos:
            self.db.add(
                PreflightReviewVideo(
                    tenant_id=self.tenant.id,
                    review_id=review.id,
                    key=video.key,
                    variant=video.variant,
                    variant_label=video.variant_label,
                    scenario=video.scenario,
                    poster_url=video.poster_url,
                    duration_s=video.duration_s,
                    fps=video.fps,
                    camera=dict(video.camera) if video.camera is not None else None,
                    results=dict(video.results or {}),
                    events=list(video.events or []),
                    fea=list(video.fea or []),
                    carried=True,
                    **{name: getattr(video, name) for name in same},
                )
            )

    async def update(self, review: PreflightReview, data: ReviewUpdate) -> None:
        changes = data.model_dump(exclude_unset=True)
        if "title" in changes and changes["title"] is None:
            raise ReviewError("A review needs a title")
        await self._owned(Idea, changes.get("idea_id"), "Idea")
        await self._owned(Model, changes.get("model_id"), "Model")
        if "submodels" in changes:
            changes["submodels"] = [
                {"code": s["code"], "name": s["name"]} for s in changes["submodels"] or []
            ]
        for name, value in changes.items():
            setattr(review, name, value.strip() if name == "title" else value)
        await self.db.flush()

    async def delete(self, review: PreflightReview) -> None:
        urls = [p.file_url for p in review.parts if p.file_url]
        urls += [s.file_url for s in review.slice_files]
        urls += [p.image_url for s in review.slice_files for p in s.plates if p.image_url]
        urls += [v.file_url for v in review.videos]
        urls += [v.poster_url for v in review.videos if v.poster_url]
        # The database cascades to every child row (anchors reference parts and
        # plates, which the ORM does not know about), so delete with one statement.
        await self.db.execute(
            sa_delete(PreflightReview).where(
                PreflightReview.id == review.id, PreflightReview.tenant_id == self.tenant.id
            )
        )
        self.db.expunge(review)
        await self._release(urls)

    async def _release(self, urls: Iterable[Optional[str]]) -> None:
        """Delete the stored files no row of the shop references any more (a review that
        took over another shares its files)."""
        columns = (
            PreflightReviewPart.file_url,
            PreflightReviewSliceFile.file_url,
            PreflightReviewPlate.image_url,
            PreflightReviewVideo.file_url,
            PreflightReviewVideo.poster_url,
        )
        for url in dict.fromkeys(u for u in urls if u):
            used = False
            for column in columns:
                table = column.class_
                found = await self.db.scalar(
                    select(table.id)
                    .where(table.tenant_id == self.tenant.id, column == url)
                    .limit(1)
                )
                if found is not None:
                    used = True
                    break
            if not used:
                await self.storage.delete_image(url)

    async def list_reviews(
        self,
        idea_id: Optional[uuid.UUID] = None,
        model_id: Optional[uuid.UUID] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[PreflightReview], int]:
        query = select(PreflightReview).where(PreflightReview.tenant_id == self.tenant.id)
        if idea_id is not None:
            query = query.where(PreflightReview.idea_id == idea_id)
        if model_id is not None:
            query = query.where(PreflightReview.model_id == model_id)
        total = await self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = (
            await self.db.scalars(
                query.order_by(PreflightReview.created_at.desc()).offset(skip).limit(limit)
            )
        ).all()
        return list(rows), int(total)

    # ---------------------------------------------------------------- parts

    def _new_part(self, review: PreflightReview, part: PartIn) -> PreflightReviewPart:
        return PreflightReviewPart(
            tenant_id=self.tenant.id,
            review_id=review.id,
            key=part.key,
            label=part.label.strip(),
            kind=part.kind,
            placement=part.placement,
            members=list(part.members),
            figures=dict(part.figures),
            sort_order=part.sort_order,
            code=part.code,
            name=part.name,
            submodel_code=part.submodel_code,
            bodies=[b.model_dump(exclude_none=True) for b in part.bodies],
        )

    @staticmethod
    def _check_part_codes(existing: Iterable[str], new: list[str]) -> None:
        taken = set(existing)
        for code in new:
            if code in taken:
                raise ReviewError(f"Code {code} is already given to another part of this review")
            taken.add(code)

    async def apply_codes(self, review: PreflightReview, codes: CodesIn) -> None:
        """Set the nomenclature of ``codes.yaml`` on the review and the parts it names."""
        parts = {p.key: p for p in review.parts}
        unknown = [k for k in codes.review_part_keys if k not in parts]
        if unknown:
            raise ReviewError(f"review_part_keys names parts this review does not have: {unknown}")
        pieces = {p.code: p for p in codes.pieces + codes.tests}
        missing = [c for c in codes.review_part_keys.values() if c not in pieces]
        if missing:
            raise ReviewError(f"review_part_keys maps to codes with no piece or test: {missing}")
        self._check_part_codes([], list(codes.review_part_keys.values()))
        member_of = {code: s.code for s in codes.submodels for code in s.pieces}
        named = set(codes.review_part_keys)
        # Parts this file does not name keep their codes, unless one now goes elsewhere.
        kept = [p.code for k, p in parts.items() if k not in named and p.code]
        self._check_part_codes(kept, list(codes.review_part_keys.values()))
        review.model_code = codes.model.code
        review.model_name = codes.model.name
        review.submodels = [{"code": s.code, "name": s.name} for s in codes.submodels]
        # Clear first, so swapping two codes does not trip the unique index.
        for key in named:
            parts[key].code = None
        await self.db.flush()
        for key, code in codes.review_part_keys.items():
            piece = pieces[code]
            part = parts[key]
            part.code = code
            part.name = piece.name
            part.submodel_code = piece.submodel or member_of.get(code)
            part.bodies = [b.model_dump(exclude_none=True) for b in piece.bodies]
        await self.db.flush()

    @staticmethod
    def _check_new_keys(existing: Iterable[str], new: list[str], label: str) -> None:
        taken = set(existing)
        for key in new:
            if key in taken:
                raise ReviewError(f"A {label} with key '{key}' already exists in this review", 409)
            taken.add(key)

    async def add_parts(self, review: PreflightReview, parts: list[PartIn]) -> list:
        """Add parts; a key carried from the previous review is replaced in place (its mesh
        stays until a new one is uploaded)."""
        carried = {p.key: p for p in review.parts if p.carried}
        self._check_new_keys(
            [p.key for p in review.parts if not p.carried], [p.key for p in parts], "part"
        )
        new_codes = [p.code for p in parts if p.code]
        replaced = {p.key for p in parts if p.key in carried}
        # A carried part gives up a code that a supplied part now takes.
        for row in carried.values():
            if row.key in replaced or (row.code and row.code in new_codes):
                row.code = None
        self._check_part_codes(
            [p.code for p in review.parts if p.code and p.key not in replaced], new_codes
        )
        await self.db.flush()
        rows = []
        for part in parts:
            if part.key in carried:
                row = carried[part.key]
                fresh = self._new_part(review, part)
                for name in REPLACED_PART_FIELDS:
                    setattr(row, name, getattr(fresh, name))
                row.carried = False
            else:
                row = self._new_part(review, part)
                self.db.add(row)
            rows.append(row)
        await self.db.flush()
        return rows

    async def save_part_file(self, review: PreflightReview, key: str, upload: UploadFile) -> None:
        part = self._part(review, key)
        name = (upload.filename or "").lower()
        if not name.endswith(".stl"):
            raise ReviewError("A part's mesh must be an .stl file")
        content = await _read_upload(upload, STL_MAX_BYTES)
        if not looks_like_stl(content):
            raise ReviewError("This file is not a valid STL mesh")
        stored = await self._store(content, ".stl", "model/stl")
        previous = part.file_url
        part.file_url = stored["file_url"]
        part.file_size = stored["file_size"]
        part.original_filename = (upload.filename or "")[:255] or None
        part.carried = False
        await self.db.flush()
        await self._release([previous])

    async def open_part_file(self, review: PreflightReview, key: str) -> tuple[bytes, str]:
        part = self._part(review, key)
        if not part.file_url:
            raise ReviewError(f"Part '{key}' has no mesh yet", 404)
        return await self._open(part.file_url), part.original_filename or f"{part.key}.stl"

    async def _store(self, content: bytes, extension: str, content_type: str) -> dict:
        try:
            return await self.storage.save_file(
                content,
                owner_type=OWNER_TYPE,
                owner_id=str(self.tenant.id),
                extension=extension,
                content_type=content_type,
            )
        except ImageStorageError as exc:
            raise ReviewError(str(exc)) from exc

    async def _open(self, url: str) -> bytes:
        try:
            return await self.storage.get_file(url)
        except ImageStorageError as exc:
            raise ReviewError("The stored file could not be read", 404) from exc

    # ---------------------------------------------------------- sliced files

    async def add_slice_file(
        self,
        review: PreflightReview,
        key: str,
        label: str,
        variant: Optional[str],
        upload: UploadFile,
        sort_order: int = 0,
    ) -> PreflightReviewSliceFile:
        self._check_new_keys(
            [s.key for s in review.slice_files if not s.carried], [key], "sliced file"
        )
        if not (upload.filename or "").lower().endswith(".3mf"):
            raise ReviewError("A sliced file must be a Bambu Studio .gcode.3mf")
        content = await _read_upload(upload, SLICE_MAX_BYTES)
        try:
            reading = read_sliced_file(content)
        except SlicedFileError as exc:
            raise ReviewError(str(exc)) from exc
        stored = await self._store(
            content, ".3mf", "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"
        )
        await self._drop_carried(review, review.slice_files, key)
        sliced = PreflightReviewSliceFile(
            tenant_id=self.tenant.id,
            review_id=review.id,
            key=key,
            label=label.strip(),
            variant=variant,
            slicer=reading.slicer,
            sort_order=sort_order,
            file_url=stored["file_url"],
            file_size=stored["file_size"],
            original_filename=(upload.filename or "")[:255] or None,
        )
        self.db.add(sliced)
        await self.db.flush()
        for plate in reading.plates:
            image_url = None
            if plate.image_png:
                try:
                    saved = await self.storage.save_image(
                        plate.image_png,
                        "image/png",
                        str(self.tenant.id),
                        owner_type=OWNER_TYPE,
                        display_size=None,
                    )
                    image_url = saved["image_url"]
                    # The plate image is small: its thumbnail is not used.
                    await self.storage.delete_image(saved["thumbnail_url"])
                except ImageStorageError as exc:
                    logger.warning(f"Plate image of {key}#{plate.index} not stored: {exc}")
            self.db.add(
                PreflightReviewPlate(
                    tenant_id=self.tenant.id,
                    review_id=review.id,
                    slice_file_id=sliced.id,
                    plate_index=plate.index,
                    key=f"{key}#{plate.index}",
                    print_time_s=plate.print_time_s,
                    weight_g=plate.weight_g,
                    support_used=plate.support_used,
                    layer_count=plate.layer_count,
                    max_z_mm=plate.max_z_mm,
                    warnings=plate.warnings,
                    objects=plate.objects,
                    image_url=image_url,
                )
            )
        await self.db.flush()
        return sliced

    async def _drop_carried(self, review: PreflightReview, rows: list, key: str) -> None:
        """Remove the carried row of this key, which the file being added replaces."""
        old = next((r for r in rows if r.key == key and r.carried), None)
        if old is None:
            return
        urls = [old.file_url, getattr(old, "poster_url", None)]
        urls += [p.image_url for p in getattr(old, "plates", [])]
        rows.remove(old)
        await self.db.delete(old)
        await self.db.flush()
        await self._release(urls)

    async def open_slice_file(self, review: PreflightReview, key: str) -> tuple[bytes, str]:
        sliced = self._slice_file(review, key)
        return await self._open(sliced.file_url), sliced.original_filename or f"{key}.gcode.3mf"

    async def open_plate_image(self, review: PreflightReview, plate_id: uuid.UUID) -> bytes:
        for sliced in review.slice_files:
            for plate in sliced.plates:
                if plate.id == plate_id:
                    if not plate.image_url:
                        raise ReviewError("This plate has no image", 404)
                    return await self._open(plate.image_url)
        raise ReviewError("Plate not found in this review", 404)

    # --------------------------------------------------------------- videos

    async def add_video(
        self,
        review: PreflightReview,
        *,
        key: str,
        label: str,
        upload: UploadFile,
        variant: Optional[str] = None,
        variant_label: Optional[str] = None,
        scenario: Optional[str] = None,
        sort_order: int = 0,
        duration_s: Optional[float] = None,
        fps: Optional[float] = None,
        camera: Optional[dict] = None,
        results: Optional[dict] = None,
        events: Optional[list] = None,
        fea: Optional[list] = None,
        poster: Optional[UploadFile] = None,
    ) -> PreflightReviewVideo:
        self._check_new_keys([v.key for v in review.videos if not v.carried], [key], "video")
        if not (upload.filename or "").lower().endswith(".mp4"):
            raise ReviewError("A simulation video must be an .mp4 file")
        content = await _read_upload(upload, VIDEO_MAX_BYTES)
        if not looks_like_mp4(content):
            raise ReviewError("This file is not an MP4 video")
        poster_bytes, poster_type = None, None
        if poster is not None:
            poster_bytes = await _read_upload(poster, POSTER_MAX_BYTES)
            poster_type = next(
                (t for magic, t in POSTER_TYPES.items() if poster_bytes.startswith(magic)), None
            )
            if poster_type is None:
                raise ReviewError("A poster must be a PNG or JPEG image")
        stored = await self._store(content, ".mp4", "video/mp4")
        await self._drop_carried(review, review.videos, key)
        poster_url = None
        if poster_bytes is not None and poster_type is not None:
            saved = await self._store(poster_bytes, poster_type[1], poster_type[0])
            poster_url = saved["file_url"]
        video = PreflightReviewVideo(
            tenant_id=self.tenant.id,
            review_id=review.id,
            key=key,
            label=label.strip(),
            variant=variant,
            variant_label=variant_label,
            scenario=scenario,
            sort_order=sort_order,
            file_url=stored["file_url"],
            file_size=stored["file_size"],
            original_filename=(upload.filename or "")[:255] or None,
            poster_url=poster_url,
            duration_s=duration_s,
            fps=fps,
            camera=camera,
            results=results or {},
            events=events or [],
            fea=fea or [],
        )
        self.db.add(video)
        await self.db.flush()
        return video

    async def open_video(self, review: PreflightReview, key: str) -> tuple[bytes, str]:
        video = self._video(review, key)
        return await self._open(video.file_url), video.original_filename or f"{key}.mp4"

    async def open_video_poster(self, review: PreflightReview, key: str) -> tuple[bytes, str]:
        video = self._video(review, key)
        if not video.poster_url:
            raise ReviewError(f"Video '{key}' has no poster", 404)
        media = "image/png" if video.poster_url.lower().endswith(".png") else "image/jpeg"
        return await self._open(video.poster_url), media

    @staticmethod
    def video_response(video: PreflightReviewVideo) -> VideoResponse:
        return VideoResponse(
            id=video.id,
            key=video.key,
            label=video.label,
            variant=video.variant,
            variant_label=video.variant_label,
            scenario=video.scenario,
            sort_order=video.sort_order,
            original_filename=video.original_filename,
            file_size=video.file_size,
            has_poster=bool(video.poster_url),
            duration_s=video.duration_s,
            fps=video.fps,
            camera=video.camera,
            results=dict(video.results or {}),
            events=list(video.events or []),
            fea=list(video.fea or []),
            carried=video.carried,
        )

    def _video_at(
        self, review: PreflightReview, key: Optional[str], time_s: Optional[float], what: str
    ) -> Optional[PreflightReviewVideo]:
        """The video an anchor or a reply names, checking the time is inside it."""
        if key is None:
            return None
        video = next((v for v in review.videos if v.key == key), None)
        if video is None:
            raise ReviewError(f"{what}: video '{key}' is not in this review")
        if time_s is not None and video.duration_s is not None and time_s > video.duration_s:
            raise ReviewError(
                f"{what}: video '{key}' lasts {video.duration_s:g} s, not {time_s:g} s"
            )
        return video

    # ---------------------------------------------------------------- items

    async def add_items(self, review: PreflightReview, items: list[ItemIn]) -> list:
        parts = {p.key: p for p in review.parts}
        plates = {p.key: p for s in review.slice_files for p in s.plates}
        numbers = {(i.kind, i.number) for i in review.items}
        findings = {i.number for i in review.items if i.kind == "finding"}
        findings |= {i.number for i in items if i.kind == "finding"}
        for item in items:
            if (item.kind, item.number) in numbers:
                raise ReviewError(
                    f"{item.kind} n° {item.number} already exists in this review", 409
                )
            numbers.add((item.kind, item.number))
            missing = [n for n in item.answers if n not in findings]
            if missing:
                raise ReviewError(
                    f"suggestion n° {item.number} answers finding(s) {missing}, "
                    "which this review does not have"
                )
            sketches = (
                await self._sketch_ids(review)
                if any(a.sketch_entry_id for a in item.anchors)
                else set()
            )
            for anchor in item.anchors:
                self._check_code(review, anchor, parts, f"{item.kind} n° {item.number}")
                self._check_sketch(anchor, sketches, f"{item.kind} n° {item.number}")
                self._video_at(
                    review, anchor.video_key, anchor.time_s, f"{item.kind} n° {item.number}"
                )
                if anchor.part_key and anchor.part_key not in parts:
                    raise ReviewError(
                        f"{item.kind} n° {item.number}: part '{anchor.part_key}' is not in this review"
                    )
                if anchor.plate_key:
                    plate = plates.get(anchor.plate_key)
                    if plate is None:
                        raise ReviewError(
                            f"{item.kind} n° {item.number}: plate '{anchor.plate_key}' "
                            "is not in this review"
                        )
                    names = {o.get("name") for o in plate.objects}
                    if anchor.object_name and anchor.object_name not in names:
                        raise ReviewError(
                            f"{item.kind} n° {item.number}: plate '{anchor.plate_key}' has no "
                            f"object '{anchor.object_name}'"
                        )
                    if anchor.layer and plate.layer_count and anchor.layer > plate.layer_count:
                        raise ReviewError(
                            f"{item.kind} n° {item.number}: plate '{anchor.plate_key}' has "
                            f"{plate.layer_count} layers, not {anchor.layer}"
                        )
        rows = []
        for item in items:
            row = PreflightReviewItem(
                tenant_id=self.tenant.id,
                review_id=review.id,
                kind=item.kind,
                number=item.number,
                title=item.title.strip(),
                body=item.body,
                severity=item.severity,
                rule_ids=list(item.rule_ids),
                measured_value=item.measured_value,
                answers=list(item.answers),
                status="open",
                sort_order=item.sort_order if item.sort_order is not None else item.number,
            )
            self.db.add(row)
            await self.db.flush()
            self._add_anchors(review, row, item.anchors, parts, plates)
            rows.append(row)
        await self.db.flush()
        return rows

    # ------------------------------------------------------------ anchors (015)

    @staticmethod
    def _code_part(review: PreflightReview, code: str):
        """What a code names in the review: (known, part). A sub-model or the model names no
        part; a body or a zone names the piece holding it."""
        element = code.split(":")[0]
        if review.model_code and element == review.model_code:
            return True, None
        if any(s.get("code") == element for s in review.submodels or []):
            return True, None
        for part in review.parts:
            if part.code == element:
                return True, part
        for part in review.parts:
            if any(b.get("code") == element for b in part.bodies or []):
                return True, part
        piece = element.split(".")[0]
        if piece != element:
            for part in review.parts:
                if part.code == piece:
                    return True, part
        return False, None

    def _check_code(self, review: PreflightReview, anchor, parts: dict, where: str) -> None:
        if not anchor.code:
            return
        known, part = self._code_part(review, anchor.code)
        if not known:
            raise ReviewError(f"{where}: code {anchor.code} is not in this review")
        if anchor.part_key and (part is None or part.key != anchor.part_key):
            raise ReviewError(f"{where}: code {anchor.code} is not on part '{anchor.part_key}'")

    @staticmethod
    def _check_sketch(anchor, sketches: set, where: str) -> None:
        if anchor.sketch_entry_id and anchor.sketch_entry_id not in sketches:
            raise ReviewError(
                f"{where}: sketch {anchor.sketch_entry_id} is not a sketch of this review's idea"
            )

    async def _sketch_rows(self, review: PreflightReview) -> list[IdeaEntry]:
        """The sketches of the review's idea, newest iteration first (tenant-scoped)."""
        if review.idea_id is None:
            return []
        rows = await self.db.scalars(
            select(IdeaEntry)
            .where(
                IdeaEntry.tenant_id == self.tenant.id,
                IdeaEntry.idea_id == review.idea_id,
                IdeaEntry.kind == "sketch",
                IdeaEntry.archived_at.is_(None),
                IdeaEntry.image_url.is_not(None),
            )
            .order_by(IdeaEntry.iteration.desc(), IdeaEntry.created_at.desc())
        )
        return list(rows.all())

    @staticmethod
    def _idea_image(entry: IdeaEntry, variant: str) -> str:
        """The authenticated path an idea image is served from (as the ideas API gives it)."""
        prefix = get_settings().api_v1_prefix
        return f"{prefix}/ideas/{entry.idea_id}/entries/{entry.id}/image?variant={variant}"

    async def _sketch_ids(self, review: PreflightReview) -> set:
        return {e.id for e in await self._sketch_rows(review)}

    def _add_anchors(self, review, row, anchors, parts, plates) -> None:
        videos = {v.key: v for v in review.videos}
        for anchor in anchors:
            part = parts[anchor.part_key] if anchor.part_key else None
            if (
                part is None
                and anchor.code
                and not (anchor.plate_key or anchor.video_key or anchor.sketch_entry_id)
            ):
                part = self._code_part(review, anchor.code)[1]
            self.db.add(
                PreflightReviewAnchor(
                    tenant_id=self.tenant.id,
                    review_id=review.id,
                    item_id=row.id,
                    part_id=part.id if part is not None else None,
                    plate_id=plates[anchor.plate_key].id if anchor.plate_key else None,
                    video_id=videos[anchor.video_key].id if anchor.video_key else None,
                    time_s=anchor.time_s,
                    position=anchor.position,
                    normal=anchor.normal,
                    object_name=anchor.object_name,
                    layer=anchor.layer,
                    label=anchor.label,
                    code=anchor.code,
                    sketch_entry_id=anchor.sketch_entry_id,
                )
            )

    async def add_note(self, review: PreflightReview, note: NoteIn) -> PreflightReviewItem:
        """An operator's note: a new item of kind ``note`` whose text opens its thread."""
        parts = {p.key: p for p in review.parts}
        plates = {p.key: p for s in review.slice_files for p in s.plates}
        sketches = (
            await self._sketch_ids(review)
            if any(a.sketch_entry_id for a in note.anchors)
            else set()
        )
        for anchor in note.anchors:
            self._check_code(review, anchor, parts, "note")
            self._check_sketch(anchor, sketches, "note")
            self._video_at(review, anchor.video_key, anchor.time_s, "note")
            if anchor.part_key and anchor.part_key not in parts:
                raise ReviewError(f"note: part '{anchor.part_key}' is not in this review")
            if anchor.plate_key and anchor.plate_key not in plates:
                raise ReviewError(f"note: plate '{anchor.plate_key}' is not in this review")
            if anchor.plate_key and anchor.object_name:
                names = {o.get("name") for o in plates[anchor.plate_key].objects}
                if anchor.object_name not in names:
                    raise ReviewError(
                        f"note: plate '{anchor.plate_key}' has no object '{anchor.object_name}'"
                    )
        number = 1 + max((i.number for i in review.items if i.kind == "note"), default=0)
        first_line = note.body.splitlines()[0].strip()
        title = first_line if len(first_line) <= 120 else first_line[:119] + "…"
        row = PreflightReviewItem(
            tenant_id=self.tenant.id,
            review_id=review.id,
            kind="note",
            number=number,
            title=title,
            severity=note.severity,
            rule_ids=[],
            answers=[],
            status="open",
            sort_order=number,
        )
        self.db.add(row)
        await self.db.flush()
        self._add_anchors(review, row, note.anchors, parts, plates)
        at = next((a for a in note.anchors if a.video_key), None)
        video = self._video_at(review, at.video_key, at.time_s, "note") if at else None
        self._event(
            row,
            kind="comment",
            body=note.body,
            video_id=video.id if video else None,
            time_s=at.time_s if at is not None and video is not None else None,
        )
        await self.db.flush()
        return row

    def _event(self, item: PreflightReviewItem, **values) -> PreflightReviewEvent:
        event = PreflightReviewEvent(
            tenant_id=self.tenant.id,
            review_id=item.review_id,
            item_id=item.id,
            author_user_id=self.user.id if self.user else None,
            source=self.source,
            created_at=_now(),
            **values,
        )
        self.db.add(event)
        return event

    async def reply(
        self,
        review: PreflightReview,
        item_id: uuid.UUID,
        body: str,
        video_key: Optional[str] = None,
        time_s: Optional[float] = None,
    ) -> PreflightReviewEvent:
        item = self._item(review, item_id)
        video = self._video_at(review, video_key, time_s, "reply")
        event = self._event(
            item,
            kind="comment",
            body=body,
            video_id=video.id if video else None,
            time_s=time_s if video else None,
        )
        await self.db.flush()
        return event

    async def decide(
        self, review: PreflightReview, item_id: uuid.UUID, status: str, reason: Optional[str]
    ) -> PreflightReviewItem:
        item = self._item(review, item_id)
        if item.status == status:
            raise ReviewError(f"This item is already {status}")
        reason = reason.strip() if reason and reason.strip() else None
        self._event(item, kind="decision", body=reason, status_from=item.status, status_to=status)
        item.status = status
        item.status_at = _now()
        item.status_by_user_id = self.user.id if self.user else None
        await self.db.flush()
        return item

    async def feedback(
        self, review: PreflightReview, since: Optional[datetime]
    ) -> list[FeedbackEvent]:
        query = select(PreflightReviewEvent).where(
            PreflightReviewEvent.tenant_id == self.tenant.id,
            PreflightReviewEvent.review_id == review.id,
        )
        if since is not None:
            if since.tzinfo is None:
                since = since.replace(tzinfo=timezone.utc)
            query = query.where(PreflightReviewEvent.created_at > since)
        events = (
            await self.db.scalars(
                query.order_by(PreflightReviewEvent.created_at, PreflightReviewEvent.id)
            )
        ).all()
        items = {i.id: i for i in review.items}
        people = await self._people(e.author_user_id for e in events)
        videos = {v.id: v.key for v in review.videos}
        anchors = {i.id: self._anchor_responses(i, review) for i in review.items}
        return [
            FeedbackEvent(
                **self._event_response(e, people, videos).model_dump(),
                item_kind=items[e.item_id].kind,
                item_number=items[e.item_id].number,
                item_title=items[e.item_id].title,
                item_status=items[e.item_id].status,
                item_anchors=anchors[e.item_id],
            )
            for e in events
            if e.item_id in items
        ]

    # ------------------------------------------------------------ responses

    async def _people(self, ids: Iterable[Optional[uuid.UUID]]) -> dict[uuid.UUID, PersonRef]:
        wanted = {i for i in ids if i}
        if not wanted:
            return {}
        users = (await self.db.scalars(select(User).where(User.id.in_(wanted)))).all()
        return {u.id: PersonRef(id=u.id, name=u.full_name or u.email) for u in users}

    @staticmethod
    def _event_response(
        event: PreflightReviewEvent, people: dict, videos: Optional[dict] = None
    ) -> EventResponse:
        return EventResponse(
            id=event.id,
            item_id=event.item_id,
            kind=event.kind,
            body=event.body,
            status_from=event.status_from,
            status_to=event.status_to,
            author=people.get(event.author_user_id),
            source=event.source,
            created_at=event.created_at,
            video_key=(videos or {}).get(event.video_id) if event.video_id else None,
            time_s=event.time_s,
        )

    @staticmethod
    def part_response(part: PreflightReviewPart) -> PartResponse:
        return PartResponse(
            id=part.id,
            key=part.key,
            label=part.label,
            kind=part.kind,
            placement=part.placement,
            members=list(part.members or []),
            figures=dict(part.figures or {}),
            sort_order=part.sort_order,
            has_file=bool(part.file_url),
            original_filename=part.original_filename,
            file_size=part.file_size,
            code=part.code,
            name=part.name,
            submodel_code=part.submodel_code,
            bodies=list(part.bodies or []),
            carried=part.carried,
        )

    @staticmethod
    def slice_file_response(sliced: PreflightReviewSliceFile) -> SliceFileResponse:
        return SliceFileResponse(
            id=sliced.id,
            key=sliced.key,
            label=sliced.label,
            variant=sliced.variant,
            slicer=sliced.slicer,
            sort_order=sliced.sort_order,
            original_filename=sliced.original_filename,
            file_size=sliced.file_size,
            carried=sliced.carried,
            plates=[
                PlateResponse(
                    id=p.id,
                    key=p.key,
                    plate_index=p.plate_index,
                    print_time_s=p.print_time_s,
                    weight_g=p.weight_g,
                    support_used=p.support_used,
                    layer_count=p.layer_count,
                    max_z_mm=p.max_z_mm,
                    warnings=list(p.warnings or []),
                    objects=list(p.objects or []),
                    has_image=bool(p.image_url),
                )
                for p in sorted(sliced.plates, key=lambda p: p.plate_index)
            ],
        )

    @staticmethod
    def _anchor_responses(item: PreflightReviewItem, review: PreflightReview) -> list:
        part_keys = {p.id: p.key for p in review.parts}
        plate_keys = {p.id: p.key for s in review.slice_files for p in s.plates}
        video_keys = {v.id: v.key for v in review.videos}
        return [
            AnchorResponse(
                id=a.id,
                part_key=part_keys.get(a.part_id) if a.part_id else None,
                plate_key=plate_keys.get(a.plate_id) if a.plate_id else None,
                position=a.position,
                normal=a.normal,
                object_name=a.object_name,
                layer=a.layer,
                label=a.label,
                video_key=video_keys.get(a.video_id) if a.video_id else None,
                time_s=a.time_s,
                code=a.code,
                sketch_entry_id=a.sketch_entry_id,
            )
            for a in item.anchors
        ]

    def _item_response(
        self, item: PreflightReviewItem, review: PreflightReview, people: dict
    ) -> ItemResponse:
        video_keys = {v.id: v.key for v in review.videos}
        return ItemResponse(
            id=item.id,
            kind=item.kind,
            number=item.number,
            title=item.title,
            body=item.body,
            severity=item.severity,
            rule_ids=list(item.rule_ids or []),
            measured_value=item.measured_value,
            answers=list(item.answers or []),
            status=item.status,
            status_at=item.status_at,
            status_by=people.get(item.status_by_user_id),
            sort_order=item.sort_order,
            anchors=self._anchor_responses(item, review),
            events=[
                self._event_response(e, people, video_keys)
                for e in sorted(item.events, key=lambda e: (e.created_at, str(e.id)))
            ],
        )

    async def item_response(self, review: PreflightReview, item_id: uuid.UUID) -> ItemResponse:
        review = await self.get(review.id)
        item = self._item(review, item_id)
        people = await self._people(
            [item.status_by_user_id, *(e.author_user_id for e in item.events)]
        )
        return self._item_response(item, review, people)

    async def event_response(
        self, event: PreflightReviewEvent, review: Optional[PreflightReview] = None
    ) -> EventResponse:
        videos = {v.id: v.key for v in review.videos} if review is not None else {}
        return self._event_response(event, await self._people([event.author_user_id]), videos)

    async def _counts(self, review_ids: list[uuid.UUID]) -> dict:
        counts: dict = defaultdict(lambda: defaultdict(StatusCounts))
        if not review_ids:
            return counts
        rows = await self.db.execute(
            select(
                PreflightReviewItem.review_id,
                PreflightReviewItem.kind,
                PreflightReviewItem.status,
                func.count(),
            )
            .where(
                PreflightReviewItem.tenant_id == self.tenant.id,
                PreflightReviewItem.review_id.in_(review_ids),
            )
            .group_by(
                PreflightReviewItem.review_id, PreflightReviewItem.kind, PreflightReviewItem.status
            )
        )
        for review_id, kind, status, n in rows:
            for bucket in (counts[review_id][kind], counts[review_id]["all"]):
                setattr(bucket, status, getattr(bucket, status) + n)
        return counts

    async def summaries(self, reviews: list[PreflightReview]) -> list[ReviewSummary]:
        counts = await self._counts([r.id for r in reviews])
        people = await self._people(r.created_by_user_id for r in reviews)
        return [self._summary(r, counts, people) for r in reviews]

    @staticmethod
    def _summary(review: PreflightReview, counts: dict, people: dict) -> ReviewSummary:
        return ReviewSummary(
            id=review.id,
            title=review.title,
            idea_id=review.idea_id,
            model_id=review.model_id,
            source_label=review.source_label,
            summary=review.summary,
            created_by=people.get(review.created_by_user_id),
            created_at=review.created_at,
            updated_at=review.updated_at,
            counts=counts[review.id]["all"] if review.id in counts else StatusCounts(),
            model_code=review.model_code,
            model_name=review.model_name,
            previous_review_id=review.previous_review_id,
        )

    async def vocabulary(self, model_id: uuid.UUID) -> ModelVocabulary:
        """The model's codes, from its most recent review that has a model code (015)."""
        model = await self.db.scalar(
            select(Model).where(Model.id == model_id, Model.tenant_id == self.tenant.id)
        )
        if model is None:
            raise ReviewError("Model not found", status_code=404)
        review_id = await self.db.scalar(
            select(PreflightReview.id)
            .where(
                PreflightReview.tenant_id == self.tenant.id,
                PreflightReview.model_id == model_id,
                PreflightReview.model_code.is_not(None),
            )
            .order_by(PreflightReview.updated_at.desc(), PreflightReview.created_at.desc())
            .limit(1)
        )
        if review_id is None:
            raise ReviewError("This model has no coded Preflight review yet", status_code=404)
        review = await self.get(review_id)
        coded = sorted((p for p in review.parts if p.code), key=lambda p: p.code)
        return ModelVocabulary(
            model_id=model_id,
            review_id=review.id,
            review_title=review.title,
            model_code=review.model_code,
            model_name=review.model_name,
            submodels=[SubmodelResponse(**s) for s in review.submodels or []],
            pieces=[
                VocabularyPiece(
                    code=p.code,
                    name=p.name,
                    label=p.label,
                    part_key=p.key,
                    submodel_code=p.submodel_code,
                    bodies=list(p.bodies or []),
                )
                for p in coded
            ],
        )

    async def detail(self, review_id: uuid.UUID) -> ReviewDetail:
        review = await self.get(review_id)
        counts = await self._counts([review.id])
        people = await self._people(
            [
                review.created_by_user_id,
                *(i.status_by_user_id for i in review.items),
                *(e.author_user_id for i in review.items for e in i.events),
            ]
        )
        summary = self._summary(review, counts, people)
        by_kind = counts.get(review.id, {})
        previous_title = None
        if review.previous_review_id is not None:
            previous_title = await self.db.scalar(
                select(PreflightReview.title).where(
                    PreflightReview.id == review.previous_review_id,
                    PreflightReview.tenant_id == self.tenant.id,
                )
            )
        return ReviewDetail(
            **summary.model_dump(),
            previous_review_title=previous_title,
            report_md=review.report_md,
            sim_report_md=review.sim_report_md,
            submodels=list(review.submodels or []),
            counts_by_kind={
                kind: by_kind.get(kind, StatusCounts())
                for kind in ("finding", "suggestion", "question", "note")
            },
            parts=[
                self.part_response(p)
                for p in sorted(review.parts, key=lambda p: (p.sort_order, p.key))
            ],
            slice_files=[
                self.slice_file_response(s)
                for s in sorted(review.slice_files, key=lambda s: (s.sort_order, s.key))
            ],
            videos=[
                self.video_response(v)
                for v in sorted(review.videos, key=lambda v: (v.sort_order, v.key))
            ],
            sketches=[
                SketchResponse(
                    id=e.id,
                    idea_id=e.idea_id,
                    iteration=e.iteration,
                    label=e.original_filename or f"Croquis (itération {e.iteration})",
                    caption=e.body,
                    created_at=e.created_at,
                    image_path=self._idea_image(e, "full"),
                    thumbnail_path=self._idea_image(e, "thumb") if e.thumbnail_url else None,
                )
                for e in await self._sketch_rows(review)
            ],
            items=[
                self._item_response(i, review, people)
                for i in sorted(review.items, key=lambda i: (i.kind, i.sort_order, i.number))
            ],
        )
