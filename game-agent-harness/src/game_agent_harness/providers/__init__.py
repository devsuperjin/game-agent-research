"""Select the wire protocol and own the provider session lifetime."""

import asyncio
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from .chat import Chat
from .gemini_live import GeminiLive
from .realtime import Realtime

PROVIDERS = {"gemini-live": GeminiLive, "chat": Chat, "realtime": Realtime}


def create_provider(name=None, base_url=None, model=None, timeout=30):
    if name is None:
        if base_url is None:
            name = "gemini-live"
        else:
            scheme = urlsplit(base_url).scheme
            name = next(
                (key for key, cls in PROVIDERS.items() if scheme in cls.schemes), None
            )
    if name not in PROVIDERS:
        raise ValueError("Expected a known provider or an HTTP(S) or WS(S) URL")
    provider = PROVIDERS[name]
    if provider is GeminiLive:
        if base_url is not None:
            raise ValueError("Gemini Live uses its SDK endpoint. Remove --base-url")
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise ValueError("Set GEMINI_API_KEY or supply --base-url and --model")
        return provider(model or "gemini-4-live", key)
    if not base_url or not model:
        raise ValueError(f"{name} requires --base-url and --model")
    url = urlsplit(base_url)
    if (
        url.scheme not in provider.schemes
        or not url.hostname
        or url.query
        or url.fragment
    ):
        raise ValueError(
            f"{name} requires a base URL using {' or '.join(provider.schemes)} without a query or fragment"
        )
    key = os.getenv("HARNESS_API_KEY")
    headers = {"Authorization": "Bearer " + key} if key else {}
    if provider is Chat:
        return provider(base_url, model, headers, timeout)
    return provider(base_url, model, headers)


@asynccontextmanager
async def session(api, prompt, tools):
    try:
        async with asyncio.timeout(15):
            await api.start(prompt, tools.declarations())
        yield api
    finally:
        await api.close()
