import io
import re
import time
from email.utils import formatdate
from types import SimpleNamespace

import pytest
import requests

import app as web
import core

RSS = f"""<rss version="2.0"><channel><title>Test Cricket</title>
<item><title>India win &amp; celebrate</title><link>https://example.com/1</link>
<description>&lt;b&gt;Great&lt;/b&gt; chase</description><pubDate>{formatdate()}</pubDate></item>
<item><title>Old story</title><link>https://example.com/2</link>
<pubDate>{formatdate(time.time() - 5 * 86400)}</pubDate></item>
<item><title>Bad link</title><link>javascript:alert(1)</link></item>
</channel></rss>""".encode()


@pytest.fixture(autouse=True)
def fb(tmp_path, monkeypatch):
    """Temporary data, and fake feed and Facebook servers."""
    monkeypatch.setattr(core, "DB_FILE", tmp_path / "t.db")
    monkeypatch.setattr(core, "PHOTO_DIR", tmp_path / "photos")
    monkeypatch.setattr(core, "ENV_FILE", tmp_path / ".env")
    for k, v in dict(FB_PAGE_ID="99", FB_PAGE_TOKEN="SECRET", FEEDS="https://feed.test/rss").items():
        monkeypatch.setenv(k, v)
    state = SimpleNamespace(calls=[], files=[], ok=True, body={"id": "99_1"}, exc=None)

    def fake(method, url, **kw):
        state.calls.append((method, url, kw.get("data")))
        state.files.append(kw.get("files"))
        if state.exc:
            raise state.exc
        return SimpleNamespace(ok=state.ok, status_code=200 if state.ok else 400,
                               json=lambda: state.body)
    monkeypatch.setattr(requests, "request", fake)
    monkeypatch.setattr(requests, "get", lambda *a, **k: SimpleNamespace(
        content=RSS, raise_for_status=lambda: None))
    return state


def test_fetch_cleans_and_dedupes():
    assert core.fetch_news() == (2, [])
    assert core.fetch_news() == (0, [])
    assert core.listing("draft")[0]["message"] == (
        "India win & celebrate.\n\n- Great chase\n\n(Test Cricket).")


def test_publish_once_only(fb):
    pid = core.create("Hello", "https://example.com/x")
    assert core.publish(pid) == "99_1"
    method, url, data = fb.calls[0]
    assert (method, url) == ("POST", "https://graph.facebook.com/v26.0/99/feed")
    assert data == {"message": "Hello", "link": "https://example.com/x", "access_token": "SECRET"}
    with pytest.raises(core.PostError):
        core.publish(pid)
    assert len(fb.calls) == 1


def test_schedule_window(fb):
    pid = core.create("Later")
    for bad in (60, 31 * 86400):
        with pytest.raises(core.PostError):
            core.publish(pid, int(time.time()) + bad)
    assert not fb.calls
    core.publish(pid, int(time.time()) + 3600)
    assert fb.calls[0][2]["published"] == "false"
    assert core.listing("scheduled")


def test_rejection_can_be_retried(fb):
    pid = core.create("Hi")
    fb.ok, fb.body = False, {"error": {"message": "Expired", "code": 190}}
    with pytest.raises(core.PostError, match="Expired"):
        core.publish(pid)
    fb.ok, fb.body = True, {"id": "99_2"}
    assert core.publish(pid) == "99_2"


def test_timeout_is_never_resent(fb):
    pid = core.create("Hi")
    fb.exc = requests.Timeout("x")
    with pytest.raises(core.PostError, match="may or may not"):
        core.publish(pid)
    with pytest.raises(core.PostError, match="already"):
        core.publish(pid)
    assert len(fb.calls) == 1


def test_auto_skips_old_news(fb):
    assert core.auto(limit=5) == (1, [])
    posts = [c for c in fb.calls if c[0] == "POST"]
    assert len(posts) == 1 and "India win" in posts[0][2]["message"]


def test_save_env_keeps_other_settings(monkeypatch):
    core.save_env(FB_PAGE_ID="1", FB_PAGE_TOKEN="a")
    core.save_env(FB_PAGE_ID="2", FB_PAGE_TOKEN="b")
    text = core.ENV_FILE.read_text()
    assert text.count("FB_PAGE_ID=") == 1 and "FEEDS=" in text
    monkeypatch.delenv("FB_PAGE_ID")
    assert core.config()["page_id"] == "2"


