from pytest import mark

from yourss.routers.schema import parse_subscriptions
from yourss.youtube import parse_channel_reference, parse_playlist_reference, parse_video_reference
from yourss.youtube.utils import is_video_id, link_start, parse_start

CHANNEL_ID = "UCVooVnzQxPSTXTMzSi1s6uw"


@mark.parametrize(
    "text,expected",
    [
        (CHANNEL_ID, CHANNEL_ID),
        ("  @JonnyGiger ", "@JonnyGiger"),
        ("@some.name-1", "@some.name-1"),
        ("https://www.youtube.com/@JonnyGiger", "@JonnyGiger"),
        ("youtube.com/@JonnyGiger/videos?view=0", "@JonnyGiger"),
        (f"https://m.youtube.com/channel/{CHANNEL_ID}/featured", CHANNEL_ID),
        ("https://www.youtube.com/@%E3%83%86%E3%82%B9%E3%83%88", "@テスト"),
        ("https://www.youtube.com/watch?v=q5IMA244HXw", None),
        ("https://example.org/@JonnyGiger", None),
        ("jonny giger", None),
        ("", None),
    ],
)
def test_parse_channel_reference(text: str, expected: str | None) -> None:
    assert parse_channel_reference(text) == expected


@mark.parametrize(
    "text,expected",
    [
        ("https://www.youtube.com/watch?v=q5IMA244HXw", "q5IMA244HXw"),
        ("youtube.com/watch?list=PLx&v=q5IMA244HXw&t=12s", "q5IMA244HXw"),
        ("https://youtu.be/q5IMA244HXw?si=abc", "q5IMA244HXw"),
        ("https://www.youtube.com/shorts/q5IMA244HXw", "q5IMA244HXw"),
        ("https://m.youtube.com/live/q5IMA244HXw", "q5IMA244HXw"),
        ("https://www.youtube.com/embed/q5IMA244HXw", "q5IMA244HXw"),
        ("https://example.org/watch?v=q5IMA244HXw", None),
        ("https://www.youtube.com/watch?v=short", None),
        ("q5IMA244HXw", None),
        ("https://www.youtube.com/@JonnyGiger", None),
    ],
)
def test_parse_video_reference(text: str, expected: str | None) -> None:
    assert parse_video_reference(text) == expected


PLAYLIST_ID = "PLw-vK1_d04zZCal3yMX_T23h5nDJ2toTk"


@mark.parametrize(
    "text,expected",
    [
        (PLAYLIST_ID, PLAYLIST_ID),
        (f"https://www.youtube.com/playlist?list={PLAYLIST_ID}", PLAYLIST_ID),
        (f"youtube.com/playlist?si=abc&list={PLAYLIST_ID}&feature=shared", PLAYLIST_ID),
        # The address of a video played from a playlist names the video, not the playlist
        (f"https://www.youtube.com/watch?v=q5IMA244HXw&list={PLAYLIST_ID}", None),
        (f"https://example.org/playlist?list={PLAYLIST_ID}", None),
        ("PLshort", None),
        ("UCVooVnzQxPSTXTMzSi1s6uw", None),
    ],
)
def test_parse_playlist_reference(text: str, expected: str | None) -> None:
    assert parse_playlist_reference(text) == expected


def test_parse_subscriptions() -> None:
    first, second = "UCVooVnzQxPSTXTMzSi1s6uw", "UCQsmxaMzYr76Yd1iqMEq8TA"
    assert parse_subscriptions(f"{second},{first},{second}") == [second, first]
    assert parse_subscriptions("") == []
    for text in (",", f"{first},", "@JonnyGiger", f"{first},{second}" * 1000):
        assert parse_subscriptions(text) is None


@mark.parametrize(
    "text,expected",
    [
        ("90", 90),
        ("90s", 90),
        ("1m30s", 90),
        ("1m30", 90),
        ("1h2m3s", 3723),
        ("2m", 120),
        ("", None),
        (None, None),
        ("s", None),
        ("-5", None),
        ("1:30", None),
    ],
)
def test_parse_start(text: str | None, expected: int | None) -> None:
    assert parse_start(text) == expected


@mark.parametrize(
    "link,expected",
    [
        ("https://youtu.be/XeJJahGQZkk?t=42", 42),
        ("https://www.youtube.com/watch?v=XeJJahGQZkk&t=1m2s&list=PLx", 62),
        ("https://www.youtube.com/watch?v=XeJJahGQZkk", None),
        ("youtu.be/XeJJahGQZkk?t=oops", None),
    ],
)
def test_link_start(link: str, expected: int | None) -> None:
    assert link_start(link) == expected


def test_is_video_id() -> None:
    assert is_video_id("XeJJahGQZkk") and is_video_id("a-b_c-d_e-f")
    for text in ("XeJJahGQZk", "XeJJahGQZkkk", "XeJJahGQZk!", "https://youtu.be/XeJJahGQZkk", "XeJJahGQZké"):
        assert not is_video_id(text)
