import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import ValidationError
from starlette.responses import HTMLResponse
from starlette.status import HTTP_403_FORBIDDEN, HTTP_404_NOT_FOUND, HTTP_422_UNPROCESSABLE_CONTENT

from ..async_utils import async_fetch
from ..settings import current_config
from ..youtube import PLAYLIST_TABS, ChannelDescription, ChannelTab, Continuation, Feed, YoutubeApi, is_channel_id
from ..youtube.utils import CHANNEL_PATTERN
from .jinja import is_htmx, template_page
from .schema import SUBSCRIPTIONS, ChannelId, FolderName, ShownPlaylistId, UserId
from .utils import NextKind, folder_address, get_videos_from_feeds, next_page_url, page_context


def require_htmx(request: Request) -> None:
    # A filter, not a security measure: it keeps crawlers and direct visits away from the fragments
    if not is_htmx(request):
        raise HTTPException(HTTP_404_NOT_FOUND)


router = APIRouter(prefix="/htmx", dependencies=[Depends(require_htmx)])


async def _channel_and_feed(api: YoutubeApi, name: str) -> tuple[ChannelDescription, Feed | None]:
    """A channel and its feed, asked together when its id is known (a handle first); a failed feed is None."""
    if is_channel_id(name):
        description, feed = await asyncio.gather(
            api.get_channel(name), api.get_channel_rss(name), return_exceptions=True
        )
        if isinstance(description, BaseException):
            raise description
    else:
        description = await api.get_channel(name)
        (feed,) = await asyncio.gather(api.get_channel_rss(description.channel_id), return_exceptions=True)
    return description, None if isinstance(feed, BaseException) else feed


@router.get("/channel/{channel}", response_class=HTMLResponse)
async def htmx_channel(
    request: Request, channel: ChannelId | UserId, tab: Annotated[Literal["recent", "playlists"], Query()] = "recent"
) -> HTMLResponse:
    api = YoutubeApi()
    videos = None
    if tab == "playlists":
        description = await api.get_channel(channel)
    else:
        # The Recent tab comes with the channel; a failed feed leaves it to its own request, which shows the failure
        description, feed = await _channel_and_feed(api, channel)
        if feed is not None:
            videos = [entry.to_video() for entry in feed.entries]
    # The cached description holds the tabs: the channel page is only scraped once in a while
    tabs = list(description.tabs) if description.tabs is not None else None
    return template_page(
        request, "partials/channel.jinja-html", channel=description, tabs=tabs, open_tab=tab, videos=videos
    )


@router.get("/playlist/{playlist}", response_class=HTMLResponse)
async def htmx_playlist(
    request: Request,
    playlist: ShownPlaylistId,
    tab: Annotated[Literal["recent", "all"], Query()] = "recent",
    channel: Annotated[str | None, Query(pattern=CHANNEL_PATTERN)] = None,
) -> HTMLResponse:
    """The playlist with its Recent tab open, read from the feed fetched for its title, or its All tab; opened from the
    Playlists tab of a `channel`, under the header of that channel (docs/specs/playlist-tabs.md)."""
    api = YoutubeApi()
    if channel is not None:
        owner, feed = await asyncio.gather(api.get_channel(channel), api.get_playlist_rss(playlist))
        return template_page(request, "partials/channel-playlist.jinja-html", channel=owner, playlist=feed)
    feed = await api.get_playlist_rss(playlist)
    # No request for the channels: the ones the cache knows have their avatar, the others their initial
    videos = get_videos_from_feeds([feed], {}) if tab == "recent" else []
    return template_page(request, "partials/playlist.jinja-html", playlist=feed, videos=videos, tab=tab)


@router.get("/playlist/{playlist}/recent", response_class=HTMLResponse)
async def htmx_playlist_recent(request: Request, playlist: ShownPlaylistId) -> HTMLResponse:
    feed = await YoutubeApi().get_playlist_rss(playlist)
    return template_page(request, "partials/videos-container.jinja-html", videos=get_videos_from_feeds([feed], {}))


