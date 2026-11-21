import json
import re
from typing import Any

from pytest import MonkeyPatch, raises

from yourss.youtube import Continuation, ScrapingError
from yourss.youtube.scraping import parse_channel_page, parse_continuation
from yourss.youtube.scraping.extract import (
    extract_client_version,
    extract_initial_data,
    extract_json,
)
from yourss.youtube.scraping.items import parse_videos

CHANNEL_ID = "UCVooVnzQxPSTXTMzSi1s6uw"


def _tab(name: str, selected: bool = False) -> dict[str, Any]:
    url = f"/channel/{CHANNEL_ID}/{name}"
    return {
        "tabRenderer": {
            "selected": selected,
            "endpoint": {"commandMetadata": {"webCommandMetadata": {"url": url}}},
        }
    }


def _lockup(video_id: str) -> dict[str, Any]:
    return {
        "lockupViewModel": {
            "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
            "contentId": video_id,
            "metadata": {"lockupMetadataViewModel": {"title": {"content": f"Title {video_id}"}}},
        }
    }


def _page(data: dict[str, Any], version: str | None = "2.20260101.00.00") -> str:
    config = f'<script>ytcfg.set({{"INNERTUBE_CLIENT_VERSION":"{version}"}});</script>' if version else ""
    return f"<html><head>{config}<script>var ytInitialData = {json.dumps(data)};</script></head><body>}};</body></html>"


def _channel_data(*tabs: dict[str, Any], contents: list[Any] | None = None) -> dict[str, Any]:
    return {
        "metadata": {
            "channelMetadataRenderer": {
                "title": "Jonny Giger",
                "externalId": CHANNEL_ID,
                "channelUrl": f"https://www.youtube.com/channel/{CHANNEL_ID}",
                "vanityChannelUrl": "http://www.youtube.com/@JonnyGiger",
                "avatar": {"thumbnails": [{"url": "https://yt3.googleusercontent.com/abc=s900-c-k-c0x00ffffff-no-rj"}]},
            }
        },
        "contents": {"tabs": list(tabs), "items": contents or []},
    }


def test_extract_json() -> None:
    pattern = re.compile(r"marker = (?={)")
    html = 'before marker = {"a": {"b": "};"}, "c": [1, 2]}; after'
    assert extract_json(html, pattern) == {"a": {"b": "};"}, "c": [1, 2]}
    assert extract_json(html, re.compile(r"missing = (?={)")) is None
    assert extract_json("marker = {broken", pattern) is None
    # An unreadable occurrence does not hide a readable one
    assert extract_json('marker = {broken; marker = {"ok": 1}', pattern) == {"ok": 1}


def test_extract_initial_data_variants() -> None:
    assert extract_initial_data('<script>var ytInitialData = {"a": 1};</script>') == {"a": 1}
    assert extract_initial_data('<script>window["ytInitialData"] = {"a": 2};</script>') == {"a": 2}
    json_element = (
        '<script id="yt-initial-data" type="application/json" nonce="x">{"a": 3}</script>'
        "<script>window['ytInitialData'] = JSON.parse(ytDataEl.textContent);</script>"
    )
    assert extract_initial_data(json_element) == {"a": 3}
    with raises(ScrapingError, match=r"JSON\.parse"):
        extract_initial_data("<script>var ytInitialData = JSON.parse('...');</script>")


def test_extract_client_version() -> None:
    assert extract_client_version(_page({})) == "2.20260101.00.00"
    assert extract_client_version("<html></html>") is None


def test_channel_page_metadata_and_tabs() -> None:
    page = parse_channel_page(
        _page(
            _channel_data(
                _tab("featured"),
                _tab("videos", selected=True),
                _tab("shorts"),
                _tab("playlists"),
            )
        )
    )
    assert page.channel.channel_id == CHANNEL_ID
    assert page.channel.name == "Jonny Giger"
    assert page.channel.home == f"https://www.youtube.com/channel/{CHANNEL_ID}"
    assert page.channel.handle == "@JonnyGiger"
    # The advertised avatar is resized to what the UI needs
    assert page.channel.avatar == "https://yt3.googleusercontent.com/abc=s176-c-k-c0x00ffffff-no-rj"
    assert page.channel.tabs == ("videos", "shorts", "playlists")
    assert page.selected_tab == "videos"


