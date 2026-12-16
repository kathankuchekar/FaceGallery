import base64
import io

import httpx
import pytest
from PIL import Image

from app.service import create_app
from test_catalogue import cat, reopened
from test_matching import seed, vector


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_appearance_auth_validation_and_reopen(cat, anyio_backend):
    def api(service):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app("abc",service)),
                                 base_url="http://localhost")

    path = "/appearance"
    auth = {"Authorization":"Bearer abc"}
    saved = dict(theme="system", photos=50, people=200)
    async with api(cat) as client:
        assert (await client.get(path)).status_code == 401
        assert (await client.put(path,json=saved)).status_code == 401
        client.headers.update(auth)
        assert (await client.get(path)).json() == dict(theme="light", photos=100, people=100)
        for bad in (dict(theme="blue"),dict(people=210),dict(photos=45),dict(photos=91),dict(extra=1)):
            assert (await client.put(path,json=bad)).status_code == 422
        assert (await client.put(path,json=saved)).json() == saved
    cat.close()
    with reopened(cat) as new:
        async with api(new) as client:
            assert (await client.get(path,headers=auth)).json() == saved
            assert not new.photos(1,50)["needs_upgrade"]


def test_portrait_edges_and_cache_version(cat,tmp_path,monkeypatch):
    from test_catalogue import image
    monkeypatch.setattr("test_matching.image", lambda path,size: image(path,(600,600)))
    folder = tmp_path/"fixtures"
    seed(cat,folder,{"edge.png":[vector(0)]})
    with cat.db() as db:
        db.execute("UPDATE faces SET width=340,height=400 WHERE id=1")
    # The fixture is solid green and the face touches both top and left edges.
    preview = cat.matching.preview(1)
    with Image.open(io.BytesIO(base64.b64decode(preview.split(",")[1]))) as crop:
        assert crop.size == (384,384)
        assert crop.getpixel((0,0))[1] > 100
    assert cat.matching.preview(1) == preview
    assert cat.detection.detector is None
    assert cat.detection.embeddings.engine is None
