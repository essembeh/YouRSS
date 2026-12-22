import re
import unicodedata
from html import escape
from typing import Annotated, Any
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import FileResponse, RedirectResponse
from httpx import HTTPError, HTTPStatusError
from loguru import logger
from pydantic import ValidationError
from starlette.responses import HTMLResponse, PlainTextResponse, Response
from starlette.status import (
    HTTP_303_SEE_OTHER,
    HTTP_400_BAD_REQUEST,
    HTTP_401_UNAUTHORIZED,
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
    HTTP_422_UNPROCESSABLE_CONTENT,
    HTTP_502_BAD_GATEWAY,
)

from ..async_utils import UserConfig, async_fetch, reason_of, resolve_folders
from ..schema import User
from ..security import (
    LOGIN_COOKIE,
    UnknownUser,
    find_user,
    get_auth_user,
    login_token,
    verify_password,
)
from ..settings import current_config, static_folder
from ..youtube import (
    ChannelDescription,
    ScrapingError,
    VideoDescription,
    YoutubeApi,
    parse_channel_reference,
    parse_video_reference,
)
from ..youtube.utils import is_video_id, link_start, parse_start
from .jinja import error_page, is_htmx, template_page
from .legacy import current_address
from .schema import ChannelId
from .utils import folder_address, page_context

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    """The page of the visitor: an empty shell, its folders live in the browser (docs/specs/landing-page.md)."""
    if current_config.hosted_only:
        return error_page(
            request,
            HTTP_403_FORBIDDEN,
            "This instance only has hosted pages",
            "The administrator of this instance does not let visitors build their own page.",
        )
    return template_page(
        request,
        "pages/home.jinja-html",
        title="Home",
        folders=[],
        own_page=True,
    )


def channel_page_address(channel: ChannelDescription) -> str:
    """A portable page named after the channel, holding it, opened on it (docs/specs/video-viewer.md §5)."""
    # Its name as the page cleans a name (yourss-page.js): composed, no separator, at most 32 characters
    cleaned = re.sub(r"[/\\;:,\x00-\x1f\x7f-\x9f]", " ", unicodedata.normalize("NFC", channel.name))
    name = " ".join(cleaned.split())[:32].strip() or "Channel"
    if name in (".", ".."):
        name = "Channel"
    # The page is named after the channel, its folder is the default one of a page
    query = urlencode({"f": "Homepage", "c": channel.channel_id}, quote_via=quote)
    return f"/?{query}#page={quote(name, safe='')};Homepage:{channel.channel_id}"


@router.get("/watch", response_class=HTMLResponse, response_model=None)
async def watch(
    request: Request,
    v: Annotated[str | None, Query(max_length=300)] = None,
    t: Annotated[str | None, Query(max_length=20)] = None,
) -> Response:
    """The viewer of a video, `v` its id or a link redirected to its id (docs/specs/video-viewer.md §3)."""
    text = (v or "").strip()
    # No video, or the `%s` of a bookmark opened without its keyword: how to send links here
    if text in ("", "%s"):
        return template_page(
            request,
            "pages/watch-help.jinja-html",
            title="Open a Youtube video",
            watch_address=f"{request.base_url}watch?v=%s",
            viewer=True,
        )
    if not is_video_id(text):
        video_id = parse_video_reference(text)
        if video_id is None:
            message = "The viewer opens the address of a Youtube video, or the id of a video."
            return error_page(request, HTTP_422_UNPROCESSABLE_CONTENT, "This is not a video", message, link="/")
        start = link_start(text) or parse_start(t)
        query = {"v": video_id} | ({"t": str(start)} if start else {})
        return RedirectResponse(f"/watch?{urlencode(query)}", status_code=HTTP_303_SEE_OTHER)
    api = YoutubeApi()
    youtube_url = f"https://www.youtube.com/watch?v={text}"
    try:
        embed = await api.get_video(text)
    except (HTTPError, ValidationError) as error:
        status = error.response.status_code if isinstance(error, HTTPStatusError) else None
        if status in (HTTP_401_UNAUTHORIZED, HTTP_403_FORBIDDEN):
            message = "Its owner only lets it be played on Youtube."
            return error_page(
                request, HTTP_403_FORBIDDEN, "This video cannot be played here", message, link=youtube_url
            )
        if status in (HTTP_400_BAD_REQUEST, HTTP_404_NOT_FOUND):
            message = "It does not exist, or it was removed or made private."
            return error_page(request, HTTP_404_NOT_FOUND, "This video cannot be found", message, link="/")
        logger.warning("No oEmbed answer for video {}: {}", text, error)
        return error_page(request, HTTP_502_BAD_GATEWAY, "Youtube did not answer", f"{reason_of(error)}.", link="/")
    channel = None
    if (name := parse_channel_reference(embed.author_url)) is not None:
        try:
            channel = await api.get_channel(name)
        except (HTTPError, ScrapingError, ValidationError) as error:
            logger.warning("No channel {} for video {}: {}", name, text, error)
    video = VideoDescription(video_id=text, title=embed.title, channel=channel)
    return template_page(
        request,
        "pages/watch.jinja-html",
        title=embed.title,
        video=video,
        videos=[video],
        start=parse_start(t),
        # No portable page on an instance of hosted pages only
        channel_page=channel_page_address(channel) if channel and not current_config.hosted_only else None,
        hosted_only=current_config.hosted_only,
        viewer=True,
    )


