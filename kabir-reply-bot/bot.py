#!/usr/bin/env python3
"""Comment reply bot for Kabir, Hormozi-style.

  python bot.py --demo                      # offline-safe sample, needs ANTHROPIC_API_KEY
  python bot.py --channel-id UCxxxx         # draft replies -> drafts.json (no posting)
  python bot.py --post                      # post approved drafts from drafts.json

Replies are drafts by default. Nothing is posted until you review drafts.json,
set "approved": true on the ones you like (or pass --auto-approve), and run --post.
"""
import argparse, json, os, sys
from pathlib import Path

HERE = Path(__file__).parent
MODEL = os.environ.get("REPLY_MODEL", "claude-sonnet-5-5")
DRAFTS = HERE / "drafts.json"
STATE = HERE / "state.json"          # ids already handled
MAX_LEN = 280
CATEGORIES = {"praise", "question", "objection", "struggling", "troll",
              "spam", "business", "sensitive"}
SKIP_CATEGORIES = {"troll", "spam", "business", "sensitive"}


def load_state():
    return set(json.loads(STATE.read_text())) if STATE.exists() else set()


def save_state(ids):
    STATE.write_text(json.dumps(sorted(ids)))


# ---------- YouTube ----------
def yt_client():
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    scopes = ["https://www.googleapis.com/auth/youtube.force-ssl"]
    tok = HERE / "token.json"
    creds = Credentials.from_authorized_user_file(tok, scopes) if tok.exists() else None
    if not creds or not creds.valid:
        if creds and creds.refresh_token:
            creds.refresh(Request())
        else:
            creds = InstalledAppFlow.from_client_secrets_file(
                HERE / "client_secret.json", scopes).run_local_server(port=0)
        tok.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def fetch_comments(yt, channel_id, limit):
    """Top-level comments Kabir hasn't replied to yet."""
    out, token = [], None
    while len(out) < limit:
        r = yt.commentThreads().list(
            part="snippet", allThreadsRelatedToChannelId=channel_id,
            maxResults=50, order="time", pageToken=token, textFormat="plainText").execute()
        for it in r["items"]:
            s = it["snippet"]
            top = s["topLevelComment"]["snippet"]
            if s["totalReplyCount"] > 0 or top.get("authorChannelId", {}).get("value") == channel_id:
                continue
            out.append({"id": s["topLevelComment"]["id"], "author": top["authorDisplayName"],
                        "text": top["textDisplay"], "video_id": s.get("videoId")})
        token = r.get("nextPageToken")
        if not token:
            break
    return out[:limit]


def post_reply(yt, parent_id, text):
    yt.comments().insert(part="snippet", body={
        "snippet": {"parentId": parent_id, "textOriginal": text}}).execute()


# ---------- Claude ----------
def draft_replies(comments):
    import anthropic
    client = anthropic.Anthropic()
    system = (HERE / "hormozi_style.md").read_text() + (
        "\n\nOutput ONLY a JSON array. One object per input comment: "
        '{"id": str, "category": one of praise|question|objection|struggling|troll|spam|business|sensitive, '
        '"action": "reply"|"skip", "reply": str (empty if skip), "reason": str (short)}.')
    payload = json.dumps([{k: c[k] for k in ("id", "author", "text")} for c in comments])
    msg = client.messages.create(model=MODEL, max_tokens=4000, system=system,
                                 messages=[{"role": "user", "content": payload}])
    text = msg.content[0].text.strip()
    text = text[text.find("["): text.rfind("]") + 1]
    return json.loads(text)


def validate(d):
    """Guardrails applied after the model, regardless of what it said."""
    d["reply"] = (d.get("reply") or "").strip()
    if d.get("category") not in CATEGORIES:
        d["action"], d["reason"] = "skip", "unknown category"
    if d.get("category") in SKIP_CATEGORIES:
        d["action"] = "skip"
    if d.get("action") == "reply" and (not d["reply"] or len(d["reply"]) > MAX_LEN):
        d["action"], d["reason"] = "skip", "reply empty or too long"
    if "http" in d["reply"].lower():
        d["action"], d["reason"] = "skip", "reply contains a link"
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel-id")
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--post", action="store_true", help="post approved drafts")
    ap.add_argument("--auto-approve", action="store_true", help="approve all 'reply' drafts")
    a = ap.parse_args()

    if a.post:
        drafts = json.loads(DRAFTS.read_text())
        yt, done = yt_client(), load_state()
        for d in drafts:
            if d["action"] == "reply" and d.get("approved") and d["id"] not in done:
                post_reply(yt, d["id"], d["reply"])
                done.add(d["id"])
                print(f"posted -> {d['id']}: {d['reply']}")
        save_state(done)
        return

    if a.demo:
        comments = json.loads((HERE / "sample_comments.json").read_text())
    elif a.channel_id:
        done = load_state()
        comments = [c for c in fetch_comments(yt_client(), a.channel_id, a.limit) if c["id"] not in done]
    else:
        sys.exit("Pass --channel-id, --demo, or --post")

    if not comments:
        print("No new comments."); return
    by_id = {c["id"]: c for c in comments}
    drafts = []
    for d in draft_replies(comments):
        if d.get("id") in by_id:
            d = validate(d)
            d["comment"] = by_id[d["id"]]["text"]
            d["approved"] = a.auto_approve and d["action"] == "reply"
            drafts.append(d)
    DRAFTS.write_text(json.dumps(drafts, indent=2, ensure_ascii=False))
    for d in drafts:
        print(f"[{d['action'].upper():5}] ({d['category']}) {d['comment']}\n        -> {d['reply'] or d['reason']}\n")
    print(f"Saved {len(drafts)} drafts to {DRAFTS.name}. Review, then run: python bot.py --post")


if __name__ == "__main__":
    main()
