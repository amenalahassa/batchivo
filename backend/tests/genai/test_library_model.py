"""The object library table: constraints and what deleting a picture does (spec 016, T004)."""

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.models.genai_library import GenAILibraryItem
from app.models.generation_job import GenAIAsset, GenerationJob
from tests.utils.genai import make_output_job


async def _item(db, tenant, asset, cutout=None, name="Phone") -> GenAILibraryItem:
    item = GenAILibraryItem(
        tenant_id=tenant.id,
        asset_id=asset.id,
        cutout_asset_id=cutout.id if cutout else None,
        name=name,
        tags=[],
        tags_index="",
    )
    db.add(item)
    await db.commit()
    return item


async def _count(db) -> int:
    return len((await db.scalars(select(GenAILibraryItem.id))).all())


async def test_one_entry_per_picture(db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    await _item(db_session, test_tenant, photo)
    with pytest.raises(IntegrityError, match="uq_genai_library_items_asset"):
        await _item(db_session, test_tenant, photo, name="Again")
    await db_session.rollback()


async def test_cutout_differs_from_photo(db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    with pytest.raises(IntegrityError, match="ck_genai_library_items_cutout"):
        await _item(db_session, test_tenant, photo, cutout=photo)
    await db_session.rollback()


async def test_deleting_the_photo_removes_the_entry(db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    await _item(db_session, test_tenant, photo)
    await db_session.execute(delete(GenAIAsset).where(GenAIAsset.id == photo.id))
    await db_session.commit()
    assert await _count(db_session) == 0


async def test_deleting_the_photos_job_removes_the_entry(db_session, test_tenant):
    job, photo = await make_output_job(db_session, test_tenant)
    await _item(db_session, test_tenant, photo)
    await db_session.execute(delete(GenerationJob).where(GenerationJob.id == job.id))
    await db_session.commit()
    assert await _count(db_session) == 0


async def test_deleting_the_cutout_keeps_the_entry(db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    _, cutout = await make_output_job(db_session, test_tenant, capability="background_remove")
    item = await _item(db_session, test_tenant, photo, cutout=cutout)
    await db_session.execute(delete(GenAIAsset).where(GenAIAsset.id == cutout.id))
    await db_session.commit()
    kept = await db_session.scalar(
        select(GenAILibraryItem)
        .where(GenAILibraryItem.id == item.id)
        .execution_options(populate_existing=True)
    )
    assert kept is not None and kept.cutout_asset_id is None


async def test_relationships_load_both_pictures(db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    _, cutout = await make_output_job(db_session, test_tenant, capability="background_remove")
    item = await _item(db_session, test_tenant, photo, cutout=cutout)
    loaded = await db_session.scalar(
        select(GenAILibraryItem)
        .where(GenAILibraryItem.id == item.id)
        .execution_options(populate_existing=True)
    )
    assert loaded.asset.id == photo.id and loaded.cutout.id == cutout.id
    assert repr(loaded) == "<GenAILibraryItem(Phone)>"