def test_channel_without_handle() -> None:
    # A channel without a handle advertises its /channel/ address as vanity address
    data = _channel_data(_tab("videos", selected=True))
    data["metadata"]["channelMetadataRenderer"]["vanityChannelUrl"] = f"http://www.youtube.com/channel/{CHANNEL_ID}"
    assert parse_channel_page(_page(data)).channel.handle == ""
    del data["metadata"]["channelMetadataRenderer"]["vanityChannelUrl"]
    assert parse_channel_page(_page(data)).channel.handle == ""


def test_channel_page_missing_tab_falls_back_to_home() -> None:
    page = parse_channel_page(_page(_channel_data(_tab("featured", selected=True), _tab("videos"))))
    assert page.channel.tabs == ("videos",)
    assert page.selected_tab is None


def test_channel_page_videos_and_continuation() -> None:
    contents = [
        _lockup("aaaaaaaaaaa"),
        _lockup("bbbbbbbbbbb"),
        {"continuationCommand": {"token": "TOKEN"}},
    ]
    page = parse_channel_page(_page(_channel_data(_tab("videos", selected=True), contents=contents)))
    videos = page.videos()
    assert [v.video_id for v in videos.videos] == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
    assert videos.videos[0].thumbnail == "https://i.ytimg.com/vi/aaaaaaaaaaa/mqdefault.jpg"
    assert videos.continuation == Continuation(token="TOKEN", client_version="2.20260101.00.00")  # noqa: S106  # a continuation token is not a secret


def test_channel_page_without_client_version_cannot_continue() -> None:
    contents = [_lockup("aaaaaaaaaaa"), {"continuationCommand": {"token": "TOKEN"}}]
    page = parse_channel_page(
        _page(
            _channel_data(_tab("videos", selected=True), contents=contents),
            version=None,
        )
    )
    assert page.videos().continuation is None


def test_channel_page_breakage_is_detected() -> None:
    with raises(ScrapingError):
        parse_channel_page("<html>no data</html>")
    with raises(ScrapingError):
        parse_channel_page(_page({"metadata": {"somethingElse": {}}}))


def test_parse_continuation() -> None:
    previous = Continuation(token="TOKEN", client_version="2.20260101.00.00")  # noqa: S106  # a continuation token is not a secret
    payload = {"items": [_lockup("ccccccccccc"), {"continuationCommand": {"token": "NEXT"}}]}
    page = parse_continuation(payload, previous)
    assert [v.video_id for v in page.videos] == ["ccccccccccc"]
    assert page.continuation == Continuation(token="NEXT", client_version="2.20260101.00.00")  # noqa: S106  # a continuation token is not a secret
    assert parse_continuation({"items": [_lockup("ddddddddddd")]}, previous).continuation is None


async def test_channel_page_is_retried_once(monkeypatch: MonkeyPatch) -> None:
    from yourss.youtube import YoutubeApi

    good = _page(_channel_data(_tab("videos", selected=True)))
    pages = ["<html>another layout: ytInitialData = JSON.parse('…')</html>", good]
    api = YoutubeApi()

    async def fake_get_page(url: str) -> str:
        return pages.pop(0)

    monkeypatch.setattr(api, "_get_page", fake_get_page)
    page = await api.get_channel_page(CHANNEL_ID, "videos")
    assert page.selected_tab == "videos"
    assert pages == []

    # Two unreadable pages in a row are a real breakage
    pages.extend(["<html>nothing</html>", "<html>nothing</html>"])
    with raises(ScrapingError):
        await api.get_channel_page(CHANNEL_ID)


def test_video_duration() -> None:
    def badged(video_id: str, *texts: str) -> dict[str, Any]:
        out = _lockup(video_id)
        badges = [{"thumbnailBadgeViewModel": {"text": text}} for text in texts]
        out["lockupViewModel"]["contentImage"] = {"thumbnailViewModel": {"overlays": badges}}
        return out

    payload = {"items": [badged("aaaaaaaaaaa", "11:46"), badged("bbbbbbbbbbb", "LIVE"), _lockup("ccccccccccc")]}
    payload["items"].append(badged("ddddddddddd", "LIVE", "1:02:03"))
    assert [v.duration_text for v in parse_videos(payload)] == ["11:46", None, None, "1:02:03"]
    # The legacy layout gives it as a text of its own
    legacy = {"videoRenderer": {"videoId": "eeeeeeeeeee", "lengthText": {"simpleText": "4:05"}}}
    assert [v.duration_text for v in parse_videos({"items": [legacy]})] == ["4:05"]
