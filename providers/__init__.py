"""Danh sách provider (dịch vụ try-on / tạo clip). Thêm dịch vụ mới: viết class rồi thêm vào đây."""

from __future__ import annotations

from providers.api_tra_phi import PaidAPIProvider
from providers.base import ClipRequest, Provider
from providers.comfyui import ComfyUIProvider
from providers.local_video_api import LocalVideoApiProvider
from providers.mock import MockProvider
from providers.muse import MuseProvider

PROVIDERS: dict[str, Provider] = {p.key: p for p in (MockProvider(), MuseProvider(), LocalVideoApiProvider(),
                                                      ComfyUIProvider(), PaidAPIProvider())}


def get(key: str) -> Provider:
    return PROVIDERS[key]


__all__ = ["ClipRequest", "Provider", "PROVIDERS", "get"]
