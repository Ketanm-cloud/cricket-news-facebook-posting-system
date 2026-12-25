# Cricket Poster

Collects cricket headlines, lets you edit them, and posts them to your Facebook Page.

- `app.py`, `core.py`, `cli.py`: the app
- `cards/`: makes the score cards for posts (see [Score cards](#score-cards))

**This repository is public.** Never add your Facebook token, app secret or password to
any file here. They belong in Render's **Environment** settings or in a local `.env`,
which git ignores.

Facebook only lets apps post to **Pages**, not personal profiles. If you don't have
a Page, create one first.

## Put it online (works from a phone)

1. Sign in at https://dashboard.render.com with GitHub.
2. Choose **New > Blueprint** and pick this repository.
3. Enter an `APP_PASSWORD` of at least 12 characters. This is your login.
4. When it finishes, open the app's `onrender.com` address and log in.
5. Tap **Connect your Page** and follow the steps. Add the two values it gives you,
   `FB_PAGE_ID` and `FB_PAGE_TOKEN`, under your Render service's **Environment**.

If the public can't see your posts, check that your Meta app is published (Live) and not
in development mode. If Facebook says the token expired, connect again.

The free plan sleeps after 15 minutes without use. Waking takes about a minute, and
**unsent drafts and their photos are erased**, so post or schedule before you leave.
Scheduled posts are safe on Facebook. "Get latest news" reloads your sent posts from
your Page and skips stories it recognises there.

## Run it on a computer instead

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python cli.py connect            # asks for the values described at /connect
    python app.py                    # open http://127.0.0.1:5000

## Photos

Add a photo to any draft for a big-photo post. Large photos are shrunk for you. A photo replaces the
link preview. Without a photo, Facebook normally shows the story's own preview image.

Use photos you took, licensed, or found under a licence that allows reuse. Agency match
photos are copyrighted, and Facebook can remove posts or restrict Pages over them.

## Automatic posting (optional, computer only)

`python cli.py auto --limit 1` collects news and posts the newest story from the last
12 hours **without asking you**. To run it every 3 hours on Linux or Mac, use `crontab -e`:

    0 */3 * * * cd /path/to/cricket-poster && .venv/bin/python cli.py auto --limit 1

On Windows, use Task Scheduler. The computer must be on at those times. Posts you
schedule in the dashboard don't need it, because Facebook holds them.

## Score cards

`cards/cards.js` turns `cards/posts.json` into 1080x1350 images. It needs Node.js:

    cd cards
    npm install
    npm install --no-save playwright && npx playwright install chromium
    node cards.js posts.json

A card with a `photo` needs a photo you're allowed to reuse and a `credit`. The photos
here are credited in [cards/PHOTO-CREDITS.md](cards/PHOTO-CREDITS.md). Cards without a
photo use a drawing: `ball`, `stumps`, `field` or `bat`.

## Settings

Copy `.env.example` to `.env` (connecting does this for you) to change feeds or hashtags.

Drafts contain the feed's headline, its short summary, the source name and a link to the story. Check
each publisher's terms before reusing its text, and write posts in your own words
where you can.

Tests: `pip install pytest && python -m pytest`
