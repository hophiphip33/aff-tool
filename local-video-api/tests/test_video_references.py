"""Reference images of ``POST /v1/videos``: JSON, multipart and the browser upload order."""

from __future__ import annotations

import asyncio
import base64
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.test_browser_tabs import ACC, driver  # noqa: F401

from muse2api.drivers.base import InputImage, MediaResult, VideoRequest
from muse2api.drivers.browser import dom

# The first image is the largest, so ordering by size would be noticed.
IMAGES = [b"first-image" * 50, b"second", b"third-image"]


def _data_url(data: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


@pytest.fixture
def seen(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> list[tuple[VideoRequest, MediaResult]]:
    """Requests the mock driver handled, with what it returned."""
    mock = getattr(client.app, "state").services.driver
    original = mock.generate_video
    calls: list[tuple[VideoRequest, MediaResult]] = []

    async def spy(account, req):
        result = await original(account, req)
        calls.append((req, result))
        return result

    monkeypatch.setattr(mock, "generate_video", spy)
    return calls


def _finish(client: TestClient, auth: dict[str, str], response: Any) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    task: dict[str, Any] = response.json()
    for _ in range(100):
        task = client.get(f"/v1/videos/{task['id']}", headers=auth).json()
        if task["status"] in ("succeeded", "failed"):
            break
        time.sleep(0.02)
    assert task["status"] == "succeeded", task
    path = task["result"]["url"].split("testserver", 1)[1]
    assert path.endswith(".mp4")
    assert client.get(path).headers["content-type"] == "video/mp4"
    return task


def _sent(seen: list[tuple[VideoRequest, MediaResult]]) -> list[bytes]:
    assert len(seen) == 1
    return [i.data for i in seen[0][0].reference_images]


@pytest.mark.parametrize("count", [0, 1, 3])
def test_json_images(client, auth, seen, count):
    r = client.post("/v1/videos", headers=auth, json={
        "prompt": "waves", "duration": 5, "images": [_data_url(i) for i in IMAGES[:count]]})
    _finish(client, auth, r)
    assert _sent(seen) == IMAGES[:count]
    assert seen[0][1].revised_prompt == ("waves" + (f" (with {count} image(s))" if count else ""))


@pytest.mark.parametrize("count", [0, 1, 3])
def test_multipart_images(client, auth, seen, count):
    # (None, value) entries keep the body multipart even without a file.
    parts: list[Any] = [("prompt", (None, "waves")), ("duration", (None, "5")), ("size", (None, "16:9"))]
    parts += [("image[]", (f"{n}.jpg", data, "image/jpeg")) for n, data in enumerate(IMAGES[:count])]
    _finish(client, auth, client.post("/v1/videos", headers=auth, files=parts))
    assert _sent(seen) == IMAGES[:count]
    req = seen[0][0]
    assert (req.prompt, req.duration, req.size) == ("waves", 5, "16:9")
    assert all(i.mime == "image/jpeg" for i in req.reference_images)


def test_no_image_field_at_all(client, auth, seen):
    _finish(client, auth, client.post("/v1/videos", headers=auth, json={"prompt": "waves"}))
    assert _sent(seen) == []


@pytest.mark.parametrize("field", ["image", "input_reference"])
def test_legacy_single_image_json(client, auth, seen, field):
    r = client.post("/v1/videos", headers=auth, json={"prompt": "waves", field: _data_url(IMAGES[0])})
    _finish(client, auth, r)
    assert _sent(seen) == IMAGES[:1]


def test_legacy_single_image_multipart(client, auth, seen):
    r = client.post("/v1/videos", headers=auth, data={"prompt": "waves"},
                    files={"image": ("a.png", IMAGES[0], "image/png")})
    _finish(client, auth, r)
    assert _sent(seen) == IMAGES[:1]


@pytest.mark.parametrize("listed", [IMAGES, IMAGES[1:]])
def test_image_plus_images_puts_the_single_one_first_without_repeating_it(client, auth, seen, listed):
    r = client.post("/v1/videos", headers=auth, json={
        "prompt": "waves", "image": _data_url(IMAGES[0]), "images": [_data_url(i) for i in listed]})
    _finish(client, auth, r)
    assert _sent(seen) == IMAGES


@pytest.mark.parametrize("kwargs", [
    {"json": {"images": []}},                                # no prompt
    {"json": {"prompt": "x", "images": "not-a-list"}},
    {"json": {"prompt": "x", "images": [""]}},               # empty image
    {"json": {"prompt": "x", "images": ["%%%"]}},            # not base64
    {"json": ["prompt"]},
    {"content": b"{broken"},
    {"files": {"image[]": ("a.png", b"abc", "image/png")}},  # no prompt
    {"data": {"prompt": "x"}, "files": {"image[]": ("a.png", b"", "image/png")}},
])
def test_bad_requests_are_rejected(client, auth, seen, kwargs):
    r = client.post("/v1/videos", headers=auth, **kwargs)
    assert r.status_code == 400, r.text
    assert r.json()["error"]["code"] == "invalid_request"
    assert seen == []


@pytest.mark.parametrize("count", [0, 1, 3])
async def test_browser_uploads_every_image_in_order_before_sending(driver, monkeypatch, count):  # noqa: F811
    events: list[Any] = []
    images = [InputImage(d) for d in IMAGES[:count]]
    uploads = [dom.attach_file(base64.b64encode(i.data).decode(), i.mime, f"input_{n}.png")
               for n, i in enumerate(images)]
    tab = await driver._checkout(ACC)
    await driver._checkin(tab)

    async def evaluate(expr, **_):
        if expr in uploads:
            events.append(uploads.index(expr))
            return {"ok": True}
        return {}

    async def sleep(_seconds):
        events.append("settle")

    async def new_thread(_tab):
        events.append("thread")

    async def send(_tab, _prompt):
        events.append("send")

    async def wait_media(*_args, **_kwargs):
        return {}

    async def download(*_args):
        return MediaResult(b"mp4", "video/mp4", "video")

    monkeypatch.setattr(tab.session, "evaluate", evaluate, raising=False)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    monkeypatch.setattr(driver, "_new_thread", new_thread)
    monkeypatch.setattr(driver, "_send", send)
    monkeypatch.setattr(driver, "_wait_media", wait_media)
    monkeypatch.setattr(driver, "_download", download)
    await driver.generate_video(ACC, VideoRequest(prompt="x", model="muse-video", reference_images=images))
    expected = [e for n in range(count) for e in (n, "settle")]
    assert events == ["thread", *expected, "send"]
