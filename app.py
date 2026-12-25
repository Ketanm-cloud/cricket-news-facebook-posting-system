"""Dashboard. Online it needs APP_PASSWORD. Locally: python app.py"""
import os
import secrets
import time
from datetime import datetime

from flask import Flask, abort, flash, redirect, render_template, request, send_from_directory, session

import core

app = Flask(__name__)
PASSWORD = os.environ.get("APP_PASSWORD", "")
ONLINE = bool(os.environ.get("RENDER") or PASSWORD)
if ONLINE and len(PASSWORD) < 12:
    raise SystemExit("Set APP_PASSWORD to at least 12 characters.")
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=6 * 1024 * 1024, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=ONLINE, PERMANENT_SESSION_LIFETIME=30 * 86400)
if not ONLINE:
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
failed_logins = []


@app.template_filter("when")
def when_text(stamp):
    return datetime.fromtimestamp(stamp).strftime("%d %b, %H:%M")


@app.before_request
def check_form():
    if request.method == "POST":
        sent, real = request.form.get("csrf", ""), session.get("csrf", "")
        if not real or not secrets.compare_digest(sent.encode(), real.encode()):
            abort(400, "This page is out of date. Go back, reload it and try again.")
    if ONLINE and not session.get("ok") and request.endpoint not in ("login", "health"):
        return redirect("/login")


@app.after_request
def private(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.context_processor
def form_token():
    session.setdefault("csrf", secrets.token_hex(16))
    return {"csrf": session["csrf"], "online": ONLINE}


@app.get("/health")
def health():
    return "ok"


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        now = time.time()
        failed_logins[:] = [t for t in failed_logins if now - t < 60]
        if len(failed_logins) >= 10:
            flash("Too many wrong passwords. Wait a minute and try again.")
        elif PASSWORD and secrets.compare_digest(
                request.form.get("password", "").encode(), PASSWORD.encode()):
            session.clear()
            session.permanent = True
            session["ok"] = True
            return redirect("/")
        else:
            failed_logins.append(now)
            flash("Wrong password.")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/")


@app.route("/connect", methods=["GET", "POST"])
def connect():
    pages = []
    if request.method == "POST":
        try:
            pages = core.find_pages(*(request.form.get(k, "")
                                      for k in ("app_id", "secret", "token")))
        except core.PostError as e:
            flash(str(e))
    return render_template("connect.html", pages=pages)


@app.get("/")
def home():
    cfg = core.config()
    return render_template("index.html",
                           connected=bool(cfg["page_id"] and cfg["token"]),
                           drafts=core.listing("draft", "failed", "unknown"),
                           sent=core.listing("posted", "scheduled", limit=20))


@app.errorhandler(413)
def too_big(_):
    return "That photo is too big. Go back and use one under 4 MB.", 413


@app.get("/photos/<name>")
def photo(name):
    return send_from_directory(core.PHOTO_DIR, name)


def save_photo(post_id):
    upload = request.files.get("photo")
    if upload and upload.filename:
        core.set_photo(post_id, upload.read())
    elif request.form.get("remove_photo"):
        core.set_photo(post_id, None)


@app.post("/fetch")
def fetch():
    added, errors = core.fetch_news()
    flash(f"{added} new stories added.")
    for e in errors:
        flash(f"Problem: {e}")
    return redirect("/")


@app.post("/new")
def new():
    try:
        post_id = core.create(request.form.get("message", ""), request.form.get("link", ""))
        save_photo(post_id)
        flash("Draft added below.")
    except core.PostError as e:
        flash(str(e))
    return redirect("/")


@app.post("/post/<int:post_id>")
def act(post_id):
    action = request.form.get("action")
    try:
        if action == "dismiss":
            core.dismiss(post_id)
            return redirect("/")
        core.update(post_id, request.form.get("message", ""))
        save_photo(post_id)
        if action == "publish":
            core.publish(post_id)
            flash("Posted to Facebook.")
        elif action == "schedule":
            try:
                when = int(request.form.get("when_ts", ""))  # set in the browser, in local time
            except ValueError:
                raise core.PostError("Pick a date and time first.") from None
            core.publish(post_id, when)
            flash("Scheduled. Facebook will publish it, even if this app is asleep.")
        else:
            flash("Draft saved.")
    except core.PostError as e:
        flash(str(e))
    return redirect("/")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
