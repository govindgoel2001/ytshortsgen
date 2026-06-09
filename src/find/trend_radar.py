"""
find/trend_radar.py — surfaces what's going viral in football RIGHT NOW.

This finds TOPICS and MOMENTS (text / metadata): which players, matches, and
storylines are spiking. It deliberately does NOT download match footage — that
is copyrighted and gets your channel struck (see docs/RIGHTS.md). The job here
is to tell you *what* to make so you can move fast on clips you're allowed to use.

Signals:
  - Google Trends "rising" queries around your seed terms (pytrends)
  - Reddit hot posts from football subreddits, ranked by velocity (praw, optional)
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


@dataclass
class Trend:
    source: str          # "google_trends" | "reddit"
    title: str           # the rising query or post title
    score: float         # normalized 0-100 popularity / velocity
    url: str = ""
    extra: str = ""


# --------------------------------------------------------------------------- #
# Google Trends
# --------------------------------------------------------------------------- #
def google_trends(seeds: list[str], geo: str = "", top_n: int = 25) -> list[Trend]:
    try:
        from pytrends.request import TrendReq
    except ImportError:
        print("  [google] pytrends not installed — skipping (pip install pytrends)")
        return []

    pytrends = TrendReq(hl="en-US", tz=0)
    out: list[Trend] = []
    for seed in seeds:
        try:
            pytrends.build_payload([seed], timeframe="now 1-d", geo=geo)
            related = pytrends.related_queries().get(seed, {})
            rising = related.get("rising")
            if rising is None:
                continue
            for _, row in rising.iterrows():
                out.append(
                    Trend(
                        source="google_trends",
                        title=str(row["query"]),
                        # rising "value" can be huge (e.g. "Breakout" -> large int)
                        score=min(100.0, float(row["value"]) / 50.0),
                        extra=f"seed={seed}",
                    )
                )
        except Exception as e:  # network / rate-limit / parsing
            print(f"  [google] seed '{seed}' failed: {e}")
    out.sort(key=lambda t: t.score, reverse=True)
    return out[:top_n]


# --------------------------------------------------------------------------- #
# Reddit
# --------------------------------------------------------------------------- #
def reddit_trends(subreddits: list[str], top_n: int = 25) -> list[Trend]:
    cid = os.getenv("REDDIT_CLIENT_ID")
    csecret = os.getenv("REDDIT_CLIENT_SECRET")
    ua = os.getenv("REDDIT_USER_AGENT", "football-shorts-pipeline/0.1")
    if not (cid and csecret):
        print("  [reddit] no credentials in .env — skipping")
        return []
    try:
        import praw
    except ImportError:
        print("  [reddit] praw not installed — skipping (pip install praw)")
        return []

    reddit = praw.Reddit(client_id=cid, client_secret=csecret, user_agent=ua)
    reddit.read_only = True
    out: list[Trend] = []
    now = datetime.now(timezone.utc).timestamp()
    for sub in subreddits:
        try:
            for post in reddit.subreddit(sub).hot(limit=40):
                age_hours = max(0.5, (now - post.created_utc) / 3600.0)
                velocity = post.score / age_hours          # upvotes per hour
                out.append(
                    Trend(
                        source="reddit",
                        title=post.title,
                        score=velocity,
                        url=f"https://reddit.com{post.permalink}",
                        extra=f"r/{sub} | {post.score} upvotes",
                    )
                )
        except Exception as e:
            print(f"  [reddit] r/{sub} failed: {e}")
    out.sort(key=lambda t: t.score, reverse=True)
    # normalize velocity to 0-100 for a comparable score
    if out:
        top = out[0].score or 1.0
        for t in out:
            t.score = round(min(100.0, 100.0 * t.score / top), 1)
    return out[:top_n]


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def find_trends(cfg: dict, out_dir: Path) -> list[Trend]:
    f = cfg.get("find", {})
    seeds = f.get("seeds", ["world cup", "football"])
    geo = f.get("geo", "")
    subs = f.get("subreddits", ["soccer"])
    top_n = f.get("top_n", 25)

    print("Scanning Google Trends…")
    g = google_trends(seeds, geo=geo, top_n=top_n)
    print(f"  found {len(g)} rising queries")

    print("Scanning Reddit…")
    r = reddit_trends(subs, top_n=top_n)
    print(f"  found {len(r)} hot posts")

    trends = g + r

    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out_file = out_dir / f"trends_{stamp}.json"
    out_file.write_text(
        json.dumps([asdict(t) for t in trends], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"\n=== TOP MOMENTS TO MAKE A SHORT ABOUT ===")
    for i, t in enumerate(sorted(trends, key=lambda x: x.score, reverse=True)[:15], 1):
        line = f"{i:>2}. [{t.source:<13}] {t.title}"
        if t.extra:
            line += f"  ({t.extra})"
        print(line)
    print(f"\nSaved -> {out_file}")
    print("Now go grab a RIGHTS-CLEARED clip for one of these (docs/RIGHTS.md).")
    return trends
