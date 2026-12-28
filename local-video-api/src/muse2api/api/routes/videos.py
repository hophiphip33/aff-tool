from __future__ import annotations

import json
import mimetypes
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.datastructures import FormData, UploadFile

from ...core.media import load_image_ref
from ...core.models import resolve_model
from ...drivers.base import InputImage, ProgressCallback, VideoRequest
from ...errors import InvalidRequest, NotFound
from ...services.container import Services
from ...services.tasks import Task
from ..deps import get_services, public_base, require_api_key
from ..schemas import VideoCreateRequest

router = APIRouter(tags=["videos"], dependencies=[Depends(require_api_key)])


def _task_view(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "object": "video",
        "status": task.status.value,
        "progress": task.progress,
        "created_at": int(task.created_at),
        "model": task.request.get("model"),
        "result": task.result,
        "error": task.error,
    }


# Form fields that carry reference images; files keep the order they were sent in.
_IMAGE_FIELDS = ("image[]", "image", "images[]", "images", "input_reference")

# The body is parsed by hand (JSON or multipart), so describe both for /docs.
_FORM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["prompt"],
    "properties": {
        "prompt": {"type": "string"},
        "model": {"type": "string"},
        "size": {"type": "string"},
        "duration": {"type": "integer"},
        "seconds": {"type": "integer"},
        "image[]": {"type": "array", "items": {"type": "string", "format": "binary"}},
        "image": {"type": "string", "format": "binary"},
    },
}
_REQUEST_BODY: dict[str, Any] = {"requestBody": {"required": True, "content": {
    "application/json": {"schema": VideoCreateRequest.model_json_schema()},
    "multipart/form-data": {"schema": _FORM_SCHEMA},
}}}


def _validate(payload: Any) -> VideoCreateRequest:
    try:
        return VideoCreateRequest.model_validate(payload)
    except ValidationError as exc:
        raise RequestValidationError(
            [{**e, "loc": ("body", *e["loc"])} for e in exc.errors()]) from exc


async def _load_ref(ref: str) -> InputImage:
    data, mime = await load_image_ref(ref)
    return InputImage(_non_empty(data), mime)


def _non_empty(data: bytes) -> bytes:
    if not data:
        message = "reference image is empty"
        raise InvalidRequest(message)
    return data


async def _parse_json(request: Request) -> tuple[VideoCreateRequest, list[InputImage]]:
    try:
        payload = json.loads(await request.body())
    except ValueError as exc:
        message = "request body is not valid JSON"
        raise InvalidRequest(message) from exc
    body = _validate(payload)
    return body, [await _load_ref(ref) for ref in body.image_refs()]


async def _parse_form(form: FormData) -> tuple[VideoCreateRequest, list[InputImage]]:
    body = _validate({k: v for k, v in form.items()
                      if isinstance(v, str) and v and k not in _IMAGE_FIELDS})
    images: list[InputImage] = []
    for key, value in form.multi_items():
        if key not in _IMAGE_FIELDS:
            continue
        if isinstance(value, UploadFile):
            mime = value.content_type or ""
            if not mime.startswith("image/"):
                mime = mimetypes.guess_type(value.filename or "")[0] or "image/png"
            images.append(InputImage(_non_empty(await value.read()), mime))
        elif value:  # a URL or base64 string sent as a plain field
            images.append(await _load_ref(value))
    return body, images


@router.post("/v1/videos", openapi_extra=_REQUEST_BODY)
async def create_video(request: Request,
                       svc: Annotated[Services, Depends(get_services)]) -> dict[str, Any]:
    """Create a video task from a JSON or ``multipart/form-data`` body."""
    if request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        async with request.form() as form:
            body, images = await _parse_form(form)
    else:
        body, images = await _parse_json(request)
    request.state.model = body.model  # logged even if it does not resolve
    spec = resolve_model(body.model, "video")
    request.state.model = body.model or spec.id
    base = public_base(request)

    async def runner(progress: ProgressCallback) -> dict[str, Any]:
        req = VideoRequest(prompt=body.prompt, model=spec.id, size=body.size,
                           duration=body.duration or body.seconds, reference_images=images,
                           timeout=svc.settings.video_timeout, on_progress=progress)
        result = await svc.gateway.generate_video(req)
        name = svc.media.save(result.data, result.mime, prefix="vid")
        return {"url": f"{base}/v1/media/{name}", "mime": result.mime,
                "width": result.width, "height": result.height}

    request_meta: dict[str, Any] = {"model": spec.id, "prompt": body.prompt, "size": body.size,
                    "duration": body.duration or body.seconds, "references": len(images)}
    task = svc.tasks.submit("video", request_meta, runner)
    request.state.task_id = task.id
    return _task_view(task)


@router.get("/v1/videos/{task_id}")
async def get_video(task_id: str, request: Request,
                    svc: Annotated[Services, Depends(get_services)]) -> dict[str, Any]:
    task = svc.tasks.get(task_id)
    if task is None or task.kind != "video":
        message = f"video task '{task_id}' not found"
        raise NotFound(message)
    request.state.model = task.request.get("model")
    return _task_view(task)
