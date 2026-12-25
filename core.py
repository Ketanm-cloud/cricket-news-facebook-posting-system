"""Fetch cricket news, keep drafts in SQLite, publish to a Facebook Page."""
import calendar
import html
import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import feedparser
import requests

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
DB_FILE = ROOT / "news.db"
PHOTO_DIR = ROOT / "photos"
MAX_PHOTO = 4 * 1024 * 1024
DEFAULT_FEEDS = ("https://feeds.bbci.co.uk/sport/cricket/rss.xml,"
                 "https://www.espncricinfo.com/rss/content/story/feeds/0.xml")
MIN_AHEAD, MAX_AHEAD = 10 * 60, 30 * 86400  # Facebook's scheduling window


class PostError(Exception):
    """A problem to show to the user."""


def config():
    values = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()

    def get(key, default=""):
        return os.environ.get(key) or values.get(key) or default

    return {
        "page_id": get("FB_PAGE_ID"),
        "token": get("FB_PAGE_TOKEN"),
        "version": get("FB_API_VERSION", "v26.0"),
        "feeds": [u.strip() for u in get("FEEDS", DEFAULT_FEEDS).split(",") if u.strip()],
        "hashtags": get("HASHTAGS"),
    }


@contextmanager
def db():
    con = sqlite3.connect(DB_FILE, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS posts(
            id INTEGER PRIMARY KEY, link TEXT UNIQUE, source TEXT, message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft', news_time INTEGER NOT NULL,
            scheduled_for INTEGER, fb_id TEXT, error TEXT, photo TEXT)""")
        yield con
        con.commit()
    finally:
        con.close()


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def draft_text(title, summary, source, hashtags=""):
    """Headline, one '- detail' line, then the source in brackets."""
    end = "" if title.endswith((".", "!", "?")) else "."
    detail = f"- {summary[:300]}" if summary and summary != title else ""
    return "\n\n".join(p for p in (f"{title}{end}", detail, f"({source}).", hashtags) if p)


def sync_page():
    """Copy recent Page posts into the Sent list.

    Free hosting wipes the disk, so Facebook is the lasting record of what was sent.
    """
    cfg = config()
    if not (cfg["page_id"] and cfg["token"]):
        return
    found = []
    for edge, status, extra in (("feed", "posted", "created_time"),
                                ("scheduled_posts", "scheduled", "scheduled_publish_time")):
        rows = graph("GET", f"{cfg['page_id']}/{edge}", limit=50, date_format="U",
                     fields=f"id,message,attachments{{unshimmed_url}},{extra}",
                     access_token=cfg["token"]).get("data", [])
        found += [(row, status, int(row.get(extra) or 0)) for row in rows if row.get("message")]
    with db() as con:
        for row, status, when in found:
            known = con.execute("SELECT 1 FROM posts WHERE fb_id=? OR (message=? AND status IN "
                                "('posted','scheduled'))", (row["id"], row["message"])).fetchone()
            if known:
                continue
            attached = (row.get("attachments") or {}).get("data") or [{}]
            con.execute("INSERT OR IGNORE INTO posts(link, source, message, status, news_time, "
                        "scheduled_for, fb_id) VALUES(?,?,?,?,?,?,?)",
                        (attached[0].get("unshimmed_url"), "Your Page", row["message"], status,
                         when, when if status == "scheduled" else None, row["id"]))


def fetch_news():
    """Add unseen stories as drafts. Returns (number added, list of errors)."""
    cfg, added, errors = config(), 0, []
    try:
        sync_page()
    except PostError as e:
        errors.append(f"Couldn't read your Page's earlier posts. {e}")
    except requests.RequestException:
        errors.append("Couldn't reach Facebook to read your Page's earlier posts.")
    with db() as con:
        used = {r["message"].split("\n")[0] for r in con.execute(
            "SELECT message FROM posts WHERE status IN ('posted','scheduled')")}
    for url in cfg["feeds"]:
        try:
            reply = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (RSS reader)"})
            reply.raise_for_status()
        except requests.RequestException as e:
            errors.append(f"{url}: {e}")
            continue
        feed = feedparser.parse(reply.content)
        if not feed.entries:
            errors.append(f"{url}: no stories found")
            continue
        source = plain(feed.feed.get("title")) or url
        if "cricinfo" in source.lower():
            source = "ESPNcricinfo"
        with db() as con:
            for item in feed.entries:
                link, title = item.get("link", ""), plain(item.get("title"))
                if not title or not link.startswith(("http://", "https://")):
                    continue
                when = item.get("published_parsed") or item.get("updated_parsed")
                stamp = calendar.timegm(when) if when else int(time.time())
                text = draft_text(title, plain(item.get("summary")), source, cfg["hashtags"])
                if text.split("\n")[0] in used:
                    continue
                added += con.execute(
                    "INSERT OR IGNORE INTO posts(link, source, message, news_time) VALUES(?,?,?,?)",
                    (link, source, text, stamp)).rowcount
    return added, errors


def create(message, link=""):
    message, link = message.strip(), link.strip()
    if not message:
        raise PostError("Write something first.")
    if link and not link.startswith(("http://", "https://")):
        raise PostError("The link must start with http:// or https://")
    with db() as con:
        try:
            return con.execute(
                "INSERT INTO posts(link, source, message, news_time) VALUES(?,?,?,?)",
                (link or None, "Written by you", message, int(time.time()))).lastrowid
        except sqlite3.IntegrityError:
            raise PostError("There is already a post for that link.") from None


def update(post_id, message):
    if not message.strip():
        raise PostError("The post can't be empty.")
    with db() as con:
        con.execute("UPDATE posts SET message=? WHERE id=? AND status IN ('draft','failed')",
                    (message.strip(), post_id))


def set_photo(post_id, data):
    """Attach a JPG or PNG to a draft. Pass None to take the photo off."""
    name = None
    if data is not None:
        if len(data) > MAX_PHOTO:
            raise PostError("That photo is over 4 MB. Use a smaller one.")
        kind = ("jpg" if data.startswith(b"\xff\xd8\xff")
                else "png" if data.startswith(b"\x89PNG\r\n\x1a\n") else None)
        if not kind:
            raise PostError("Use a JPG or PNG photo.")
        name = f"{uuid.uuid4().hex}.{kind}"
        PHOTO_DIR.mkdir(exist_ok=True)
        (PHOTO_DIR / name).write_bytes(data)
    with db() as con:
        old = con.execute("SELECT photo FROM posts WHERE id=?", (post_id,)).fetchone()
        changed = con.execute("UPDATE posts SET photo=? WHERE id=? "
                              "AND status IN ('draft','failed')", (name, post_id)).rowcount
    unused = old["photo"] if changed and old else name
    if unused:
        (PHOTO_DIR / unused).unlink(missing_ok=True)


def dismiss(post_id):
    # The row stays, so the same story isn't drafted again.
    with db() as con:
        con.execute("UPDATE posts SET status='dismissed' WHERE id=? "
                    "AND status IN ('draft','failed','unknown')", (post_id,))


def listing(*statuses, limit=50):
    marks = ",".join("?" * len(statuses))
    with db() as con:
        return con.execute(f"SELECT * FROM posts WHERE status IN ({marks}) "
                           "ORDER BY news_time DESC LIMIT ?", (*statuses, limit)).fetchall()


def graph(method, path, files=None, **params):
    """Call the Graph API; the access token is never included in an error."""
    url = f"https://graph.facebook.com/{config()['version']}/{path}"
    kind = "data" if method == "POST" else "params"
    reply = requests.request(method, url, timeout=60, files=files, **{kind: params})
    try:
        body = reply.json()
    except ValueError:
        body = {}
    if not reply.ok or "error" in body:
        err = body.get("error", {})
        raise PostError(f"Facebook said: {err.get('message', 'HTTP ' + str(reply.status_code))}"
                        f" (code {err.get('code', reply.status_code)})")
    return body


def find_pages(app_id, secret, short_token):
    """Swap a short-lived user token for the long-lived tokens of the user's Pages."""
    try:
        token = graph("GET", "oauth/access_token", grant_type="fb_exchange_token",
                      client_id=app_id.strip(), client_secret=secret.strip(),
                      fb_exchange_token=short_token.strip())["access_token"]
        pages = graph("GET", "me/accounts", fields="id,name,access_token",
                      limit=100, access_token=token).get("data", [])
    except requests.RequestException:  # its text can contain the secrets, so drop it
        raise PostError("Couldn't reach Facebook. Try again.") from None
    if not pages:
        raise PostError("No Pages found. Did you select your Page when creating the token?")
    return pages


def publish(post_id, when=None):
    """Post now, or have Facebook publish it at `when` (Unix time)."""
    cfg = config()
    if not (cfg["page_id"] and cfg["token"]):
        raise PostError("Facebook isn't connected yet. Run: python cli.py connect")
    if when is not None and not MIN_AHEAD <= when - time.time() <= MAX_AHEAD:
        raise PostError("Pick a time between 10 minutes and 30 days from now.")
    with db() as con:
        row = con.execute("SELECT photo FROM posts WHERE id=?", (post_id,)).fetchone()
    photo = None
    if row and row["photo"]:
        try:
            photo = (PHOTO_DIR / row["photo"]).read_bytes()
        except OSError:
            raise PostError("The photo file is missing. Add it again.") from None
    with db() as con:  # claim it, so a double click can't post twice
        claimed = con.execute("UPDATE posts SET status='unknown', error=NULL "
                              "WHERE id=? AND status IN ('draft','failed')", (post_id,)).rowcount
        post = con.execute("SELECT * FROM posts WHERE id=?", (post_id,)).fetchone()
    if not claimed:
        raise PostError("That post was already sent or dismissed.")

    params = {"message": post["message"], "access_token": cfg["token"]}
    if post["link"] and not photo:  # Facebook allows a photo or a link preview, not both
        params["link"] = post["link"]
    if when is not None:
        params |= {"published": "false", "scheduled_publish_time": int(when)}
    status, error, fb_id = "scheduled" if when is not None else "posted", None, None
    try:
        if photo:
            reply = graph("POST", f"{cfg['page_id']}/photos",
                          files={"source": (post["photo"], photo)}, **params)
        else:
            reply = graph("POST", f"{cfg['page_id']}/feed", **params)
        fb_id = reply.get("post_id") or reply.get("id")
    except PostError as e:
        status, error = "failed", str(e)
    except requests.RequestException:
        # The request may have arrived, so never retry this automatically.
        status = "unknown"
        error = "Lost connection to Facebook. Check your Page: it may or may not have posted."
    with db() as con:
        con.execute("UPDATE posts SET status=?, error=?, fb_id=?, scheduled_for=? WHERE id=?",
                    (status, error, fb_id, when, post_id))
    if error:
        raise PostError(error)
    return fb_id


def auto(limit=1, max_age_hours=12):
    """Fetch, then post the newest recent drafts without review."""
    _, errors = fetch_news()
    cutoff, sent = time.time() - max_age_hours * 3600, 0
    for post in [p for p in listing("draft") if p["news_time"] >= cutoff][:limit]:
        try:
            publish(post["id"])
            sent += 1
        except PostError as e:
            errors.append(str(e))
            break
    return sent, errors


def save_env(**new):
    source = ENV_FILE if ENV_FILE.exists() else ROOT / ".env.example"
    lines = [l for l in source.read_text(encoding="utf-8").splitlines()
             if l.split("=", 1)[0].strip() not in new]
    ENV_FILE.touch(mode=0o600)
    ENV_FILE.chmod(0o600)
    ENV_FILE.write_text("\n".join(lines + [f"{k}={v}" for k, v in new.items()]) + "\n",
                        encoding="utf-8")
