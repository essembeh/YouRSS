from typing import Annotated, Any
from unicodedata import category

from fastapi import Path
from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, TypeAdapter
from pydantic_core import PydanticCustomError

from ..settings import current_config
from ..youtube.utils import CHANNEL_PATTERN, PLAYLIST_PATTERN, USER_PATTERN
from .utils import split_subscriptions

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

# One subscription of a folder: a channel id or a playlist id. A handle is resolved once, by /api/resolve, when the
# channel is added
Subscription = Annotated[str, StringConstraints(pattern=f"{CHANNEL_PATTERN}|{PLAYLIST_PATTERN}")]
# Room given to each allowed subscription in the raw path: the longest one, 4 times (duplicates are tolerated)
_SUBSCRIPTION_ROOM = 35 * 4


def _too_many() -> PydanticCustomError:
    limit = current_config.max_page_items
    return PydanticCustomError(
        "too_many_subscriptions", "A folder holds at most {limit} channels and playlists", {"limit": limit}
    )


def _split(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    # Bounded before it is split, whatever it holds
    if len(value) > current_config.max_page_items * _SUBSCRIPTION_ROOM:
        raise _too_many()
    return split_subscriptions(value)


def _limited(value: list[str]) -> list[str]:
    if len(value) > current_config.max_page_items:
        raise _too_many()
    return value


# The channels of a folder: subscriptions separated by commas, without duplicate
Subscriptions = Annotated[list[Subscription], BeforeValidator(_split), Field(min_length=1), AfterValidator(_limited)]
SUBSCRIPTIONS = TypeAdapter(Subscriptions)