@router.get("/playlist/{playlist}/all", response_class=HTMLResponse)
async def htmx_playlist_all(request: Request, playlist: ShownPlaylistId) -> HTMLResponse:
    """Every video of the playlist, in its order, scraped from its page a hundred at a time."""
    page = await YoutubeApi().get_playlist_videos(playlist)
    return template_page(
        request,
        "partials/videos-container.jinja-html",
        videos=page.videos,
        next_page_url=next_page_url(page.continuation, "playlist"),
    )


@router.get("/rss/{channel}", response_class=HTMLResponse)
async def htmx_rss(request: Request, channel: ChannelId | UserId) -> HTMLResponse:
    feed = await YoutubeApi().get_channel_rss(channel)
    videos = [entry.to_video() for entry in feed.entries]
    return template_page(request, "partials/videos-container.jinja-html", videos=videos)


@router.get("/next", response_class=HTMLResponse)
async def htmx_next(
    request: Request,
    token: Annotated[str, Query()],
    version: Annotated[str, Query()],
    kind: Annotated[NextKind, Query()],
    owner: Annotated[str | None, Query(pattern=CHANNEL_PATTERN)] = None,
) -> HTMLResponse:
    continuation = Continuation(token=token, client_version=version)
    api = YoutubeApi()
    if kind == "cards":
        more = await api.get_more_playlists(continuation)
        return template_page(
            request,
            "partials/playlist-cards.jinja-html",
            playlists=more.playlists,
            owner=owner,
            next_page_url=next_page_url(more.continuation, kind, owner=owner),
        )
    if kind == "playlist":
        page = await api.get_more_playlist_videos(continuation)
    else:
        page = await api.get_more_videos(continuation, shorts=kind == "shorts")
    return template_page(
        request,
        "partials/videos.jinja-html",
        videos=page.videos,
        next_page_url=next_page_url(page.continuation, kind),
    )


@router.get("/folder/{folder}", response_class=HTMLResponse)
async def htmx_folder(
    request: Request,
    folder: FolderName,
    ids: Annotated[str, Query(description="Channel and playlist ids, separated by commas")] = "",
) -> HTMLResponse:
    """A folder of the page of the visitor: the browser names its channels, up to YOURSS_MAX_PAGE_ITEMS."""
    if not current_config.custom_pages_enabled:
        raise HTTPException(HTTP_403_FORBIDDEN)
    try:
        names = SUBSCRIPTIONS.validate_python(ids) if ids else []
    except ValidationError as error:
        raise HTTPException(HTTP_422_UNPROCESSABLE_CONTENT) from error
    statuses = await async_fetch(names, api=YoutubeApi()) if names else []
    return template_page(
        request,
        "partials/folder.jinja-html",
        title=folder,
        link_prefix=f"{folder_address('/', folder)}&",
        folder={"name": folder},
        editable=True,
        **page_context(statuses),
    )


@router.get("/{tab}/{channel}", response_class=HTMLResponse)
async def htmx_tab(request: Request, tab: ChannelTab, channel: ChannelId | UserId) -> HTMLResponse:
    page = await YoutubeApi().get_channel_page(channel, tab)
    # A channel without this tab gets its home page instead: that is an empty tab, not its videos
    if page.selected_tab != tab:
        return template_page(request, "partials/videos-container.jinja-html", videos=[])
    if tab in PLAYLIST_TABS:
        cards = page.playlists()
        return template_page(
            request,
            "partials/playlist-cards-container.jinja-html",
            playlists=cards.playlists,
            owner=page.channel.channel_id,
            next_page_url=next_page_url(cards.continuation, "cards", owner=page.channel.channel_id),
        )
    videos = page.videos(shorts=tab == "shorts")
    return template_page(
        request,
        "partials/videos-container.jinja-html",
        videos=videos.videos,
        next_page_url=next_page_url(videos.continuation, "shorts" if tab == "shorts" else "videos"),
    )
