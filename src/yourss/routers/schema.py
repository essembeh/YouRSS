from typing import Annotated
from unicodedata import category

from fastapi import Path
from pydantic import AfterValidator

from ..settings import current_config
from ..youtube import is_channel_id, is_playlist_id
from ..youtube.utils import CHANNEL_PATTERN, USER_PATTERN

UserId = Annotated[str, Path(pattern=USER_PATTERN)]
ChannelId = Annotated[str, Path(pattern=CHANNEL_PATTERN)]


def _folder_name(value: str) -> str:
    if value in (".", "..") or any(char in "/\\;:," or category(char) in ("Cc", "Cs") for char in value):
        raise ValueError("not a folder name")
    return value


# A folder of a visitor, the same rule as yourss-page.js: any text but the separators of an address and of an export
FolderName = Annotated[str, Path(min_length=1, max_length=32), AfterValidator(_folder_name)]
# Any playlist the Playlists tab of a channel links to, shown but never added to a page: short PL ids, favorites (FL)
ShownPlaylistId = Annotated[str, Path(pattern=r"^(?:PL|FL)[A-Za-z0-9_-]{10,32}$")]

# Room given to each allowed subscription in the raw text: the longest one, 4 times (duplicates are tolerated)
_SUBSCRIPTION_ROOM = 35 * 4


def parse_subscriptions(text: str) -> list[str] | None:
    """The channel and playlist ids of a folder, each once; None when one is invalid or when there are too many."""
    limit = current_config.max_folder_items
    # Bounded before it is split, whatever it holds
    if len(text) > limit * _SUBSCRIPTION_ROOM:
        return None
    out = list(dict.fromkeys(text.split(","))) if text else []
    return out if len(out) <= limit and all(is_channel_id(name) or is_playlist_id(name) for name in out) else None
