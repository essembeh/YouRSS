from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from httpx import HTTPError, HTTPStatusError
from starlette.status import (
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
    HTTP_422_UNPROCESSABLE_CONTENT,
    HTTP_429_TOO_MANY_REQUESTS,
    HTTP_500_INTERNAL_SERVER_ERROR,
    HTTP_502_BAD_GATEWAY,
)

from .. import __name__ as app_name
from .. import __version__ as app_version
from ..async_utils import reason_of
from ..settings import current_config
from ..youtube import (
    ScrapingError,
    YoutubeApi,
    parse_channel_reference,
    parse_playlist_reference,
    parse_video_reference,
)

router = APIRouter(prefix="/api")


@router.get("/version")
async def version() -> dict[str, str]:
    return {"name": app_name, "version": app_version}


async def _channel_name(api: YoutubeApi, text: str) -> str | None:
    # Only ids and handles taken from the text reach Youtube, never the address itself
    if (name := parse_channel_reference(text)) is not None:
        return name
    if (video_id := parse_video_reference(text)) is not None:
        return await api.get_video_channel(video_id)
    return None


@router.get("/resolve")
async def resolve(q: Annotated[str, Query(min_length=1, max_length=200)]) -> dict[str, str]:
    """Resolve what a visitor typed to a channel or a playlist (docs/specs/landing-page.md)."""
    if not current_config.local_pages_enabled:
        raise HTTPException(HTTP_403_FORBIDDEN, detail="Local pages are disabled on this instance")
    api = YoutubeApi()
    try:
        if (playlist_id := parse_playlist_reference(q)) is not None:
            feed = await api.get_playlist_rss(playlist_id)
            return {"id": playlist_id, "name": feed.title}
        name = await _channel_name(api, q)
        if name is None:
            raise HTTPException(
                HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Type a handle, a channel_id, a playlist id, or the address of a channel, video or playlist",
            )
        out = await api.get_channel(name)
    except (HTTPError, ScrapingError) as error:
        # A refused request names nothing Youtube knows; a limit, a failure or a timeout says nothing about it
        status = error.response.status_code if isinstance(error, HTTPStatusError) else None
        if isinstance(error, HTTPError) and (
            status is None or status == HTTP_429_TOO_MANY_REQUESTS or status >= HTTP_500_INTERNAL_SERVER_ERROR
        ):
            raise HTTPException(HTTP_502_BAD_GATEWAY, detail=reason_of(error)) from error
        raise HTTPException(HTTP_404_NOT_FOUND, detail=f"Nothing found for {q.strip()}") from error
    return {"id": out.channel_id, "name": out.name}
