from urllib.parse import quote

from ..youtube import is_channel_id, is_playlist_id
from .utils import folder_address


def current_address(path: str, query: str) -> str | None:
    """What an address of 0.83 became, ``None`` when it is not one (docs/specs/landing-page.md §5)."""
    suffix = f"&{query}" if query else ""
    match path.strip("/").split("/"):
        case [names]:
            # Not counted here: the page of the address tells a folder over the limit
            ids = list(dict.fromkeys(names.split(",")))
            if all(is_channel_id(name) or is_playlist_id(name) for name in ids):
                start = folder_address("/", "Homepage") + suffix if query else "/"
                return f"{start}#page=My%20portable%20page;Homepage:{','.join(ids)}"
        case ["u", user, folder] if user and folder:
            return folder_address(f"/u/{quote(user, safe='')}", folder) + suffix
    return None
