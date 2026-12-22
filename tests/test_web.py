import hashlib
import json
import re
from urllib.parse import parse_qs, quote, urlsplit

from bs4 import BeautifulSoup
from fastapi import Request
from httpx import AsyncClient, BasicAuth
from pydantic import TypeAdapter, ValidationError
from pytest import MonkeyPatch, mark, raises

from tests.sample import sample_playlist
from yourss.routers.jinja import link_prefix
from yourss.routers.schema import FolderName
from yourss.routers.utils import next_page_url
from yourss.routers.web import channel_page_address
from yourss.settings import current_config, static_folder
from yourss.youtube import ChannelDescription, ChannelPage, ChannelTab, YoutubeApi
from yourss.youtube.utils import CHANNEL_PATTERN, PLAYLIST_PATTERN

# What htmx sends with each of its requests
HTMX = {"HX-Request": "true"}
CHANNEL = "UCVooVnzQxPSTXTMzSi1s6uw"
PLAYLIST_ID = "PLw-vK1_d04zZCal3yMX_T23h5nDJ2toTk"


async def test_home_shell(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(current_config, "max_folder_items", 7)
    for path in ("/", "/?f=unknown-here", "/?f=Mes%20vid%C3%A9os&c=UCxxx"):
        resp = await client.get(path)
        assert resp.status_code == 200
        soup = BeautifulSoup(resp.text, features="html.parser")
        assert soup.body is not None and soup.body["data-folder-max"] == "7"
        assert len(soup.select("#yourss-export .yourss-export-tile[data-action^=export-]")) == 3
        assert soup.select_one("#yourss-export a[href][data-action=export-copy]") is not None
        assert soup.select_one("input#yourss-import-file[type=file]") is not None
        # The start is in the content, a folder is loaded over it: an add form, the demo, the themes
        (start,) = soup.select("#yourss-content > section#yourss-start-page[hidden]")
        assert start.select("form.yourss-add-form") and start.select("[data-action=import]")
        (demo,) = start.select("[data-action=use-demo]")
        assert len(str(demo["data-ids"]).split(",")) == 4
        themes = start.select('[data-action="set-theme"]')
        assert [str(el["data-value"]) for el in themes] == ["neon", "dark", "light"]
        assert soup.select_one("#yourss-add") is not None
        # The menu of the page is in the sidebar only, the settings in it; it is a child of body
        assert len(soup.select('.yourss-sidebar-head [data-action="page-menu"]')) == 1
        assert soup.select('.yourss-topbar [data-action="page-menu"]') == []
        assert soup.select(".yourss-settings-btn") == []
        menus = {str(menu["id"]): menu for menu in soup.select("body > .yourss-account-menu")}
        assert [
            [str(item["data-action"]) for item in menu.select("button[data-action]")] for menu in menus.values()
        ] == [
            [
                "rename-page",
                "export",
                "import",
                "add-portable",
                "replace-by-portable",
                "new-portable",
                "settings",
                "tour",
            ],
            ["rename-folder", "move-folder", "move-folder", "remove-folder"],
        ]
        assert soup.select_one("dialog#yourss-folder-dialog form.yourss-folder-form input[name=name]") is not None
        assert len(soup.select('.yourss-folder-steps [data-action="new-folder"]')) == 1
        assert soup.select('#yourss-settings :is([data-action^="export"], [data-action="import"])') == []
        # The folders come from the browser: only the empty row to clone is served
        assert soup.select("nav details.yourss-folder") == []
        assert "yourss-folder-template" in resp.text


# The library is served as published on npm, never edited: to update with it (CLAUDE.md, "Vendored libraries")
QR_LIBRARY = {
    "/static/qr-0.7.2/index.js": "3e3d38c37ecc5691b1edcc5b0dd6882b78280dc7f2130168bd7df074d1b21e47",
    "/static/qr-0.7.2/decode.js": "9d7c0bb9a53cf58db5499b437a92512847d560d2ac20eebfb17b1e3820552f29",
    "/static/qr-0.7.2/LICENSE-MIT": "07a9f887e9215644439b808628b09f8eece932d79130ff563f958f3a1783e684",
}


async def test_qr_library(client: AsyncClient) -> None:
    page = (await client.get("/")).text
    for path, sha256 in QR_LIBRARY.items():
        resp = await client.get(path)
        assert resp.status_code == 200 and hashlib.sha256(resp.content).hexdigest() == sha256
        if path.endswith(".js"):
            assert f'": "{path}"' in page and "javascript" in resp.headers["content-type"]


def test_rules_of_the_page_are_the_same_in_the_browser() -> None:
    """No build step shares them: the rules of yourss-page.js mirror those of the server (routers/schema.py)."""
    script = (static_folder / "yourss-page.js").read_text()
    (limit,) = re.findall(r"^const NAME_LENGTH = (\d+)$", script, re.M)
    assert r"const FORBIDDEN = /[/\\;:,\p{Cc}\p{Cs}]/u" in script
    name = TypeAdapter(FolderName)
    for refused in ("", "a" * (int(limit) + 1), ".", "..", *"/\\;:,\x07"):
        with raises(ValidationError):
            name.validate_python(refused)
    assert name.validate_python("a" * int(limit))
    (pattern,) = re.findall(r"^const SUBSCRIPTION = /(.*)/$", script, re.M)
    for value in (CHANNEL, PLAYLIST_ID, CHANNEL[:-1], PLAYLIST_ID + "a", "@JonnyGiger", "FL" + "a" * 22, ""):
        server = bool(re.fullmatch(f"{CHANNEL_PATTERN}|{PLAYLIST_PATTERN}", value))
        assert bool(re.fullmatch(pattern, value, re.ASCII)) is server


async def test_history_miss_does_not_send_the_address(client: AsyncClient) -> None:
    # htmx would send the fragment of an exported page, the folders, with its history request
    soup = BeautifulSoup((await client.get("/")).text, "html.parser")
    (meta,) = soup.select("meta[name=htmx-config]")
    assert json.loads(str(meta["content"]))["refreshOnHistoryMiss"] is True


async def test_every_module_is_in_the_import_map(client: AsyncClient) -> None:
    soup = BeautifulSoup((await client.get("/")).text, "html.parser")
    (importmap,) = soup.select("script[type=importmap]")
    imports = json.loads(importmap.get_text())["imports"]
    modules = {path.stem.replace("-", "/", 1) for path in static_folder.glob("yourss-*.js")}
    assert set(imports) == modules | {"yourss/qr", "yourss/qr-decode"}
    for path in imports.values():
        assert (await client.get(path)).status_code == 200


async def test_own_folder_fragment(client: AsyncClient) -> None:
    channel = "UCVooVnzQxPSTXTMzSi1s6uw"
    resp = await client.get(f"/htmx/folder/music?ids={channel}", headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    assert soup.select_one('[data-folder-page="music"]') is not None
    assert soup.select_one('ul[data-folder-list="music"][hx-swap-oob="true"]') is not None
    remove = soup.select_one('button[data-action="remove-channel"]')
    assert remove is not None and remove["data-id"] == channel
    link = soup.select_one(f'li[data-channel-id="{channel}"] a')
    assert link is not None and link["href"] == f"/?f=music&c={channel}"


async def test_own_folder_free_name(client: AsyncClient) -> None:
    name = 'Vidéos & "live" 👨‍👩‍👧 100%'
    address = quote(name, safe="")
    resp = await client.get(f"/htmx/folder/{address}?ids={CHANNEL}", headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    (page,) = soup.select("[data-folder-page]")
    assert page["data-folder-page"] == name
    link = soup.select_one(f'li[data-channel-id="{CHANNEL}"] a')
    assert link is not None and link["href"] == f"/?f={address}&c={CHANNEL}"
    # The same menu on both kinds of pages, the settings in it
    other = BeautifulSoup((await client.get("/u/alice")).text, features="html.parser")
    assert other.select('[data-action="page-menu"]') and other.select(".yourss-settings-btn") == []


async def test_own_empty_folder_asks_nothing(client: AsyncClient) -> None:
    resp = await client.get("/htmx/folder/empty", headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    (form,) = soup.select('[data-folder-page="empty"] form.yourss-add-form')
    assert form["data-folder"] == "empty"


async def test_own_folder_with_failures(client: AsyncClient) -> None:
    unknown = ["PL" + "A" * 32, "UC" + "A" * 22]
    ids = ",".join([PLAYLIST_ID, CHANNEL, "UCQsmxaMzYr76Yd1iqMEq8TA", *unknown])
    resp = await client.get(f"/htmx/folder/mixed?ids={ids}", headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    videos = [str(div["data-video-id"]) for div in soup.select(".yourss-video")]
    # Each video is listed once, a channel and its playlist side by side
    assert len(videos) == len(set(videos)) > 30
    failed = soup.find_all("li", class_="is-failed")
    # Unnamed entries are listed last, by raw id
    assert [str(li.get("data-channel-id") or li.get("data-playlist-id")) for li in failed] == unknown
    (notice,) = soup.find_all("div", class_="is-warning")
    assert "2 of 5 subscriptions could not be refreshed." in notice.get_text()
    assert len(notice.find_all("li")) == 2
    # A click on a failed entry is a retry
    assert all(a["hx-sync"] == "#yourss-content:replace" for li in failed for a in li.find_all("a"))
    assert len(soup.select("button[data-action=remove-channel]")) == 5


async def test_both_pages_have_the_same_frame(client: AsyncClient) -> None:
    def frame(html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        # What a visitor edits is the only difference: their folders, and the commands on them
        for editable in soup.select(".yourss-nav, #yourss-page-menu, dialog, template, main"):
            editable.decompose()
        return [f"{tag.name}.{'.'.join(tag.get('class') or [])}" for tag in soup.select("header *, aside *")]

    home, user = [(await client.get(path)).text for path in ("/", "/u/alice")]
    assert frame(home) == frame(user) and "button.yourss-brand-menu" in frame(user)
    menus = [BeautifulSoup(html, "html.parser").select("#yourss-page-menu [data-action]") for html in (home, user)]
    assert [[str(item["data-action"]) for item in menu] for menu in menus] == [
        ["rename-page", "export", "import", "add-portable", "replace-by-portable", "new-portable", "settings", "tour"],
        ["add-user", "new-portable", "settings"],
    ]


async def test_user_config(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    resp = await client.get("/u/alice/config")
    assert resp.status_code == 200
    body = resp.json()
    assert body["version"] == 1 and body["missing"] == []
    assert [folder["name"] for folder in body["folders"]] == FOLDERS
    # What the browser accepts: ids only, each once
    for folder in body["folders"]:
        assert TypeAdapter(FolderName).validate_python(folder["name"])
        assert folder["channels"] and len(set(folder["channels"])) == len(folder["channels"])
        assert all(re.fullmatch(f"{CHANNEL_PATTERN}|{PLAYLIST_PATTERN}", name) for name in folder["channels"])
    assert CHANNEL in body["folders"][0]["channels"]

    async def failing(self: YoutubeApi, name: str) -> None:
        raise RuntimeError("down")

    with monkeypatch.context() as patch:
        patch.setattr(YoutubeApi, "get_channel", failing)
        body = (await client.get("/u/alice/config")).json()
        assert body["missing"] == ["@ben-j", "@JonnyGiger"]
        assert body["folders"][0]["channels"] == ["UCOaAb5oXQ9x2hSmINrffWBQ", PLAYLIST_ID]

    assert (await client.get("/u/unknown/config")).status_code == 404
    monkeypatch.setattr(current_config, "hosted_only", True)
    assert (await client.get("/u/alice/config")).status_code == 403
    assert "add-user" not in (await client.get("/u/alice")).text


async def test_user_folders_behind_the_password(client: AsyncClient) -> None:
    resp = await client.get("/u/bob/config")
    assert resp.status_code == 401 and "UC" not in resp.text.split("<main")[1]
    assert (await client.get("/u/bob/config", auth=BasicAuth("bob", "nope"))).status_code == 401
    # The cookie of the login form reaches it
    await client.post("/u/bob", data={"password": "foo"})
    resp = await client.get("/u/bob/config")
    assert resp.status_code == 200 and [folder["name"] for folder in resp.json()["folders"]] == ["Homepage"]
    await client.post("/u/bob", data={"logout": "1"})
    assert (await client.get("/u/bob/config")).status_code == 401


async def test_hosted_only(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(current_config, "hosted_only", True)
    for path in ("/", "/?f=Homepage"):
        resp = await client.get(path)
        assert resp.status_code == 403 and "This instance only has hosted pages" in resp.text
        assert "data-own-page" not in resp.text
    assert (await client.get("/api/resolve", params={"q": CHANNEL})).status_code == 403
    assert (await client.get(f"/htmx/folder/music?ids={CHANNEL}", headers=HTMX)).status_code == 403
    # The users remain
    resp = await client.get("/u/alice?f=Homepage")
    assert resp.status_code == 200 and "remove-channel" not in resp.text


@mark.parametrize("enabled", [True, False])
@mark.parametrize("path", ["/wp-login.php", "/p/fun", f"/{CHANNEL},nope", f"/a/{CHANNEL}", "/a/b/c"])
async def test_unknown_path(client: AsyncClient, monkeypatch: MonkeyPatch, path: str, enabled: bool) -> None:
    monkeypatch.setattr(current_config, "hosted_only", not enabled)
    resp = await client.get(path)
    assert resp.status_code == 404 and "This page does not exist" in resp.text
    # No way to a home page that would be refused
    assert ("yourss-empty-action" in resp.text) is enabled
    assert ('href="/"' in resp.text) is enabled


@mark.parametrize(
    "path,location",
    [
        (f"/{CHANNEL}", f"/#page=My%20portable%20page;Homepage:{CHANNEL}"),
        (f"/{CHANNEL}/", f"/#page=My%20portable%20page;Homepage:{CHANNEL}"),
        (
            f"/{CHANNEL},{PLAYLIST_ID}%2C{CHANNEL}",
            f"/#page=My%20portable%20page;Homepage:{CHANNEL},{PLAYLIST_ID}",
        ),
        (f"/{CHANNEL}?c={CHANNEL}", f"/?f=Homepage&c={CHANNEL}#page=My%20portable%20page;Homepage:{CHANNEL}"),
        ("/u/alice/fun", "/u/alice?f=fun"),
        (f"/u/alice/Card%20magic/?c={CHANNEL}", f"/u/alice?f=Card%20magic&c={CHANNEL}"),
        ("/u/a%3Fb/c%26d%23e", "/u/a%3Fb?f=c%26d%23e"),
    ],
)
async def test_legacy_address(client: AsyncClient, path: str, location: str) -> None:
    resp = await client.get(path)
    assert resp.status_code == 307 and resp.headers["location"] == location
    # A page only, never a fragment nor a form
    assert (await client.get(path, headers=HTMX)).status_code == 404
    assert (await client.post(path)).status_code == 404


async def test_legacy_address_unlimited(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(current_config, "max_folder_items", 1)
    assert (await client.get(f"/{CHANNEL},{PLAYLIST_ID}")).headers["location"].endswith(f"{CHANNEL},{PLAYLIST_ID}")


@mark.parametrize(
    "path,http_status",
    [
        ("/htmx/folder/music?ids=nope", 422),  # not an id
        ("/htmx/folder/music?ids=@JonnyGiger", 422),  # a handle is resolved when it is added
        # Not a folder name
        ("/htmx/folder/a%3Bb", 422),
        ("/htmx/folder/a%5Cb", 422),
        ("/htmx/folder/bell%07", 422),
        ("/htmx/folder/" + "a" * 33, 422),
    ],
)
async def test_own_folder_refused(client: AsyncClient, path: str, http_status: int) -> None:
    assert (await client.get(path, headers=HTMX)).status_code == http_status


async def test_own_folder_limit(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(current_config, "max_folder_items", 1)
    ids = "UCVooVnzQxPSTXTMzSi1s6uw,UCQsmxaMzYr76Yd1iqMEq8TA"
    assert (await client.get(f"/htmx/folder/music?ids={ids}", headers=HTMX)).status_code == 422


@mark.parametrize(
    "query,http_status",
    [
        ("UCVooVnzQxPSTXTMzSi1s6uw", 200),  # a channel id
        ("@JonnyGiger", 200),  # a handle
        ("https://www.youtube.com/@JonnyGiger/videos", 200),  # the address of a channel
        ("@UCAAAAAAAAAAAAAAAAAAAAAA", 404),  # an unknown handle
        ("https://youtu.be/AAAAAAAAAAA", 404),  # an unknown video
        ("jonny giger", 422),  # neither a handle, an id nor an address
    ],
)
async def test_api_resolve(client: AsyncClient, query: str, http_status: int) -> None:
    resp = await client.get("/api/resolve", params={"q": query})
    assert resp.status_code == http_status
    if http_status == 200:
        assert resp.json() == {"id": "UCVooVnzQxPSTXTMzSi1s6uw", "name": "Jonny Giger"}


async def test_watch(client: AsyncClient) -> None:
    resp = await client.get("/watch?v=XeJJahGQZkk&t=90")
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    (viewer,) = soup.select("section.yourss-viewer[data-viewer-video=XeJJahGQZkk]")
    assert viewer["data-start"] == "90"
    # The video is a card of its own, its channel a link to its page on Youtube
    (card,) = viewer.select(".yourss-video#yourss-video-XeJJahGQZkk")
    assert card["data-channel-id"] == CHANNEL and "FREESTYLE GOD" in card.get_text()
    (channel_link,) = card.select("a.yourss-video-channel")
    assert channel_link["href"] == f"https://www.youtube.com/channel/{CHANNEL}" and not channel_link.has_attr("hx-get")
    # Nothing is browsed here: a portable page holding only its channel, opened on it
    assert not soup.select("#yourss-content")
    (browse,) = viewer.select("a.yourss-viewer-browse")
    assert browse["href"] == f"/?f=Homepage&c={CHANNEL}#page=Jonny%20Giger;Homepage:{CHANNEL}"
    # No sidebar: the brand leads to my page, the commands of its channel are under it
    assert not soup.select("#yourss-sidebar") and soup.select(".yourss-topbar a.yourss-brand[href='/']")
    (add,) = viewer.select(".yourss-viewer-actions [data-action=viewer-add]")
    assert add["data-channel-id"] == CHANNEL
    assert soup.select("#yourss-viewer-add [data-viewer-folders]") and not soup.select("#yourss-page-menu")
    assert soup.title is not None and "FREESTYLE GOD" in soup.title.text


@mark.parametrize(
    "link, location",
    [
        ("https://youtu.be/XeJJahGQZkk?si=abc&t=1m30s", "/watch?v=XeJJahGQZkk&t=90"),
        ("https://www.youtube.com/watch?v=XeJJahGQZkk&list=PLx", "/watch?v=XeJJahGQZkk"),
        ("https://www.youtube.com/shorts/XeJJahGQZkk", "/watch?v=XeJJahGQZkk"),
        ("https://m.youtube.com/live/XeJJahGQZkk?feature=share", "/watch?v=XeJJahGQZkk"),
    ],
)
async def test_watch_redirects_a_link(client: AsyncClient, link: str, location: str) -> None:
    resp = await client.get("/watch", params={"v": link})
    assert resp.status_code == 303 and resp.headers["location"] == location


@mark.parametrize(
    "query, http_status, text",
    [
        ({"v": "https://example.org/watch?v=XeJJahGQZkk"}, 422, "This is not a video"),
        ({"v": "@JonnyGiger"}, 422, "This is not a video"),
        ({"v": "AAAAAAAAAAA"}, 404, "This video cannot be found"),
    ],
)
async def test_watch_refused(client: AsyncClient, query: dict[str, str], http_status: int, text: str) -> None:
    resp = await client.get("/watch", params=query)
    assert resp.status_code == http_status and text in resp.text


@mark.parametrize(
    "name, page",
    [
        ("Jonny Giger", "Jonny%20Giger"),
        ("A;B:C,D/E", "A%20B%20C%20D%20E"),
        ("x" * 40, "x" * 32),
        ("..", "Channel"),
        ("Cafe\u0301", "Caf%C3%A9"),
    ],
)
def test_channel_page_address(name: str, page: str) -> None:
    channel = ChannelDescription(channel_id=CHANNEL, name=name)
    assert channel_page_address(channel) == f"/?f=Homepage&c={CHANNEL}#page={page};Homepage:{CHANNEL}"


@mark.parametrize("query", [{}, {"v": "%s"}, {"v": " "}])
async def test_watch_help(client: AsyncClient, query: dict[str, str]) -> None:
    # No video, or a bookmark opened without its keyword: how to send links here
    resp = await client.get("/watch", params=query)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    assert soup.select("form.yourss-viewer-open[action='/watch'] input[name=v]")
    assert soup.select(".yourss-viewer-help a[data-bookmarklet]") and not soup.select("#yourss-sidebar")
    (keyword, shortcut) = soup.select("[data-watch-address]")
    assert keyword.text == "http://test/watch?v=%s" and shortcut.text == "http://test/watch?v="


async def test_watch_hosted_only(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    # No local page to add the channel to, the video is still shown
    monkeypatch.setattr(current_config, "hosted_only", True)
    resp = await client.get("/watch?v=XeJJahGQZkk")
    soup = BeautifulSoup(resp.text, features="html.parser")
    assert resp.status_code == 200 and soup.select("[data-viewer-video]")
    assert soup.select(".yourss-topbar [data-action=settings]")
    # The bookmarklet that opens a Youtube video here, on every instance
    assert soup.select("#yourss-settings a[data-bookmarklet][data-action=bookmarklet]")
    assert not soup.select(
        "[data-action=viewer-add], #yourss-viewer-add, .yourss-viewer-actions, a.yourss-brand[href='/']"
    )


async def test_user(client: AsyncClient) -> None:
    # Bob's password is foo, it protects the user and its folders
    for path in ("/u/bob", "/u/bob?f=Homepage"):
        resp = await client.get(path)
        assert resp.status_code == 401
        resp = await client.get(path, auth=BasicAuth("bob", "password"))
        assert resp.status_code == 401
        resp = await client.get(path, auth=BasicAuth("bob", "foo"))
        assert resp.status_code == 200

    # The user is the identity: the name typed in the browser prompt is not checked, only the password
    resp = await client.get("/u/bob", auth=BasicAuth("anyone", "foo"))
    assert resp.status_code == 200

    # Alice has no password
    resp = await client.get("/u/alice")
    assert resp.status_code == 200

    # Unknown user, unknown page, and the addresses of 0.82
    for path in ("/u/unknown", "/p/unknown", "/user/bob", "/htmx/folder/alice/fun"):
        resp = await client.get(path, headers=HTMX)
        assert resp.status_code == 404
    # An unknown user is a page, not a JSON detail
    for path in ("/u/unknown", "/u/unknown?f=fun"):
        resp = await client.get(path)
        assert resp.status_code == 404 and resp.headers["content-type"].startswith("text/html")
        assert "This user does not exist" in resp.text

    resp = await client.get("/u/alice?f=Cards")
    assert resp.status_code == 200


FOLDERS = ["Homepage", "Cards", "Podcast", "Music"]


async def test_user_without_folder(client: AsyncClient) -> None:
    resp = await client.get("/u/alice")
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")
    assert [str(folder["data-folder"]) for folder in soup.select("details.yourss-folder")] == FOLDERS
    # The row shows the name of the page, its address too
    assert [row.get_text(strip=True) for row in soup.select("details.yourss-folder > summary .yourss-label")] == FOLDERS
    # Every folder is closed and empty, the script picks the one to open: nothing was asked to Youtube
    assert soup.select("details.yourss-folder[open]") == []
    assert soup.select("details.yourss-folder li") == []
    assert soup.select("#yourss-content .yourss-video") == []
    (row,) = soup.select("details[data-folder=Cards] > summary")
    assert row["hx-get"] == "/u/alice?f=Cards" and row["hx-push-url"] == "/u/alice?f=Cards"
    # The sidebar steps through the folders, each row has its icon, closed and open
    steps = soup.select(".yourss-folder-steps [data-action=folder-step]")
    assert [str(button["data-step"]) for button in steps] == ["-1", "1"]
    for summary in soup.select("details.yourss-folder > summary"):
        icons = [str(use["href"]) for use in summary.select("svg.yourss-folder-icon > use")]
        assert icons == ["#i-folder", "#i-folder-open"]
    assert soup.select("symbol#i-folder") and soup.select("symbol#i-folder-open")


async def test_user_folder(client: AsyncClient) -> None:
    resp = await client.get("/u/alice?f=Homepage")
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")
    (title,) = soup.select("title")
    assert title.get_text() == "YouRSS - /u/alice"
    # The folder of the address is open with its entries, its Home is the content
    assert [str(folder["data-folder"]) for folder in soup.select("details.yourss-folder[open]")] == ["Homepage"]
    links = [str(a["hx-push-url"]) for a in soup.select("ul[data-folder-list=Homepage] a")]
    assert len(links) == 4
    assert all(
        link.startswith("/u/alice?f=Homepage&c=UC") or link.startswith("/u/alice?f=Homepage&p=PL") for link in links
    )
    assert soup.select("ul[data-folder-list=Cards] li") == []
    assert soup.select("#yourss-content [data-folder-page=Homepage] .yourss-video")
    # The channel link of a card keeps the folder
    cards = {str(a["hx-push-url"]) for a in soup.select(".yourss-video a.yourss-video-channel")}
    assert cards and all(link.startswith("/u/alice?f=Homepage&c=UC") for link in cards)

    # The title names the user only
    resp = await client.get("/u/alice?f=Cards")
    (title,) = BeautifulSoup(resp.text, "html.parser").select("title")
    assert title.get_text() == "YouRSS - /u/alice"

    for unknown in ("unknown", "a" * 33, "podcast/more", "<b>"):
        resp = await client.get("/u/alice", params={"f": unknown})
        assert resp.status_code == 404
        assert unknown not in resp.text
    # A page the user does not hold
    resp = await client.get("/u/bob?f=cards", auth=BasicAuth("bob", "foo"))
    assert resp.status_code == 404


async def test_user_folder_fragment(client: AsyncClient) -> None:
    # Same address, the header of htmx: the fragment. Its links name its folder, not the page the visitor comes from
    resp = await client.get("/u/alice?f=Homepage", headers=HTMX | {"HX-Current-URL": "http://test/u/alice?f=Podcast"})
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, "html.parser")
    assert soup.select("html") == []
    (title,) = soup.select("title")
    assert title.get_text() == "YouRSS - /u/alice"
    assert soup.select("[data-folder-page=Homepage] div.yourss-video")
    cards = {str(a["hx-push-url"]) for a in soup.select(".yourss-video a.yourss-video-channel")}
    assert cards and all(link.startswith("/u/alice?f=Homepage&c=UC") for link in cards)
    (entries,) = soup.select("ul#yourss-folder-list-Homepage")
    assert entries["hx-swap-oob"] == "true"
    links = [str(a["hx-push-url"]) for a in entries.select("a")]
    assert len(links) == 4
    assert all(
        link.startswith("/u/alice?f=Homepage&c=UC") or link.startswith("/u/alice?f=Homepage&p=PL") for link in links
    )
    (status,) = soup.select("div#yourss-fetch-status")
    assert status["hx-swap-oob"] == "true"


@mark.parametrize(
    "address,location",
    [
        ("/u/alice/", "/u/alice"),
        ("/u/alice/?f=Cards&listen", "/u/alice?f=Cards&listen"),
        ("/u/bob/", "/u/bob"),
        # No route without the slash either
        ("/u/alice/Cards/Music/", None),
        ("/u/%2F%2Fevil.tld/", None),
        ("/u//", None),
    ],
)
async def test_trailing_slash(client: AsyncClient, address: str, location: str | None) -> None:
    resp = await client.get(address)
    if location is None:
        assert resp.status_code == 404 and "This page does not exist" in resp.text
    else:
        assert resp.status_code == 307 and resp.headers["location"] == f"{client.base_url}{location}"


@mark.parametrize(
    "current, prefix",
    [
        ("http://test/u/alice?f=Music&c=UCx", "/u/alice?f=Music&"),
        ("http://test/?f=a%26b%20%22&p=PLx", "/?f=a%26b%20%22&"),
        ("http://test//evil.example?f=x", "/?f=x&"),
        ("http://test/", "/?"),
        ("http://test/watch?v=nope", "/watch?"),
    ],
)
def test_link_prefix_keeps_the_folder(current: str, prefix: str) -> None:
    headers = [(b"hx-current-url", current.encode())]
    assert link_prefix(Request({"type": "http", "headers": headers})) == prefix


@mark.parametrize(
    "path, http_status",
    [
        ("/u/alice?f=unknown", 404),
        ("/u/bob?f=cards", 401),  # bob is protected: the password first
        ("/u/unknown?f=fun", 404),
        ("/u/bob?f=Homepage", 401),  # the password of the user protects its fragments, before any 404
    ],
)
async def test_user_folder_fragment_refused(client: AsyncClient, path: str, http_status: int) -> None:
    resp = await client.get(path, headers=HTMX)
    assert resp.status_code == http_status


@mark.parametrize("path", ["/apple-touch-icon.png", "/apple-touch-icon-precomposed.png"])
async def test_apple_touch_icon_at_the_root(client: AsyncClient, path: str) -> None:
    # iOS probes these addresses when it cannot read the page, and the page links the icon without a version
    resp = await client.get(path)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.headers["cache-control"] == "public, max-age=3600"
    assert resp.content == (static_folder / "icons" / "apple-touch-icon.png").read_bytes()
    page = await client.get("/")
    assert '<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png" />' in page.text


@mark.parametrize(
    "path",
    [
        f"/{CHANNEL}<script>alert(1)</script>",
        f"/{CHANNEL}%22%20onload=%22alert(1)",  # an attribute injection
        f"/{CHANNEL}%0d%0aSet-Cookie:%20a=b",  # a header injection
    ],
)
async def test_page_address_is_strict(client: AsyncClient, path: str, monkeypatch: MonkeyPatch) -> None:
    async def never_called(*args: object, **kwargs: object) -> None:
        raise AssertionError("Youtube must not be asked anything for a refused address")

    monkeypatch.setattr(YoutubeApi, "get_channel", never_called)
    monkeypatch.setattr(YoutubeApi, "get_channel_rss", never_called)
    monkeypatch.setattr(YoutubeApi, "get_playlist_rss", never_called)

    resp = await client.get(path)
    assert resp.status_code in (404, 422)
    # Nothing of the address is echoed back
    assert "alert(1)" not in resp.text
    assert "set-cookie" not in resp.headers


@mark.parametrize(
    "name,http_status",
    [
        ("UCVooVnzQxPSTXTMzSi1s6uw", 200),  # a channel
        ("@CardMagicByJason", 200),  # a user
        ("foo", 422),  # an invalid name
    ],
)
async def test_htmx_channel(client: AsyncClient, name: str, http_status: int) -> None:
    resp = await client.get(f"/htmx/channel/{name}", headers=HTMX)
    assert resp.status_code == http_status


async def test_htmx_channel_reads_the_cache(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    scrapes: list[str] = []
    scrape = YoutubeApi.get_channel_page

    async def counted(self: YoutubeApi, name: str, tab: ChannelTab | None = None) -> ChannelPage:
        scrapes.append(name)
        return await scrape(self, name, tab)

    monkeypatch.setattr(YoutubeApi, "get_channel_page", counted)
    channel = "UCVooVnzQxPSTXTMzSi1s6uw"
    for _ in range(2):
        resp = await client.get(f"/htmx/channel/{channel}", headers=HTMX)
        assert resp.status_code == 200 and f"/htmx/videos/{channel}" in resp.text
    # Scraped at most once (another test may have cached it), never on the second visit
    assert len(scrapes) <= 1


async def test_htmx_channel_comes_with_its_recent_tab(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    channel = "UCVooVnzQxPSTXTMzSi1s6uw"
    resp = await client.get(f"/htmx/channel/{channel}", headers=HTMX)
    soup = BeautifulSoup(resp.text, features="html.parser")
    assert soup.select("#tab-content .yourss-video") and f"/htmx/rss/{channel}" not in str(
        soup.select_one("#tab-content")
    )
    # The Playlists tab, and a feed that fails, are left to their own request
    resp = await client.get(f"/htmx/channel/{channel}", params={"tab": "playlists"}, headers=HTMX)
    assert 'hx-get="/htmx/playlists/' in resp.text

    async def failing(self: YoutubeApi, channel_id: str, *, refresh: bool = False) -> None:
        raise RuntimeError("down")

    monkeypatch.setattr(YoutubeApi, "get_channel_rss", failing)
    for name in (channel, "@CardMagicByJason"):
        resp = await client.get(f"/htmx/channel/{name}", headers=HTMX)
        assert resp.status_code == 200 and 'hx-get="/htmx/rss/UC' in resp.text and "yourss-video" not in resp.text


async def test_htmx_channel_tabs(client: AsyncClient) -> None:
    # @JonnyGiger publishes videos and shorts but has no live stream tab
    channel = "UCVooVnzQxPSTXTMzSi1s6uw"

    resp = await client.get(f"/htmx/channel/{channel}", headers=HTMX)
    assert resp.status_code == 200
    assert f"/htmx/videos/{channel}" in resp.text
    assert f"/htmx/streams/{channel}" not in resp.text

    resp = await client.get(f"/htmx/videos/{channel}", headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    assert len(soup.find_all("div", id=re.compile(r"^yourss-video-"))) > 10
    # Each card links to the video on Youtube, and shares it with its title, by mail without the share sheet
    for card in soup.select(".yourss-video"):
        url = f"https://www.youtube.com/watch?v={card['data-video-id']}"
        title = card.select(".yourss-video-title")[0].get_text()
        assert card.select('a[title="Open on Youtube"]')[0]["href"] == url
        share = card.select('a[data-action="share"]')[0]
        assert (share["data-title"], share["data-url"]) == (title, url)
        mail = urlsplit(str(share["href"]))
        assert mail.scheme == "mailto"
        assert "/" not in mail.query
        assert parse_qs(mail.query) == {"subject": [title], "body": [f"{title}\n{url}"]}

    # Youtube serves the channel home for a missing tab: it must render as an empty tab
    resp = await client.get(f"/htmx/streams/{channel}", headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    assert len(soup.find_all("div", id=re.compile(r"^yourss-video-"))) == 0
    assert soup.find("div", class_="yourss-empty") is not None

    resp = await client.get(f"/htmx/posts/{channel}", headers=HTMX)
    assert resp.status_code == 422


async def test_share_can_be_turned_off(client: AsyncClient, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(current_config, "share_enabled", False)
    resp = await client.get("/htmx/videos/UCVooVnzQxPSTXTMzSi1s6uw", headers=HTMX)
    soup = BeautifulSoup(resp.text, features="html.parser")
    assert soup.select(".yourss-video")
    assert not soup.select('[data-action="share"]')


async def test_api_resolve_from_video(client: AsyncClient) -> None:
    channel = "UCVooVnzQxPSTXTMzSi1s6uw"
    feed = await YoutubeApi().get_channel_rss(channel)
    video_id = feed.entries[0].to_video().video_id

    resp = await client.get("/api/resolve", params={"q": f"https://www.youtube.com/watch?v={video_id}"})
    assert resp.status_code == 200
    assert resp.json()["id"] == channel


async def test_favicon(client: AsyncClient) -> None:
    resp = await client.get("/favicon.ico")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.content == (static_folder / "icons" / "favicon-32.png").read_bytes()


async def test_no_robots(client: AsyncClient) -> None:
    resp = await client.get("/robots.txt")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    assert resp.text == "User-agent: *\nDisallow: /\n"
    # A page linked elsewhere is not indexed either, the login form of a user included
    for path in ("/", "/?f=Homepage", "/u/bob"):
        resp = await client.get(path)
        assert BeautifulSoup(resp.text, "html.parser").select('meta[name=robots][content="noindex"]')


async def test_removed_routes(client: AsyncClient) -> None:
    # A channel is browsed inside a page, it has no page of its own; the proxy routes are gone
    for path in (
        "/c/UCVooVnzQxPSTXTMzSi1s6uw",
        "/channel/UCVooVnzQxPSTXTMzSi1s6uw",
        "/proxy/rss/UCVooVnzQxPSTXTMzSi1s6uw",
        "/proxy/avatar/@JonnyGiger",
    ):
        resp = await client.get(path)
        assert resp.status_code == 404


async def test_htmx_routes_only_answer_htmx(client: AsyncClient) -> None:
    # Without the header htmx sends, a fragment does not exist (crawlers, direct visits)
    resp = await client.get("/htmx/channel/UCVooVnzQxPSTXTMzSi1s6uw")
    assert resp.status_code == 404
    resp = await client.get("/htmx/rss/UCVooVnzQxPSTXTMzSi1s6uw", headers={"HX-Request": "false"})
    assert resp.status_code == 404


@mark.parametrize("query", [PLAYLIST_ID, f"https://www.youtube.com/playlist?list={PLAYLIST_ID}&si=abc"])
async def test_api_resolve_playlist(client: AsyncClient, query: str) -> None:
    resp = await client.get("/api/resolve", params={"q": query})
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["id"] == PLAYLIST_ID and payload["name"]

    resp = await client.get("/api/resolve", params={"q": "PL" + "A" * 32})
    assert resp.status_code == 404


async def test_htmx_playlist(client: AsyncClient) -> None:
    resp = await client.get(f"/htmx/playlist/{PLAYLIST_ID}", headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    # Youtube decides how many entries the feed of a playlist holds: only check there are some
    assert len(soup.find_all("div", class_="yourss-video")) > 0
    hero = soup.find("section", class_="yourss-hero")
    assert hero is not None and hero["data-channel-page"] == PLAYLIST_ID

    # The link to the channel of a video stays on the page the fragment is shown in
    headers = HTMX | {"HX-Current-URL": f"http://test/u/bob?p={PLAYLIST_ID}"}
    resp = await client.get(f"/htmx/playlist/{PLAYLIST_ID}", headers=headers)
    soup = BeautifulSoup(resp.text, features="html.parser")
    links = [str(a["href"]) for a in soup.find_all("a", class_="yourss-video-channel")]
    assert links and all(link.startswith("/u/bob?c=UC") for link in links)

    resp = await client.get("/htmx/playlist/UCVooVnzQxPSTXTMzSi1s6uw", headers=HTMX)
    assert resp.status_code == 422


async def test_htmx_playlist_tabs(client: AsyncClient) -> None:
    playlist = sample_playlist()
    resp = await client.get(f"/htmx/playlist/{playlist}", headers=HTMX)
    soup = BeautifulSoup(resp.text, features="html.parser")
    # Two tabs, Recent open with the videos of the feed already in place
    tabs = soup.select(".yourss-tabs .yourss-tab")
    assert [(tab.get_text(strip=True), str(tab["hx-get"])) for tab in tabs] == [
        ("Recent", f"/htmx/playlist/{playlist}/recent"),
        ("All", f"/htmx/playlist/{playlist}/all"),
    ]
    recent = [str(div["data-video-id"]) for div in soup.select("#tab-content .yourss-video")]
    assert recent

    resp = await client.get(f"/htmx/playlist/{playlist}/recent", headers=HTMX)
    soup = BeautifulSoup(resp.text, features="html.parser")
    assert [str(div["data-video-id"]) for div in soup.select(".yourss-video")] == recent

    # All: the whole list, longer than the feed, each video with its channel
    resp = await client.get(f"/htmx/playlist/{playlist}/all", headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    videos = soup.select(".yourss-video")
    assert len(videos) > len(recent) and set(recent) <= {str(div["data-video-id"]) for div in videos}
    assert all(div.has_attr("data-channel-id") for div in videos)
    # Under a hundred videos, nothing more to load
    assert not soup.select(".yourss-video[hx-get]")


async def test_htmx_playlist_next_page(client: AsyncClient) -> None:
    page = await YoutubeApi().get_playlist_videos("UUVooVnzQxPSTXTMzSi1s6uw")
    url = next_page_url(page.continuation, "playlist")
    assert url is not None and "kind=playlist" in url
    resp = await client.get(url, headers=HTMX)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    ids = {str(div["data-video-id"]) for div in soup.select(".yourss-video")}
    assert ids and not ids & {video.video_id for video in page.videos}


async def test_avatar_redirects_to_youtube(client: AsyncClient) -> None:
    resp = await client.get(f"/avatar/{CHANNEL}")
    assert resp.status_code == 307
    assert "googleusercontent.com" in resp.headers["Location"]
    # As long as the server keeps the metadata of the channel (YOURSS_CACHE_METADATA_TTL)
    max_age = int(current_config.cache_metadata_ttl.total_seconds())
    assert resp.headers["Cache-Control"] == f"public, max-age={max_age}"


async def test_avatar_falls_back_on_the_initial(client: AsyncClient) -> None:
    resp = await client.get("/avatar/UCAAAAAAAAAAAAAAAAAAAAAA", params={"n": "j"})
    assert resp.status_code == 200
    assert resp.headers["Content-Type"].startswith("image/svg+xml")
    assert resp.headers["Cache-Control"] == "public, max-age=3600"
    assert ">J</text>" in resp.text

    resp = await client.get("/avatar/UCAAAAAAAAAAAAAAAAAAAAAA", params={"n": "<b>"})
    assert resp.status_code == 422
    resp = await client.get("/avatar/foo")
    assert resp.status_code == 422


async def test_pages_are_compressed_on_request(client: AsyncClient) -> None:
    resp = await client.get("/u/alice?f=Homepage", headers={"Accept-Encoding": "gzip", "HX-Request": "true"})
    assert resp.status_code == 200 and resp.headers["content-encoding"] == "gzip"
    assert int(resp.headers["content-length"]) < len(resp.content) / 5  # the body is decompressed by the client
    plain = await client.get("/u/alice?f=Homepage", headers={"Accept-Encoding": "identity"})
    assert plain.status_code == 200 and "content-encoding" not in plain.headers


async def test_htmx_channel_playlists_tab(client: AsyncClient) -> None:
    resp = await client.get("/htmx/channel/UCVooVnzQxPSTXTMzSi1s6uw", headers=HTMX)
    soup = BeautifulSoup(resp.text, features="html.parser")
    tabs = {tab.get_text(strip=True): tab for tab in soup.select(".yourss-tabs .yourss-tab")}
    # Shown when the channel has one
    assert tabs["Playlists"]["hx-get"] == "/htmx/playlists/UCVooVnzQxPSTXTMzSi1s6uw"

    # MIT OpenCourseWare: hundreds of playlists and courses, 30 per page
    headers = HTMX | {"HX-Current-URL": "http://test/u/alice?f=Music"}
    resp = await client.get("/htmx/playlists/UCEBb1b_L6zDS3xTUrIALZOw", headers=headers)
    assert resp.status_code == 200
    soup = BeautifulSoup(resp.text, features="html.parser")
    cards = soup.select(".yourss-card")
    assert cards and not soup.select(".yourss-video")
    # A card opens the playlist under its channel, at the address naming both
    mit = "UCEBb1b_L6zDS3xTUrIALZOw"
    playlist = str(cards[0]["data-playlist-id"])
    (link,) = cards[0].select("a.yourss-media")
    assert link["hx-get"] == f"/htmx/playlist/{playlist}?tab=all&channel={mit}"
    assert link["hx-push-url"] == link["href"] == f"/u/alice?f=Music&c={mit}&p={playlist}"
    assert cards[-1].has_attr("hx-get") and f"owner={mit}" in str(cards[-1]["hx-get"])

    resp = await client.get(str(cards[-1]["hx-get"]), headers=headers)
    soup = BeautifulSoup(resp.text, features="html.parser")
    more = {str(card["data-playlist-id"]) for card in soup.select(".yourss-card")}
    assert more and not more & {str(card["data-playlist-id"]) for card in cards}
    # The next cards still open their playlist under the channel
    assert all(f"&channel={mit}" in str(a["hx-get"]) for a in soup.select(".yourss-card a.yourss-media"))

    # The header of the channel stays, the name of the playlist and a way back replace the tabs
    resp = await client.get(f"/htmx/playlist/{playlist}?tab=all&channel={mit}", headers=headers)
    soup = BeautifulSoup(resp.text, features="html.parser")
    hero = soup.select_one(".yourss-hero")
    assert hero is not None and hero["data-channel-page"] == mit
    assert not soup.select(".yourss-tabs")
    (crumb,) = soup.select(".yourss-crumb")
    assert crumb["data-channel-playlist"] == playlist and crumb.select_one(".yourss-crumb-title")
    (back,) = crumb.select("a.yourss-crumb-back")
    assert back["hx-get"] == f"/htmx/channel/{mit}?tab=playlists"
    assert back["hx-push-url"] == back["href"] == f"/u/alice?f=Music&c={mit}"
    (content,) = soup.select("#tab-content")
    assert content["hx-get"] == f"/htmx/playlist/{playlist}/all"

    # Back: the channel opens on its Playlists tab
    resp = await client.get(f"/htmx/channel/{mit}?tab=playlists", headers=headers)
    soup = BeautifulSoup(resp.text, features="html.parser")
    (active,) = soup.select(".yourss-tab.active")
    assert active.get_text(strip=True) == "Playlists"
    (content,) = soup.select("#tab-content")
    assert content["hx-get"] == f"/htmx/playlists/{mit}"

    # Out of a channel (a playlist of the sidebar), the playlist opens on its own tabs
    resp = await client.get(f"/htmx/playlist/{playlist}?tab=all", headers=HTMX)
    soup = BeautifulSoup(resp.text, features="html.parser")
    (active,) = soup.select(".yourss-tab.active")
    assert active.get_text(strip=True) == "All"
    (content,) = soup.select("#tab-content")
    assert content["hx-get"] == f"/htmx/playlist/{playlist}/all" and not content.select(".yourss-video")
    resp = await client.get(f"/htmx/playlist/{playlist}/all", headers=HTMX)
    assert BeautifulSoup(resp.text, features="html.parser").select(".yourss-video")


async def test_htmx_playlists_tab_without_playlists(client: AsyncClient) -> None:
    resp = await client.get("/htmx/playlists/UCVooVnzQxPSTXTMzSi1s6uw", headers=HTMX)
    soup = BeautifulSoup(resp.text, features="html.parser")
    # A dozen playlists, nothing more to load
    assert soup.select(".yourss-card") and not soup.select(".yourss-card[hx-get]")
