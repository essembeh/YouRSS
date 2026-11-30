import asyncio
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from httpx import HTTPError, HTTPStatusError, TimeoutException
from loguru import logger
from pydantic import BaseModel, ValidationError
from starlette.status import HTTP_404_NOT_FOUND

from .schema import Page
from .settings import current_config
from .youtube import ChannelDescription, Feed, ScrapingError, YoutubeApi, is_channel_id, is_playlist_id, is_user
from .youtube.cache import known_channel


class Kind(StrEnum):
    CHANNEL = "channel"
    PLAYLIST = "playlist"


class State(StrEnum):
    OK = "ok"
    # The feed came from the fallback cache
    STALE = "stale"
    FAILED = "failed"


class SubscriptionStatus(BaseModel, frozen=True):
    """What a page knows about one of its subscriptions after the fetch (docs/specs/fetch-errors.md §2)."""

    # What the page named: UC…, PL… or @handle
    name: str
    kind: Kind
    state: State
    feed: Feed | None = None
    # Resolved from the feed and completed by the cache; None when nothing could be resolved
    channel: ChannelDescription | None = None
    # Age of the cached copy, when stale
    age: timedelta | None = None
    # A short fixed sentence, when failed
    reason: str | None = None

    @property
    def failed(self) -> bool:
        return self.state is State.FAILED

    @property
    def stale(self) -> bool:
        return self.state is State.STALE

    @property
    def id(self) -> str:
        """The channel or playlist id, the raw name when it could not be resolved."""
        if self.kind is Kind.CHANNEL and self.channel is not None:
            return self.channel.channel_id
        return self.name

    @property
    def label(self) -> str | None:
        """The resolved name: the channel name or the playlist title, None when unknown."""
        if self.kind is Kind.PLAYLIST:
            return self.feed.title if self.feed is not None else None
        return self.channel.name if self.channel is not None else None

    @property
    def initial(self) -> str:
        return (self.label or self.name.lstrip("@"))[:1].upper()


def reason_of(error: BaseException) -> str:
    """A fixed sentence for the visitor: the exception itself goes to the logs only."""
    if isinstance(error, HTTPStatusError):
        if error.response.status_code == HTTP_404_NOT_FOUND:
            return "Youtube does not serve this feed right now"
        return "Youtube answered an error"
    if isinstance(error, TimeoutException):
        return "Youtube did not answer in time"
    if isinstance(error, HTTPError):
        return "Youtube could not be reached"
    if isinstance(error, ScrapingError | ValidationError):
        return "Youtube answered something unexpected"
    return "Could not be fetched"


def _failed(name: str, kind: Kind, error: BaseException, channel: ChannelDescription | None) -> SubscriptionStatus:
    logger.warning("Could not fetch {}: {!r}", name, error)
    return SubscriptionStatus(name=name, kind=kind, state=State.FAILED, channel=channel, reason=reason_of(error))


def _invalid(name: str) -> SubscriptionStatus:
    """A name of the users file which cannot be asked to Youtube (#8): failed, without any request."""
    logger.warning("Not a channel id, a playlist id or a handle: {!r}", name)
    reason = "Not a channel id, a playlist id or a handle"
    return SubscriptionStatus(name=name, kind=Kind.CHANNEL, state=State.FAILED, reason=reason)


def _fetched(name: str, kind: Kind, feed: Feed, resolved: ChannelDescription | None) -> SubscriptionStatus:
    channel = resolved or known_channel(feed.channel_id) or feed.author.to_channel(feed.channel_id)
    age = datetime.now(UTC) - feed.cached_at if feed.cached_at is not None else None
    if age is not None and age > current_config.cache_rss_ttl:
        return SubscriptionStatus(name=name, kind=kind, state=State.STALE, feed=feed, channel=channel, age=age)
    return SubscriptionStatus(name=name, kind=kind, state=State.OK, feed=feed, channel=channel)


async def _fetch(name: str, api: YoutubeApi, *, refresh: bool) -> SubscriptionStatus:
    if is_playlist_id(name):
        try:
            return _fetched(name, Kind.PLAYLIST, await api.get_playlist_rss(name, refresh=refresh), None)
        except Exception as error:
            return _failed(name, Kind.PLAYLIST, error, None)
    if not (is_channel_id(name) or is_user(name)):
        return _invalid(name)
    channel = None
    channel_id = name
    try:
        # A handle (user pages only) must be resolved to its id before its feed can be asked
        if is_user(name):
            channel = await api.get_channel(name)
            channel_id = channel.channel_id
        feed = await api.get_channel_rss(channel_id, refresh=refresh)
        return _fetched(name, Kind.CHANNEL, feed, channel)
    except Exception as error:
        return _failed(name, Kind.CHANNEL, error, known_channel(channel_id))


async def async_fetch(names: list[str], api: YoutubeApi, *, refresh: bool = False) -> list[SubscriptionStatus]:
    """One status per name of the page, in its order; a name given twice is asked once."""
    unique = list(dict.fromkeys(names))
    statuses = dict(
        zip(unique, await asyncio.gather(*[_fetch(name, api, refresh=refresh) for name in unique]), strict=True)
    )
    return [statuses[name] for name in names]


# How many handles are scraped at once for the config of a user
RESOLVE_SLOTS = 4


class Folder(BaseModel):
    name: str
    # Channel and playlist ids, each once
    channels: list[str]


class UserConfig(BaseModel):
    """The pages of a user in the format of an exported page (yourss-page.js)."""

    version: int = 1
    folders: list[Folder]
    # The names of the file which could not be turned into an id
    missing: list[str]


async def resolve_folders(pages: list[Page], api: YoutubeApi) -> UserConfig:
    """The browser only keeps ids: the handles of the file are resolved, each once."""
    names = list(dict.fromkeys(name for page in pages for name in page.channels))
    handles = [name for name in names if is_user(name)]
    # A few at a time: anyone may ask for the config of a user without password
    slots = asyncio.Semaphore(RESOLVE_SLOTS)

    async def resolve(handle: str) -> ChannelDescription:
        async with slots:
            return await api.get_channel(handle)

    found = await asyncio.gather(*[resolve(handle) for handle in handles], return_exceptions=True)
    ids = {name: name for name in names if is_channel_id(name) or is_playlist_id(name)}
    for handle, channel in zip(handles, found, strict=True):
        if isinstance(channel, ChannelDescription):
            ids[handle] = channel.channel_id
        else:
            logger.warning("Could not resolve {}: {!r}", handle, channel)
    folders = [
        Folder(name=page.name, channels=list(dict.fromkeys(ids[name] for name in page.channels if name in ids)))
        for page in pages
    ]
    return UserConfig(folders=folders, missing=[name for name in names if name not in ids])
