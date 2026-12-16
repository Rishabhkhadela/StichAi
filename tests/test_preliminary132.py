"""Independent edit and provenance checks. No conversion or approval on behalf of the owner."""

import json
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from test_creative129 import new, session, upload

from services.local import color_regions, preliminary
from services.local.notebook_import import validate_package


def test_diagonal_and_bridge():
    corners = np.eye(3, dtype=int)
    for diagonal, n in [(True, 1), (False, 3)]:
        ids = color_regions.components(corners, diagonal)
        assert len(np.unique(ids[corners == 1])) == n
    mask = np.array([[1, 0, 1], [1, 1, 1], [0, 0, 0]])
    ids = color_regions.components(mask)
    assert len(np.unique(ids)) == 3
    assert ids[0, 0] == ids[0, 2]


def test_cleanup():
    src = np.zeros((9, 9), dtype=np.uint8)
    src[1:7, 1:7] = 1
    src[2, 2] = 0
    src[3, 4] = 2
    src[8, 8] = 1
    cleaned = color_regions.tidy(src, 3)
    assert cleaned[2, 2] == cleaned[8, 8] == 0
    assert cleaned[3, 4] == 1 and src[3, 4] == 2
    with pytest.raises(ValueError):
        color_regions.tidy(src, 1)


def test_selection():
    im = Image.new("RGBA", (8, 8), "red")
    im.putpixel((3, 3), (255, 0, 0, 0))
    pts = [[2, 2], [5, 2], [5, 5], [2, 5]]
    palette = [[255, 255, 255], [245, 0, 20]]
    result = preliminary.separate(im, palette, pts, 0)
    assert (
        result.size == (4, 4)
        and result.getpixel((1, 1))[3] == 0
        and result.getpixel((0, 0))[:3] == tuple(palette[1])
    )
    with pytest.raises(ValueError):
        preliminary.separate(im, palette, [[0, 0]], 0)
    with pytest.raises(ValueError):
        preliminary.separate(im, palette * 2, pts, 1)


def test_no_generic_zip_fallback(tmp_path):
    fake = b"PK" + bytes(1118766)
    with pytest.raises(ValueError):
        preliminary.unpack(fake)
    with session(tmp_path) as c:
        p = new(c)
        assert c.post(p + "/notebook", content=fake).status_code == 422
        assert c.get(p).json()["concepts"] == []
        url, h = upload(c, p)
        assert (
            c.post(
                url + "/revise", json=dict(operation="separate", swatches=[[256, 0, 0]])
            ).status_code
            == 422
        )
        assert (
            c.post(
                url + "/revise",
                json=dict(
                    operation="separate",
                    swatches=[[255, 255, 255], [0, 0, 0]],
                    value=99,
                ),
            ).status_code
            == 422
        )


def test_owner_archive_if_provided(tmp_path):
    path = os.getenv("STITCH132_TEST_ARCHIVE")
    if not path:
        pytest.skip("Optional private owner archive absent")
    raw = Path(path).read_bytes()
    png, metadata = preliminary.unpack(raw)
    assert metadata["experiment"] == "phase13.2_preliminary_smoke"
    assert metadata["generation_seconds"] == 22.827
    with pytest.raises(ValueError):
        validate_package(raw)
    with pytest.raises(ValueError):
        preliminary.unpack(raw[:-1] + bytes([raw[-1] ^ 1]))
    with session(tmp_path) as c:
        p = new(c)
        assert (
            c.post(
                p + "/notebook", content=raw, headers={"authorization": "bad"}
            ).status_code
            == 401
        )
        result = c.post(p + "/notebook", content=raw)
        assert result.status_code == 200
        key = result.json()["ids"][0]
        url = p + "/art/" + key
        row = c.get(p).json()["concepts"][0]
        assert json.loads(row["provenance"]) == metadata and c.get(url).content == png
        assert c.get(new(c) + "/art/" + key).status_code == 404
        assert c.get(p).json()["decisions"][0]["action"] == "review"
        item = c.post(
            url + "/revise",
            json=dict(
                operation="separate", value=1, swatches=[[249, 249, 249], [45, 37, 37]]
            ),
        ).json()
        assert item["hash"] != row["hash"] and c.get(url).content == png
        assert c.get(p).json()["decisions"][0]["action"] == "review"
        assert c.get("/api/jobs").json() == []


def test_pixel_measures():
    from measure132 import measurements

    ring = Image.new("RGB", (5, 5), "black")
    ring.putpixel((2, 2), (255, 255, 255))
    result = measurements(ring, [[255, 255, 255], [0, 0, 0]], 1)
    assert (
        result["enclosed_background_count"] == result["enclosed_background_pixels"] == 1
    )
    assert result["four_connected_color_regions"] == 1
    assert (
        result["horizontal_sub_mm_fraction"]
        == result["vertical_sub_mm_fraction"]
        == round(4 / 24, 5)
    )
    assert result["label_edge_pairs"] == 4 and result["gradual_rgb_step_fraction"] == 0