def test_photo_post(fb):
    c = web.app.test_client()
    csrf = re.search(r'name="csrf" value="(\w+)"', c.get("/").text)[1]
    png = b"\x89PNG\r\n\x1a\nrest"
    c.post("/new", data={"csrf": csrf, "message": "Kohli No.1", "link": "https://example.com/k",
                         "photo": (io.BytesIO(png), "k.png")})
    post = core.listing("draft")[0]
    assert c.get(f"/photos/{post['photo']}").data == png
    fb.body = {"id": "5", "post_id": "99_5"}
    assert core.publish(post["id"]) == "99_5"
    assert fb.calls[0][1].endswith("/99/photos") and "link" not in fb.calls[0][2]
    assert fb.files[0]["source"][1] == png


def test_photo_rules():
    pid = core.create("Hi")
    with pytest.raises(core.PostError, match="JPG or PNG"):
        core.set_photo(pid, b"<svg>")
    core.set_photo(pid, b"\xff\xd8\xffx")
    core.set_photo(pid, None)
    assert core.listing("draft")[0]["photo"] is None and not list(core.PHOTO_DIR.iterdir())


def test_restores_sent_posts_after_disk_wipe(fb):
    fb.body = {"data": [{"id": "99_7", "created_time": 1700000000,
                         "message": "India win & celebrate.\n\nMy own words"},
                        {"id": "99_8", "created_time": 1700000001, "message": "Edited headline",
                         "attachments": {"data": [{"unshimmed_url": "https://example.com/2"}]}}]}
    assert core.fetch_news() == (0, [])  # both stories were already sent
    core.fetch_news()
    assert len(core.listing("posted", "scheduled")) == 2


def test_schedule_uses_browser_time(fb):
    pid, when = core.create("Later"), int(time.time()) + 7200
    c = web.app.test_client()
    csrf = re.search(r'name="csrf" value="(\w+)"', c.get("/").text)[1]
    c.post(f"/post/{pid}", data={"csrf": csrf, "message": "Later", "action": "schedule",
                                 "when_ts": str(when)})
    assert fb.calls[0][2]["scheduled_publish_time"] == when


def test_login_required_online(monkeypatch):
    monkeypatch.setattr(web, "ONLINE", True)
    monkeypatch.setattr(web, "PASSWORD", "a-long-password")
    web.failed_logins.clear()
    c = web.app.test_client()
    for path in ("/", "/connect", "/photos/x.jpg"):
        assert c.get(path).location == "/login"
    csrf = re.search(r'name="csrf" value="(\w+)"', c.get("/login").text)[1]
    assert c.post("/fetch", data={"csrf": csrf}).location == "/login"
    assert "Wrong password" in c.post("/login", data={"csrf": csrf, "password": "no"}).text
    assert c.post("/login", data={"csrf": csrf, "password": "a-long-password"}).location == "/"
    assert c.get("/").status_code == 200
    c = web.app.test_client()
    csrf = re.search(r'name="csrf" value="(\w+)"', c.get("/login").text)[1]
    for _ in range(10):
        c.post("/login", data={"csrf": csrf, "password": "no"})
    assert "Too many" in c.post("/login", data={"csrf": csrf, "password": "a-long-password"}).text


def test_connect_page(monkeypatch):
    replies = iter([{"access_token": "LONG"},
                    {"data": [{"id": "7", "name": "My Page", "access_token": "PAGETOKEN"}]}])
    monkeypatch.setattr(core, "graph", lambda *a, **k: next(replies))
    c = web.app.test_client()
    csrf = re.search(r'name="csrf" value="(\w+)"', c.get("/connect").text)[1]
    page = c.post("/connect", data={"csrf": csrf, "app_id": "1", "secret": "s", "token": "t"})
    assert "PAGETOKEN" in page.text and page.headers["Cache-Control"] == "no-store"


def test_dashboard(fb):
    c = web.app.test_client()
    assert c.post("/fetch").status_code == 400  # no form token
    csrf = re.search(r'name="csrf" value="(\w+)"', c.get("/").text)[1]
    c.post("/new", data={"csrf": csrf, "message": "<script>x</script>"})
    page = c.get("/").text
    assert "&lt;script&gt;" in page and "<script>" not in page
    pid = core.listing("draft")[0]["id"]
    c.post(f"/post/{pid}", data={"csrf": csrf, "message": "Edited", "action": "publish"})
    assert fb.calls[0][2]["message"] == "Edited"
    assert "View on Facebook" in c.get("/").text
