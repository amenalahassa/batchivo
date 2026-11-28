"""Non-image files in the owner-keyed storage (spec 012)."""

import pytest

from app.services.image_storage import ImageStorageError


async def test_save_and_read_back(image_storage_fixture):
    stored = await image_storage_fixture.save_file(
        b"solid x", owner_type="preflight_reviews", owner_id="abc", extension=".STL"
    )
    assert stored["file_url"].startswith("/uploads/preflight_reviews/abc/")
    assert stored["file_url"].endswith(".stl") and stored["file_size"] == 7
    assert await image_storage_fixture.get_file(stored["file_url"]) == b"solid x"
    assert await image_storage_fixture.delete_image(stored["file_url"])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"owner_type": "nope", "owner_id": "a", "extension": ".stl"},
        {"owner_type": "preflight_reviews", "owner_id": "../a", "extension": ".stl"},
        {"owner_type": "preflight_reviews", "owner_id": "a", "extension": "stl"},
        {"owner_type": "preflight_reviews", "owner_id": "a", "extension": "./x"},
    ],
)
async def test_bad_owner_or_extension(image_storage_fixture, kwargs):
    with pytest.raises(ImageStorageError):
        await image_storage_fixture.save_file(b"x", **kwargs)


async def test_empty_and_oversized(image_storage_fixture):
    with pytest.raises(ImageStorageError, match="empty"):
        await image_storage_fixture.save_file(
            b"", owner_type="preflight_reviews", owner_id="a", extension=".stl"
        )
    with pytest.raises(ImageStorageError, match="too large"):
        await image_storage_fixture.save_file(
            b"xx", owner_type="preflight_reviews", owner_id="a", extension=".stl", max_size=1
        )
