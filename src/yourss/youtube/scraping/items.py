"""Video and short items of a Youtube payload, one parser per known layout (docs/specs/youtube-backend.md)."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any

from glom import Coalesce, GlomError, glom  # type: ignore[import-untyped]  # glom has no type hints

from ..model import ChannelDescription, PlaylistDescription, VideoDescription
from .errors import ScrapingError
from .walk import find_key, iter_key


def simple_url(url: str | None) -> str | None:
    return url.split("?", 1)[0] if url else None


def _is_view_count_part(part: dict[str, Any]) -> bool:
    """
    A metadata part is a counter (views / likes) rather than a date when it
    carries a ``leadingIcon`` (the play-arrow / like glyph) or its
    accessibility label mentions views. Dates never have either.
    """
    if "leadingIcon" in part:
        return True
    label = (part.get("accessibilityLabel") or "").lower()
    return "view" in label


def _published_from_metadata_rows(rows: Any) -> str | None:
    """The relative publish date ("4 weeks ago") of a ``metadataRows`` structure, counters excluded."""
    if not isinstance(rows, list):
        return None
    candidates: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        for part in row.get("metadataParts", []):
            if not isinstance(part, dict):
                continue
            if not part.get("text", {}).get("content"):
                continue
            if _is_view_count_part(part):
                continue
            candidates.append(part)
    if not candidates:
        return None
    for part in candidates:
        if part.get("accessibilityLabel"):
            return str(part["accessibilityLabel"])
    return str(candidates[-1]["text"]["content"])


def _views_from_metadata_rows(rows: Any) -> str | None:
    """The view counter ("90K views") of a ``metadataRows`` structure, when it has one."""
    if not isinstance(rows, list):
        return None
    for row in rows:
        for part in row.get("metadataParts", []) if isinstance(row, dict) else []:
            if not isinstance(part, dict):
                continue
            label = part.get("accessibilityLabel") or ""
            text = part.get("text", {}).get("content") or ""
            if "view" in label.lower():
                return label
            if "view" in text.lower():
                return text
    return None


# The badge of a video thumbnail is its duration ("11:46", "1:02:03"), or a label such as "LIVE"
_DURATION = re.compile(r"^\d{1,2}(?::\d{2}){1,2}$")


def _duration_from_badges(image: Any) -> str | None:
    """The duration shown on the thumbnail of a ``lockupViewModel``, when it has one."""
    for badge in iter_key("thumbnailBadgeViewModel", image if isinstance(image, dict) else {}, dict):
        if _DURATION.match(text := str(badge.get("text") or "")):
            return text
    return None


def _nested_text(payload: Any, key: str) -> str | None:
    """Find ``key`` anywhere in ``payload`` then read its ``.content`` string."""
    node = find_key(key, payload, dict)
    return node.get("content") if node else None


def _first_source_url(node: Any) -> str | None:
    """First ``sources[].url`` (or ``thumbnails[].url``) found under ``node``."""
    sources = find_key("sources", node, list) or find_key("thumbnails", node, list)
    if sources and isinstance(sources[0], dict):
        return sources[0].get("url")
    return None


class ItemParser(ABC):
    """Parser for one kind of node (``node_key``), found anywhere in the payload."""

    node_key: str

    def iter_nodes(self, payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
        yield from iter_key(self.node_key, payload, dict)

    @abstractmethod
    def extract(self, node: dict[str, Any]) -> dict[str, Any] | None:
        """Return ``VideoDescription`` kwargs, or ``None`` to skip the node."""

    def parse(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for node in self.iter_nodes(payload):
            try:
                data = self.extract(node)
            except GlomError:
                data = None
            if data is not None:
                out.append(data)
        return out


class LockupVideoParser(ItemParser):
    """New ``lockupViewModel`` videos (also covers live/streams replays)."""

    node_key = "lockupViewModel"

    _TITLE = Coalesce(
        "metadata.lockupMetadataViewModel.title.content",
        default=None,
    )
    _THUMBNAIL = Coalesce(
        "contentImage.thumbnailViewModel.image.sources.0.url",
        default=None,
    )
    _METADATA_ROWS = Coalesce(
        "metadata.lockupMetadataViewModel.metadata.contentMetadataViewModel.metadataRows",
        default=None,
    )

    def extract(self, node: dict[str, Any]) -> dict[str, Any] | None:
        # Only real videos: shorts use shortsLockupViewModel, channels/playlists
        # would have a different contentType.
        content_type = node.get("contentType", "")
        if content_type and "VIDEO" not in content_type:
            return None
        video_id = node.get("contentId")
        if not video_id:
            return None
        thumbnail = glom(node, self._THUMBNAIL)
        rows = glom(node, self._METADATA_ROWS)
        return {
            "video_id": video_id,
            "title": glom(node, self._TITLE) or "",
            "published_text": _published_from_metadata_rows(rows),
            "views_text": _views_from_metadata_rows(rows),
            "duration_text": _duration_from_badges(node.get("contentImage")),
            "thumbnail": simple_url(thumbnail),
        }


class PlaylistLockupParser(LockupVideoParser):
    """The ``lockupViewModel`` of a playlist page: each video also names its channel, a playlist mixes them."""

    _AVATAR = Coalesce(
        "metadata.lockupMetadataViewModel.image.decoratedAvatarViewModel.avatar.avatarViewModel.image.sources.0.url",
        default="",
    )

    def extract(self, node: dict[str, Any]) -> dict[str, Any] | None:
        out = super().extract(node)
        if out is not None:
            out["channel"] = self._channel(node)
        return out

    def _channel(self, node: dict[str, Any]) -> ChannelDescription | None:
        # The channel is the metadata part whose text links to a browse endpoint of a channel
        for part in iter_key("metadataParts", glom(node, self._METADATA_ROWS) or [], list):
            for item in part:
                text = item.get("text") or {}
                for run in text.get("commandRuns") or []:
                    browse = find_key("browseEndpoint", run, dict) or {}
                    if str(browse.get("browseId", "")).startswith("UC") and text.get("content"):
                        return ChannelDescription(
                            channel_id=browse["browseId"], name=text["content"], avatar=glom(node, self._AVATAR)
                        )
        return None


class LegacyVideoParser(ItemParser):
    """Legacy ``videoRenderer`` videos (kept as a fallback)."""

    node_key = "videoRenderer"

    _TITLE = Coalesce("title.runs.0.text", "title.simpleText", default=None)
    _PUBLISHED = Coalesce("publishedTimeText.simpleText", default=None)
    _VIEWS = Coalesce("viewCountText.simpleText", default=None)
    _DURATION = Coalesce("lengthText.simpleText", default=None)
    _THUMBNAIL = Coalesce("thumbnail.thumbnails.0.url", default=None)

    def extract(self, node: dict[str, Any]) -> dict[str, Any] | None:
        video_id = node.get("videoId")
        if not video_id:
            return None
        thumbnail = glom(node, self._THUMBNAIL)
        return {
            "video_id": video_id,
            "title": glom(node, self._TITLE) or "",
            "published_text": glom(node, self._PUBLISHED),
            "views_text": glom(node, self._VIEWS),
            "duration_text": glom(node, self._DURATION),
            "thumbnail": simple_url(thumbnail),
        }


class ShortsLockupParser(ItemParser):
    """New ``shortsLockupViewModel`` shorts."""

    node_key = "shortsLockupViewModel"

    _TITLE = Coalesce("overlayMetadata.primaryText.content", default=None)
    _SUBTITLE = Coalesce(
        "overlayMetadata.secondRow.metadataParts.0.text.content",
        "overlayMetadata.secondaryText.content",
        default=None,
    )
    _THUMBNAIL = Coalesce(
        "thumbnailViewModel.image.sources.0.url",
        "onTap.innertubeCommand.reelWatchEndpoint.thumbnail.thumbnails.0.url",
        default=None,
    )
    _VIDEO_ID = Coalesce(
        "onTap.innertubeCommand.reelWatchEndpoint.videoId",
        default=None,
    )

    def extract(self, node: dict[str, Any]) -> dict[str, Any] | None:
        video_id = glom(node, self._VIDEO_ID)
        if not video_id:
            # entityId looks like "shorts-shelf-item-<videoId>"
            entity_id = node.get("entityId", "")
            video_id = entity_id.rsplit("-", 1)[-1] if entity_id else None
        if not video_id:
            return None
        thumbnail = glom(node, self._THUMBNAIL)
        return {
            "video_id": video_id,
            "title": glom(node, self._TITLE) or "",
            # Shorts carry no publish date, only a view count.
            "views_text": glom(node, self._SUBTITLE),
            "thumbnail": simple_url(thumbnail),
            "short": True,
        }


class LegacyShortsParser(ItemParser):
    """Legacy ``richItemRenderer`` shorts (kept as a fallback)."""

    node_key = "richItemRenderer"

    def extract(self, node: dict[str, Any]) -> dict[str, Any] | None:
        content = node.get("content")
        if not isinstance(content, dict):
            return None
        endpoint = find_key("reelWatchEndpoint", content, dict)
        video_id = endpoint.get("videoId") if endpoint else None
        if not video_id:
            return None
        thumbnail = _first_source_url(find_key("thumbnail", content, dict))
        return {
            "video_id": video_id,
            "title": _nested_text(content, "primaryText") or "",
            "views_text": _nested_text(content, "secondaryText"),
            "thumbnail": simple_url(thumbnail),
            "short": True,
        }


# Parser chains: tried in order, first one that yields items wins.
VIDEO_PARSERS: list[ItemParser] = [LockupVideoParser(), LegacyVideoParser()]
SHORTS_PARSERS: list[ItemParser] = [ShortsLockupParser(), LegacyShortsParser()]
PLAYLIST_PARSERS: list[ItemParser] = [PlaylistLockupParser(), LegacyVideoParser()]


def _looks_like_video_payload(payload: dict[str, Any]) -> bool:
    """
    True if the payload contains any known video/short node key. Used to tell
    "this channel genuinely has no videos" apart from "Youtube changed its
    structure and we can no longer parse it".
    """
    keys = {p.node_key for p in (*VIDEO_PARSERS, *SHORTS_PARSERS)}
    return any(next(iter_key(key, payload, dict), None) is not None for key in keys)


def parse_items(payload: dict[str, Any], parsers: list[ItemParser]) -> list[dict[str, Any]]:
    """
    Run ``parsers`` in order and return the first non-empty result.

    Raises :class:`ScrapingError` if the payload looks like it should contain
    videos but no parser could extract a single item.
    """
    for parser in parsers:
        if items := parser.parse(payload):
            return items
    if _looks_like_video_payload(payload):
        raise ScrapingError(
            "Youtube payload contains video-like nodes but none could be parsed: the page structure has likely changed."
        )
    return []


def parse_videos(payload: dict[str, Any], *, shorts: bool = False) -> list[VideoDescription]:
    """Videos (or shorts) found anywhere in ``payload``, in page order."""
    parsers = SHORTS_PARSERS if shorts else VIDEO_PARSERS
    return [VideoDescription(**item) for item in parse_items(payload, parsers)]


def parse_playlist_videos(payload: dict[str, Any]) -> list[VideoDescription]:
    """Videos of a playlist found anywhere in ``payload``, in playlist order, with their channel."""
    return [VideoDescription(**item) for item in parse_items(payload, PLAYLIST_PARSERS)]


class LockupPlaylistParser(ItemParser):
    """``lockupViewModel`` playlists, the Playlists tab of a channel (podcasts and courses are playlists too)."""

    node_key = "lockupViewModel"
    _KINDS = ("PLAYLIST", "PODCAST", "COURSE")

    _TITLE = Coalesce("metadata.lockupMetadataViewModel.title.content", default=None)
    _THUMBNAIL = Coalesce(
        "contentImage.collectionThumbnailViewModel.primaryThumbnail.thumbnailViewModel.image.sources.0.url",
        default="",
    )

    def extract(self, node: dict[str, Any]) -> dict[str, Any] | None:
        if not node.get("contentType", "").endswith(self._KINDS):
            return None
        playlist_id, title = node.get("contentId"), glom(node, self._TITLE)
        if not playlist_id or not title:
            return None
        badges = iter_key("thumbnailBadgeViewModel", node.get("contentImage") or {}, dict)
        return {
            "playlist_id": playlist_id,
            "title": title,
            "thumbnail": glom(node, self._THUMBNAIL),
            "count_text": next((badge["text"] for badge in badges if badge.get("text")), None),
        }


PLAYLIST_CARD_PARSERS: list[ItemParser] = [LockupPlaylistParser()]


def parse_playlist_cards(payload: dict[str, Any]) -> list[PlaylistDescription]:
    """Playlists found anywhere in ``payload``, in page order; like the videos, nodes none can read are an error."""
    for parser in PLAYLIST_CARD_PARSERS:
        if items := parser.parse(payload):
            return [PlaylistDescription(**item) for item in items]
    if any(next(iter_key(parser.node_key, payload, dict), None) is not None for parser in PLAYLIST_CARD_PARSERS):
        raise ScrapingError("Youtube payload contains playlist-like nodes but none could be parsed.")
    return []
