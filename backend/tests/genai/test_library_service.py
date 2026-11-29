"""LibraryService rules without HTTP (spec 016, T012)."""

import uuid

import pytest

from app.models.generation_job import GenAIAsset
from app.services.genai.errors import AlreadyInLibrary, InputInvalid, NotFound, WrongKind
from app.services.genai.library import (
    LibraryService,
    normalize_tag,
    normalize_tags,
    tags_index,
)
from app.services.genai.service import GenAIService, asset_shows_real_item
from tests.utils.genai import make_output_job, png_bytes

# ============================================
# Tags
# ============================================


def test_normalize_tags_trims_lowercases_dedupes():
    assert normalize_tags(["  Climbing ", "climbing", "", "  ", "Big   Prop"]) == [
        "climbing",
        "big prop",
    ]
    assert normalize_tags(None) == []
    assert normalize_tag(" A  B ") == "a b"


def test_normalize_tags_limits():
    assert len(normalize_tags([f"t{i}" for i in range(20)])) == 20
    with pytest.raises(InputInvalid, match="At most 20"):
        normalize_tags([f"t{i}" for i in range(21)])
    with pytest.raises(InputInvalid, match="40"):
        normalize_tags(["x" * 41])
    assert normalize_tags(["x" * 40]) == ["x" * 40]
    with pytest.raises(InputInvalid, match="'|'"):
        normalize_tags(["a|b"])


def test_tags_index():
    assert tags_index([]) == ""
    assert tags_index(["a", "b c"]) == "|a|b c|"


# ============================================
# Provenance (the one shows_real_item rule)
# ============================================


def test_asset_shows_real_item_rule():
    output = GenAIAsset(source="output", shows_real_item=True)
    assert asset_shows_real_item(output, True) is True
    assert asset_shows_real_item(output, False) is False
    assert asset_shows_real_item(output, None) is False  # unknown job: the safe answer
    upload = GenAIAsset(source="upload", shows_real_item=False)
    assert asset_shows_real_item(upload, True) is False


async def test_provenance_of_an_enhanced_real_photo(db_session, test_tenant):
    """An output keeps its job's answer: an enhanced photo of the real item shows it."""
    job, photo = await make_output_job(db_session, test_tenant, capability="upscale")
    entry = await LibraryService(db_session, test_tenant).create(asset_id=photo.id, name="Clip")
    assert entry.ai_generated is True
    assert entry.shows_real_item is True
    assert (entry.source_job_id, entry.source_capability) == (job.id, "upscale")


async def test_declared_ai_is_one_way_and_reaches_new_jobs(db_session, test_tenant):
    upload = await GenAIService(db_session, test_tenant).upload_input(
        png_bytes(), "image/png", "bottle.png"
    )
    service = LibraryService(db_session, test_tenant)
    entry = await service.create(asset_id=upload.id, name="Bottle", ai_generated=True)
    assert (entry.ai_generated, entry.shows_real_item) == (True, False)
    # reusing the picture by id now reads as not the real item (FR-030)
    assert await GenAIService(db_session, test_tenant).asset_shows_real_item(upload) is False
    # removing and re-adding without the flag does not clear it
    await service.delete(entry.item.id)
    again = await service.create(asset_id=upload.id, name="Bottle")
    assert (again.ai_generated, again.shows_real_item) == (True, False)


async def test_declaring_an_output_ai_changes_nothing(db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant, capability="upscale")
    entry = await LibraryService(db_session, test_tenant).create(
        asset_id=photo.id, name="Clip", ai_generated=True
    )
    assert entry.shows_real_item is True  # the job's answer stands


# ============================================
# Refusals
# ============================================


async def test_refusals(db_session, test_tenant):
    service = LibraryService(db_session, test_tenant)
    _, photo = await make_output_job(db_session, test_tenant)
    _, mesh = await make_output_job(db_session, test_tenant, capability="image_to_3d", kind="mesh")
    with pytest.raises(NotFound):
        await service.create(asset_id=uuid.uuid4(), name="x")
    with pytest.raises(WrongKind):
        await service.create(asset_id=mesh.id, name="x")
    with pytest.raises(WrongKind):
        await service.create(asset_id=photo.id, name="x", cutout_asset_id=mesh.id)
    with pytest.raises(InputInvalid):
        await service.create(asset_id=photo.id, name="x", cutout_asset_id=photo.id)
    await service.create(asset_id=photo.id, name="Phone")
    with pytest.raises(AlreadyInLibrary):
        await service.create(asset_id=photo.id, name="Phone again")
    with pytest.raises(NotFound):
        await service.get(uuid.uuid4())
    with pytest.raises(NotFound):
        await service.update(uuid.uuid4(), {"name": "x"})
    with pytest.raises(NotFound):
        await service.delete(uuid.uuid4())


async def test_search_is_tenant_scoped(db_session, test_tenant):
    from tests.utils.ideas import other_tenant

    other = await other_tenant(db_session)
    _, theirs = await make_output_job(db_session, other)
    await LibraryService(db_session, other).create(asset_id=theirs.id, name="Phone")
    entries, total = await LibraryService(db_session, test_tenant).search(q="phone")
    assert (entries, total) == ([], 0)
    # nor can a shop name another shop's picture as its cut-out
    _, mine = await make_output_job(db_session, test_tenant)
    with pytest.raises(NotFound):
        await LibraryService(db_session, test_tenant).create(
            asset_id=mine.id, name="Mine", cutout_asset_id=theirs.id
        )


async def test_update_keeps_tags_index_in_step(db_session, test_tenant):
    _, photo = await make_output_job(db_session, test_tenant)
    service = LibraryService(db_session, test_tenant)
    entry = await service.create(asset_id=photo.id, name="Phone", tags=["Prop"])
    assert entry.item.tags_index == "|prop|"
    updated = await service.update(entry.item.id, {"tags": ["Climbing", "Water"]})
    assert updated.item.tags == ["climbing", "water"]
    assert updated.item.tags_index == "|climbing|water|"
    found, _ = await service.search(tag="water")
    assert [e.item.id for e in found] == [entry.item.id]
    assert (await service.search(tag="prop"))[1] == 0
