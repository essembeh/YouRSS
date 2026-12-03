from datetime import timedelta
from enum import Enum
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """Every setting is a YOURSS_<NAME> environment variable (see the README and the Helm values)."""

    model_config = SettingsConfigDict(env_prefix="YOURSS_")

    # Only the hosted pages: visitors build no local nor portable page (docs/specs/landing-page.md §5)
    hosted_only: bool = False
    # How many channels and playlists a folder of these pages may hold: each is a request to Youtube, asked by anyone
    max_folder_items: int = Field(default=20, ge=1)
    # A link on each card to share the video: share sheet of the system, else mail
    share_enabled: bool = True
    # Serve the generated API documentation (/docs, /redoc, /openapi.json); off outside development
    api_docs_enabled: bool = False
    # YAML file declaring the users and their hosted pages
    users_file: Path | None = None
    # Disk cache of the feeds and channel metadata (docs/specs/disk-cache.md), off by default; a temporary folder when
    # none is given
    cache_enabled: bool = False
    cache_folder: Path | None = None
    # A cached feed younger than the TTL is served without asking Youtube
    cache_rss_ttl: timedelta = timedelta(minutes=30)
    # When the fetch fails, a cached feed younger than this is served instead of the error
    cache_rss_fallback_ttl: timedelta = timedelta(hours=48)
    # A cached channel description younger than this is served without scraping Youtube
    cache_metadata_ttl: timedelta = timedelta(days=7)
    # Refresh the feeds of every page in the background, a round every cache_rss_ttl minus a minute
    warmup_enabled: bool = False
    # How long the login of a user behind a password lasts in a browser (docs/specs/login.md §8)
    login_ttl: timedelta = timedelta(days=90)

    @model_validator(mode="after")
    def _check_cache_ttls(self) -> Self:
        if self.cache_rss_ttl > self.cache_rss_fallback_ttl:
            raise ValueError("cache_rss_ttl must not exceed cache_rss_fallback_ttl")
        return self


class PasswordMethod(Enum):
    CLEAR = "clear"
    ARGON2 = "argon2"


class Password(BaseModel):
    method: PasswordMethod
    value: SecretStr


# Channel ids, handles and playlist ids, at least one
Channels = Annotated[list[str], Field(min_length=1)]
# A page or user name: in the URL (`/u/<user>?f=<page>`), a DOM id, a Secret key in the chart
Name = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")]


class Page(BaseModel):
    """A page of a user, its folder `/u/<user>?f=<name>`."""

    # Unknown keys are refused: a typo must not go unnoticed
    model_config = ConfigDict(extra="forbid")

    name: Name
    # Ignored: the `/p/<publish>` pages are gone, a file written for them must still load
    publish: Name | None = None
    # Refreshed by the background warm-up (YOURSS_WARMUP_ENABLED); off, its feeds are only fetched on a visit
    warmup: bool = True
    channels: Channels


class User(BaseModel):
    """A user holds pages, its folders (`/u/<name>?f=<page>`); its password protects them all."""

    model_config = ConfigDict(extra="forbid")

    name: Name
    password: Password | None = None
    pages: Annotated[list[Page], Field(min_length=1)]

    @model_validator(mode="after")
    def _check_pages(self) -> Self:
        names = [page.name for page in self.pages]
        if len(set(names)) != len(names):
            raise ValueError("the pages of a user have distinct names")
        return self

    def page(self, name: str) -> Page | None:
        return next((page for page in self.pages if page.name == name), None)


class UsersConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    users: list[User] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        users = [user.name for user in self.users]
        if len(set(users)) != len(users):
            raise ValueError("the users have distinct names")
        return self

    @property
    def pages(self) -> list[Page]:
        """Every page, user after user."""
        return [page for user in self.users for page in user.pages]
