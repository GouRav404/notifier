"""
Checks myuttarakhandnews.com for new posts and sends a Firebase Cloud
Messaging (FCM) push notification for each one to the app's language topics.

Runs every 10 minutes from GitHub Actions (see .github/workflows/notify.yml).
Already-notified post ids are kept in state.json, which the workflow commits.

Env:
  FIREBASE_SERVICE_ACCOUNT  service-account JSON (GitHub secret)
  DRY_RUN=1                 print what would be sent, don't send
"""

import html
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://myuttarakhandnews.com/wp-json/wp/v2/posts"
FEEDS = {
    # lang: WordPress category id, FCM topic (must match the app)
    "en": {"category": 174, "topic": "news_en"},
    "hi": {"category": 173, "topic": "news_hi"},
}
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
MAX_PER_RUN = 3          # per language, so a burst of posts doesn't spam users
MAX_AGE = timedelta(hours=24)  # never notify about old posts (e.g. re-categorised)
KEEP_SEEN = 300          # how many recent ids to remember per language
DRY_RUN = os.environ.get("DRY_RUN") == "1"


# ---------- fetching & cleaning ------------------------------------------------

def fetch_posts(category):
    url = (
        f"{API}?categories={category}&per_page=20&_embed=wp:featuredmedia"
        "&_fields=id,date_gmt,title,excerpt,link,_links,_embedded"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "news-notifier/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def html_to_text(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


SITE_SUFFIX = re.compile(
    r"\s*[–—\-]?\s*(myuttarakhandnews\.com|my uttarakhand news)\s*$", re.I
)


def clean_title(rendered):
    """Same rules as PostData.cleanTitle in the app."""
    t = html_to_text(rendered)
    cut = re.split(r"\s+\|", t)[0].strip()
    if cut:
        t = cut
    t = SITE_SUFFIX.sub("", t)
    t = re.sub(r"\s*[|–—\-]\s*$", "", t)
    return t.strip()


def clean_excerpt(rendered, limit=160):
    t = html_to_text(rendered)
    t = re.sub(r"^.*?\(see all\)", "", t, flags=re.S).strip()
    if "[" in t:
        t = t[: t.index("[")].strip()
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    return t


def image_url(post):
    try:
        media = post["_embedded"]["wp:featuredmedia"][0]
        sizes = media.get("media_details", {}).get("sizes", {})
        for key in ("medium_large", "large", "medium"):
            if key in sizes:
                return sizes[key]["source_url"]
        return media.get("source_url")
    except (KeyError, IndexError, TypeError):
        return None


def post_time(post):
    return datetime.fromisoformat(post["date_gmt"]).replace(tzinfo=timezone.utc)


# ---------- state --------------------------------------------------------------

def load_state():
    if not os.path.exists(STATE_FILE):
        return None
    with open(STATE_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")


# ---------- sending ------------------------------------------------------------

_messaging = None


def messaging():
    global _messaging
    if _messaging is None:
        import firebase_admin
        from firebase_admin import credentials
        from firebase_admin import messaging as fcm

        raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT")
        if not raw:
            sys.exit("FIREBASE_SERVICE_ACCOUNT secret is missing")
        firebase_admin.initialize_app(credentials.Certificate(json.loads(raw)))
        _messaging = fcm
    return _messaging


def send(lang, topic, post):
    title = clean_title(post["title"]["rendered"])
    body = clean_excerpt(post["excerpt"]["rendered"])
    image = image_url(post)
    print(f"  -> [{topic}] {post['id']}: {title}")
    if DRY_RUN:
        return
    fcm = messaging()
    fcm.send(
        fcm.Message(
            topic=topic,
            notification=fcm.Notification(title=title, body=body, image=image),
            # Read by the app to open this exact story.
            data={"post_id": str(post["id"]), "lang": lang, "link": post["link"]},
            android=fcm.AndroidConfig(
                priority="high",
                notification=fcm.AndroidNotification(
                    channel_id="news",
                    icon="ic_notification",
                    color="#244D9B",
                    tag=f"post-{post['id']}",
                ),
            ),
            apns=fcm.APNSConfig(
                payload=fcm.APNSPayload(aps=fcm.Aps(sound="default")),
                fcm_options=fcm.APNSFCMOptions(image=image) if image else None,
            ),
        )
    )


# ---------- main ---------------------------------------------------------------

def main():
    state = load_state()
    first_run = state is None
    state = state or {}
    now = datetime.now(timezone.utc)
    failed = False

    for lang, feed in FEEDS.items():
        seen = state.get(lang, [])
        seen_set = set(seen)
        try:
            posts = fetch_posts(feed["category"])
        except Exception as e:  # site down: try again next run
            print(f"[{lang}] fetch failed: {e}")
            failed = True
            continue

        if first_run:
            # Don't blast old news the first time; just remember what exists.
            state[lang] = [p["id"] for p in posts][:KEEP_SEEN]
            print(f"[{lang}] first run: remembered {len(posts)} posts, sent nothing")
            continue

        new = [p for p in posts if p["id"] not in seen_set and now - post_time(p) < MAX_AGE]
        new.sort(key=post_time)  # oldest first so the newest ends up on top
        skipped = new[:-MAX_PER_RUN] if len(new) > MAX_PER_RUN else []
        to_send = new[-MAX_PER_RUN:]
        print(f"[{lang}] {len(new)} new, sending {len(to_send)}")

        sent_ids = [p["id"] for p in skipped]  # too many at once: mark as seen silently
        for post in to_send:
            try:
                send(lang, feed["topic"], post)
                sent_ids.append(post["id"])
            except Exception as e:
                print(f"  !! send failed for {post['id']}: {e}")
                failed = True

        # Also remember old posts we skipped for age, so they never trigger later.
        old_ids = [p["id"] for p in posts if p["id"] not in seen_set and now - post_time(p) >= MAX_AGE]
        state[lang] = (sent_ids + old_ids + seen)[:KEEP_SEEN]

    if not DRY_RUN:
        save_state(state)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
