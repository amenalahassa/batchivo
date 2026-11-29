"""LibraryService: the shop's object library of reference images (feature 016).

An entry names one stored image of the genai layer and may link its cut-out. The
service validates and writes entries, lists and searches them, and reads their
provenance from the pictures and their job (``asset_shows_real_item``, the one rule).
Callable without HTTP: it raises ``GenAIError`` subclasses, never ``HTTPException``.
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Iterable, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.genai_library import TAG_MAX, TAGS_MAX, GenAILibraryItem
from app.models.generation_job import GenAIAsset, GenerationJob
from app.models.tenant import Tenant
from app.models.user import User
from app.services.genai.errors import AlreadyInLibrary, InputInvalid, NotFound, WrongKind
from app.services.genai.service import asset_shows_real_item

logger = logging.getLogger(__name__)


@dataclass
class LibraryEntry:
    """An entry with its provenance, read from its photo and the photo's job."""

    item: GenAILibraryItem
    ai_generated: bool
    shows_real_item: bool
    source_job_id: Optional[uuid.UUID]
    source_capability: Optional[str]


def normalize_tag(tag: str) -> str:
    """A tag as stored: trimmed and lowercase."""
    return " ".join(tag.split()).lower()


def normalize_tags(tags: Optional[Iterable[str]]) -> list[str]:
    """Trimmed, lowercase, without duplicates or empties; refused when too many or too long."""
    result: list[str] = []
    for raw in tags or []:
        tag = normalize_tag(raw)
        if not tag or tag in result:
            continue
        if len(tag) > TAG_MAX:
            raise InputInvalid(f"A tag is at most {TAG_MAX} characters")
        if "|" in tag:
            raise InputInvalid("A tag cannot contain '|'")
        result.append(tag)
    if len(result) > TAGS_MAX:
        raise InputInvalid(f"At most {TAGS_MAX} tags")
    return result