def initial_svg(letter: str) -> str:
    """The avatar of a channel Youtube did not give one for: its initial on a disc."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="32" fill="#2a3140"/>'
        '<text x="32" y="32" dy=".35em" text-anchor="middle" font-family="system-ui, sans-serif" font-size="30" '
        f'font-weight="700" fill="#aab3c5">{escape(letter.upper())}</text></svg>'
    )


@router.get("/avatar/{channel_id}", response_model=None)
async def avatar(channel_id: ChannelId, n: Annotated[str, Query(max_length=1)] = "") -> Response:
    """Redirect to the avatar of a channel on Youtube's CDN, else its initial (docs/specs/fetch-errors.md §1)."""
    try:
        channel = await YoutubeApi().get_channel(channel_id)
    except Exception as error:
        logger.warning("Could not get the avatar of {}: {!r}", channel_id, error)
        channel = None
    if channel is not None and channel.avatar:
        # The browser then loads the image from Youtube: nothing is relayed. It keeps the redirect as long as the
        # server keeps the metadata, so it does not ask again for an avatar the server would not look up again
        max_age = int(current_config.cache_metadata_ttl.total_seconds())
        return RedirectResponse(channel.avatar, headers={"Cache-Control": f"public, max-age={max_age}"})
    # A failure is retried later, without hammering Youtube
    initial = n or (channel.name[:1] if channel is not None else "") or "?"
    return Response(initial_svg(initial), media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/apple-touch-icon.png", response_class=FileResponse)
@router.get("/apple-touch-icon-precomposed.png", response_class=FileResponse)
async def apple_touch_icon() -> FileResponse:
    """The home screen icon, where iOS looks for it when it cannot read the page (a page behind a password)."""
    return FileResponse(
        static_folder / "icons" / "apple-touch-icon.png", headers={"Cache-Control": "public, max-age=3600"}
    )


@router.get("/favicon.ico", response_class=FileResponse)
async def favicon() -> FileResponse:
    """The icon asked by what is not a page (an image, a JSON answer, a bot): a PNG, every browser accepts it."""
    return FileResponse(
        static_folder / "icons" / "favicon-32.png",
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots() -> PlainTextResponse:
    """No robot on the instance: its content is Youtube's, and each visit fetches feeds."""
    return PlainTextResponse("User-agent: *\nDisallow: /\n", headers={"Cache-Control": "public, max-age=86400"})


def login_page(request: Request, user: User, *, error: bool = False) -> HTMLResponse:
    """The login form of a protected user, with a 401 and no Basic challenge (docs/specs/login.md §1)."""
    return template_page(
        request,
        "pages/login.jinja-html",
        status_code=HTTP_401_UNAUTHORIZED,
        title=f"/u/{user.name}",
        user_name=user.name,
        error=error,
    )


@router.post("/u/{username}", response_model=None)
async def user_login(
    request: Request,
    user: User | None = Depends(find_user),
    password: Annotated[str, Form()] = "",
    logout: Annotated[str, Form()] = "",
) -> Response:
    """The login form posts to the page it protects, the answer goes back to it (docs/specs/login.md §2, §7)."""
    # Set by the browser, a page cannot forge it: no login or logout from another site (#10); absent, it passes
    if request.headers.get("sec-fetch-site") == "cross-site":
        return error_page(
            request, HTTP_403_FORBIDDEN, "Cross-site form refused", "This form can only be sent from this instance."
        )
    if user is None:
        raise UnknownUser()
    if logout:
        out = RedirectResponse(f"/u/{user.name}", status_code=HTTP_303_SEE_OTHER)
        out.delete_cookie(LOGIN_COOKIE, path=f"/u/{user.name}", httponly=True, samesite="lax")
        return out
    back = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    if user.password is None:
        return RedirectResponse(back, status_code=HTTP_303_SEE_OTHER)
    if not await verify_password(user, password):
        logger.warning("Wrong login password for {} from {}", user.name, request.client and request.client.host)
        return login_page(request, user, error=True)
    out = RedirectResponse(back, status_code=HTTP_303_SEE_OTHER)
    out.set_cookie(
        LOGIN_COOKIE,
        login_token(user),
        max_age=int(current_config.login_ttl.total_seconds()),
        path=f"/u/{user.name}",
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="lax",
    )
    return out


@router.get("/u/{username}", response_class=HTMLResponse)
async def user_page(
    request: Request,
    user: User = Depends(get_auth_user),
    name: Annotated[str, Query(alias="f", description="The folder to open")] = "",
) -> HTMLResponse:
    """The folders of a user. `f` names the open one: the page, or with the header htmx sends its fragment; without it
    the script opens the last one shown, else the first (docs/specs/landing-page.md §2)."""
    tree: dict[str, Any] = {
        "title": f"/u/{user.name}",
        "user_name": user.name,
        "folders": user.pages,
        "protected": user.password is not None,
        "hosted_only": current_config.hosted_only,
    }
    if name == "":
        return template_page(request, "pages/view.jinja-html", **tree)
    folder = user.page(name)
    if folder is None:
        if is_htmx(request):
            raise HTTPException(HTTP_404_NOT_FOUND)
        message = f"The user /u/{user.name} has no such folder."
        return error_page(request, HTTP_404_NOT_FOUND, "This folder does not exist", message, link=request.url.path)
    statuses = await async_fetch(folder.channels, api=YoutubeApi())
    out = template_page(
        request,
        "partials/folder.jinja-html" if is_htmx(request) else "pages/view.jinja-html",
        link_prefix=f"{folder_address(f'/u/{user.name}', folder.name)}&",
        folder=folder,
        **tree,
        **page_context(statuses),
    )
    # The same address is a page or a fragment: the browser must not take one for the other
    out.headers["Vary"] = "HX-Request"
    return out


@router.get("/u/{username}/config")
async def user_config(user: User = Depends(get_auth_user)) -> UserConfig:
    """The folders of a user as a page of a visitor holds them, to be added to it (docs/specs/landing-page.md §6).
    Under the path of the user, which its login cookie is bound to."""
    if current_config.hosted_only:
        raise HTTPException(HTTP_403_FORBIDDEN)
    return await resolve_folders(user.pages, YoutubeApi())


async def not_found(request: Request) -> Response:
    """What no route answers (default of the router): a former address, else an error which echoes nothing of it."""
    address = current_address(request.scope["path"], request.url.query) if request.method in ("GET", "HEAD") else None
    if address is not None and not is_htmx(request):
        return RedirectResponse(address)
    return error_page(
        request,
        HTTP_404_NOT_FOUND,
        "This page does not exist",
        "No page of this instance has this address.",
        link="/",
    )
