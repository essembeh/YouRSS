from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

import arrow
from fastapi import Request
from jinja2 import Environment, FileSystemLoader
from starlette.status import HTTP_200_OK
from starlette.templating import Jinja2Templates, _TemplateResponse

from .. import __version__
from ..settings import current_config, static_folder, templates_folder
from .utils import age_text, folder_address


def date_humanize(date: datetime) -> str:
    return arrow.get(date).humanize()


def static_url(path: str) -> str:
    # The mtime busts the browser cache as soon as an asset changes
    file = static_folder / path
    version = int(file.stat().st_mtime) if file.exists() else __version__
    return f"/static/{path}?v={version}"


# Jinja customization
jinja_env = Environment(loader=FileSystemLoader(templates_folder), autoescape=True)
jinja_env.filters["date_humanize"] = date_humanize
jinja_env.filters["age_text"] = age_text
jinja_env.globals["static_url"] = static_url
jinja_env.globals["folder_address"] = folder_address
jinja_env.globals["share_enabled"] = lambda: current_config.share_enabled

jinja = Jinja2Templates(env=jinja_env)


def link_prefix(request: Request) -> str:
    """Start of a link to a channel of the page (`<prefix>c=<id>`): its path and folder, which htmx names."""
    current = urlsplit(request.headers.get("hx-current-url") or str(request.url))
    # Only a local path may end in a link
    path = current.path if current.path.startswith("/") and not current.path.startswith("//") else "/"
    folder = parse_qs(current.query).get("f")
    return f"{folder_address(path, folder[-1])}&" if folder else f"{path}?"


def home_path() -> str:
    """Where the brand links lead: an empty one reloads the page, when the home page would be refused."""
    return "" if current_config.hosted_only else "/"


def template_page(
    request: Request, template_name: str, *, status_code: int = HTTP_200_OK, **kwargs: Any
) -> _TemplateResponse:
    return jinja.TemplateResponse(
        request,
        template_name,
        context={
            "request": request,
            "link_prefix": link_prefix(request),
            "home_path": home_path(),
            "max_folder_items": current_config.max_folder_items,
            "version": __version__,
        }
        | {k: v for k, v in kwargs.items() if v is not None},
        status_code=status_code,
    )


def error_page(
    request: Request, status_code: int, title: str, message: str, *, link: str | None = None
) -> _TemplateResponse:
    # No way to a home page that would be refused
    if link == "/":
        link = home_path() or None
    return template_page(
        request,
        "pages/error.jinja-html",
        status_code=status_code,
        title=title,
        message=message,
        link=link,
    )


def is_htmx(request: Request) -> bool:
    """A fragment is asked, not a page."""
    return request.headers.get("hx-request") == "true"