def tags_index(tags: list[str]) -> str:
    """The searchable form of the tags: ``"|a|b|"``, empty without tags (research R2)."""
    return f"|{'|'.join(tags)}|" if tags else ""


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class LibraryService:
    """Create, read, search, edit and remove the objects of one shop's library."""

    def __init__(self, db: AsyncSession, tenant: Tenant, user: Optional[User] = None) -> None:
        self.db = db
        self.tenant = tenant
        self.user = user

    # ------------------------------------------------------------------ reads

    async def _image(self, asset_id: uuid.UUID, what: str) -> GenAIAsset:
        asset = await self.db.scalar(
            select(GenAIAsset).where(
                GenAIAsset.id == asset_id, GenAIAsset.tenant_id == self.tenant.id
            )
        )
        if asset is None:
            raise NotFound(f"{what} not found")
        if asset.kind != "image":
            raise WrongKind("Only images can be library objects (not a 3D draft)")
        return asset

    async def _item(self, item_id: uuid.UUID) -> GenAILibraryItem:
        item = await self.db.scalar(
            select(GenAILibraryItem)
            .where(GenAILibraryItem.id == item_id, GenAILibraryItem.tenant_id == self.tenant.id)
            .execution_options(populate_existing=True)
        )
        if item is None:
            raise NotFound("Library object not found")
        return item

    async def _entries(self, items: list[GenAILibraryItem]) -> list[LibraryEntry]:
        """Provenance of a page of items, with the photos' jobs read in one query."""
        job_ids = {i.asset.job_id for i in items if i.asset.job_id is not None}
        jobs: dict[uuid.UUID, tuple[bool, str]] = {}
        if job_ids:
            rows = await self.db.execute(
                select(
                    GenerationJob.id, GenerationJob.shows_real_item, GenerationJob.capability
                ).where(GenerationJob.id.in_(job_ids), GenerationJob.tenant_id == self.tenant.id)
            )
            jobs = {row[0]: (bool(row[1]), row[2]) for row in rows}
        entries = []
        for item in items:
            job = jobs.get(item.asset.job_id) if item.asset.job_id else None
            entries.append(
                LibraryEntry(
                    item=item,
                    ai_generated=item.asset.ai_generated,
                    shows_real_item=asset_shows_real_item(item.asset, job[0] if job else None),
                    source_job_id=item.asset.job_id,
                    source_capability=job[1] if job else None,
                )
            )
        return entries

    async def get(self, item_id: uuid.UUID) -> LibraryEntry:
        return (await self._entries([await self._item(item_id)]))[0]

    async def search(
        self,
        *,
        q: Optional[str] = None,
        tag: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[LibraryEntry], int]:
        """Entries newest first, searched by words and filtered by one tag, with a total."""
        conditions: list[Any] = [GenAILibraryItem.tenant_id == self.tenant.id]
        for word in (q or "").split():
            pattern = _like(word)
            conditions.append(
                or_(
                    GenAILibraryItem.name.ilike(pattern, escape="\\"),
                    GenAILibraryItem.description.ilike(pattern, escape="\\"),
                    GenAILibraryItem.tags_index.ilike(pattern, escape="\\"),
                )
            )
        if tag is not None and normalize_tag(tag):
            conditions.append(
                GenAILibraryItem.tags_index.like(_like(f"|{normalize_tag(tag)}|"), escape="\\")
            )
        total = await self.db.scalar(
            select(func.count()).select_from(GenAILibraryItem).where(*conditions)
        )
        rows = (
            await self.db.scalars(
                select(GenAILibraryItem)
                .where(*conditions)
                .order_by(GenAILibraryItem.created_at.desc(), GenAILibraryItem.id)
                .offset(skip)
                .limit(limit)
            )
        ).unique()
        return await self._entries(list(rows)), int(total or 0)

    # ------------------------------------------------------------------ writes

    async def _cutout(self, cutout_id: Optional[uuid.UUID], photo_id: uuid.UUID):
        if cutout_id is None:
            return None
        if cutout_id == photo_id:
            raise InputInvalid("The cut-out must be another picture than the photo")
        return await self._image(cutout_id, "Cut-out")

    async def create(
        self,
        *,
        asset_id: uuid.UUID,
        name: str,
        description: Optional[str] = None,
        tags: Optional[Iterable[str]] = None,
        cutout_asset_id: Optional[uuid.UUID] = None,
        ai_generated: bool = False,
    ) -> LibraryEntry:
        """Add a generation result or an upload of this shop to the library."""
        asset = await self._image(asset_id, "Picture")
        await self._cutout(cutout_asset_id, asset.id)
        clean_tags = normalize_tags(tags)
        existing = await self.db.scalar(
            select(GenAILibraryItem.id).where(
                GenAILibraryItem.tenant_id == self.tenant.id, GenAILibraryItem.asset_id == asset.id
            )
        )
        if existing is not None:
            raise AlreadyInLibrary(f"This picture is already in the library as {existing}")
        if ai_generated and asset.source == "upload" and not asset.ai_generated:
            # The operator says the upload is AI-made: it then never shows the real item.
            # One-way, kept on the picture so reusing it by id keeps the answer (FR-005).
            asset.ai_generated = True
            asset.shows_real_item = False
        item = GenAILibraryItem(
            tenant_id=self.tenant.id,
            asset_id=asset.id,
            cutout_asset_id=cutout_asset_id,
            name=name.strip(),
            description=description,
            tags=clean_tags,
            tags_index=tags_index(clean_tags),
            created_by_user_id=self.user.id if self.user else None,
        )
        self.db.add(item)
        await self.db.commit()
        logger.info(f"Library object {item.id} added for tenant {self.tenant.id}")
        return await self.get(item.id)

    async def update(self, item_id: uuid.UUID, fields: dict[str, Any]) -> LibraryEntry:
        """Change the name, description, tags or cut-out (``None`` removes the cut-out)."""
        item = await self._item(item_id)
        if "cutout_asset_id" in fields:
            await self._cutout(fields["cutout_asset_id"], item.asset_id)
            item.cutout_asset_id = fields["cutout_asset_id"]
        if fields.get("name") is not None:
            item.name = fields["name"].strip()
        if "description" in fields:
            item.description = fields["description"]
        if "tags" in fields:
            clean = normalize_tags(fields["tags"])
            item.tags = clean
            item.tags_index = tags_index(clean)
        await self.db.commit()
        return await self.get(item.id)

    async def delete(self, item_id: uuid.UUID) -> None:
        """Take an object out of the library; its pictures and their history stay."""
        item = await self._item(item_id)
        await self.db.delete(item)
        await self.db.commit()


__all__ = [
    "LibraryEntry",
    "LibraryService",
    "normalize_tag",
    "normalize_tags",
    "tags_index",
]
