"""Daily industry trends digest agent.

Reads five RSS feeds, selects the five most useful recent stories, and writes
a digest with source links and brand post ideas. Works without an LLM API key;
set OPENAI_API_KEY to enable AI-written summaries and ideas.
"""
from __future__ import annotations

import html
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import feedparser
import requests
from dotenv import load_dotenv

load_dotenv()

BRAND_NAME = os.getenv("BRAND_NAME", "Northstar Tech")
INDUSTRY = os.getenv("INDUSTRY", "technology")
LOOKBACK_HOURS = int(os.getenv("LOOKBACK_HOURS", "48"))
MAX_PER_FEED = int(os.getenv("MAX_PER_FEED", "12"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "digests"))
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "lmstudio").strip().lower()
LM_STUDIO_BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1").rstrip("/")
LM_STUDIO_MODEL = os.getenv("LM_STUDIO_MODEL", "local-model").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()

# Five technology-industry RSS sources. Replace these URLs to change the industry.
FEEDS = [
    ("TechCrunch", "https://techcrunch.com/feed/"),
    ("The Verge", "https://www.theverge.com/rss/index.xml"),
    ("Wired", "https://www.wired.com/feed/rss"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
    ("MIT Technology Review", "https://www.technologyreview.com/feed/"),
]

@dataclass
class Story:
    title: str
    summary: str
    link: str
    source: str
    published: str
    score: int = 0


def clean_text(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def parse_date(entry) -> datetime:
    raw = entry.get("published") or entry.get("updated")
    if raw:
        try:
            dt = parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            pass
    # feedparser sometimes provides a parsed struct_time.
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            from time import mktime
            return datetime.fromtimestamp(mktime(parsed), timezone.utc)
    return datetime.now(timezone.utc)


def fetch_feed(name: str, url: str) -> list[Story]:
    response = requests.get(url, timeout=20, headers={"User-Agent": "DailyTrendsDigestAgent/1.0"})
    response.raise_for_status()
    parsed = feedparser.parse(response.content)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"Could not parse feed: {name}: {parsed.bozo_exception}")
    cutoff = datetime.now(timezone.utc) - timedelta(hours=LOOKBACK_HOURS)
    stories = []
    for entry in parsed.entries[:MAX_PER_FEED]:
        link = entry.get("link", "").strip()
        title = clean_text(entry.get("title", ""))
        summary = clean_text(entry.get("summary", "") or entry.get("description", ""))
        published = parse_date(entry)
        if not title or not link or published < cutoff:
            continue
        stories.append(Story(title, summary[:1200], link, name, published.isoformat()))
    return stories


def score_story(story: Story) -> int:
    text = f"{story.title} {story.summary}".lower()
    terms = {
        "ai": 3, "artificial intelligence": 3, "launch": 2, "launches": 2,
        "funding": 2, "startup": 2, "security": 2, "robot": 2, "chip": 2,
        "regulation": 2, "privacy": 2, "research": 2, "breakthrough": 3,
        "update": 1, "product": 1, "business": 1, "consumer": 1,
    }
    return sum(weight for term, weight in terms.items() if term in text)


def fallback_digest(stories: list[Story]) -> list[dict]:
    output = []
    for story in stories:
        summary = story.summary or story.title
        if len(summary) > 260:
            summary = summary[:257].rsplit(" ", 1)[0] + "..."
        output.append({
            "headline": story.title,
            "summary": summary,
            "source": story.source,
            "link": story.link,
            "post_idea": (
                f"Create a {INDUSTRY} explainer for {BRAND_NAME}: explain what this "
                f"development means for customers, add one practical takeaway, and ask "
                f"your audience how it affects them."
            ),
        })
    return output


def ai_digest(stories: list[Story]) -> Optional[list[dict]]:
    """Use LM Studio's OpenAI-compatible local server (or OpenAI if selected)."""
    if LLM_PROVIDER == "none":
        return None

    try:
        from openai import OpenAI

        if LLM_PROVIDER == "lmstudio":
            # LM Studio normally does not require a real API key. The SDK requires
            # a non-empty value, so a placeholder is supplied for local requests.
            client = OpenAI(
                base_url=LM_STUDIO_BASE_URL,
                api_key="lm-studio" ,
                timeout=180.0,
            )
            model = LM_STUDIO_MODEL
        elif LLM_PROVIDER == "openai":
            if not OPENAI_API_KEY:
                raise ValueError("Set OPENAI_API_KEY when LLM_PROVIDER=openai")
            client = OpenAI(api_key=OPENAI_API_KEY)
            model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        elif LLM_PROVIDER == "openai_compatible":
            if not OPENAI_BASE_URL:
                raise ValueError("Set OPENAI_BASE_URL for openai_compatible provider")
            client = OpenAI(
                base_url=OPENAI_BASE_URL,
                api_key=OPENAI_API_KEY or "local-api-key",
                timeout=180.0,
            )
            model = os.getenv("OPENAI_MODEL", "local-model")
        else:
            raise ValueError(
                f"Unknown LLM_PROVIDER={LLM_PROVIDER!r}. Use lmstudio, openai, "
                "openai_compatible, or none."
            )

        payload = [asdict(s) for s in stories]
        prompt = f"""You are an editorial research assistant for the brand {BRAND_NAME!r}
                in the {INDUSTRY!r} industry. Use ONLY the supplied RSS story data.
                Return one valid JSON object with an 'items' array containing exactly
                {len(stories)} objects. Each object must have: headline, summary
                (one or two factual sentences), post_idea (a specific social content
                idea for the brand). Do not invent facts, quotes, statistics, or
                details absent from the input. If information is limited, say so.
                Keep the stories in the same order. Do not include source or link fields;
                the application will attach the verified original source and URL.

                RSS stories:
{json.dumps(payload, ensure_ascii=False)}"""

        result = client.chat.completions.create(
            model=model,
            temperature=0.3,
            messages=[
                {"role": "system", "content": "Return only valid JSON: {\"items\": [...]}. No markdown fences."},
                {"role": "user", "content": prompt},
            ],
        )
        content = result.choices[0].message.content or ""
        # Be tolerant of models that wrap JSON in markdown fences.
        content = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content, flags=re.I)
        data = json.loads(content)
        items = data.get("items", []) if isinstance(data, dict) else data
        if not isinstance(items, list) or len(items) != len(stories):
            raise ValueError("The model did not return the required number of digest items")

        clean_items = []
        for item, story in zip(items, stories):
            if not isinstance(item, dict):
                raise ValueError("A digest item was not a JSON object")
            clean_items.append({
                "headline": clean_text(str(item.get("headline") or story.title)),
                "summary": clean_text(str(item.get("summary") or story.summary or story.title)),
                "source": story.source,
                "link": story.link,
                "post_idea": clean_text(str(item.get("post_idea") or
                    f"Explain what this {INDUSTRY} development means for {BRAND_NAME} customers.")),
            })
        return clean_items
    except Exception as exc:
        print(f"AI generation failed; using RSS-based fallback: {exc}")
        if LLM_PROVIDER == "lmstudio":
            print("Check that LM Studio's Local Server is running, the model is loaded, "
                  "and LM_STUDIO_MODEL matches the model identifier shown by the server.")
        return None


def build_markdown(items: list[dict]) -> str:
    today = datetime.now().astimezone().strftime("%A, %d %B %Y")
    lines = [
        f"# {BRAND_NAME} — Daily {INDUSTRY.title()} Trends",
        f"*{today}*",
        "",
        f"Here are five developments worth tracking for **{BRAND_NAME}**.",
        "",
    ]
    for i, item in enumerate(items, 1):
        lines += [
            f"### {i}. {item['headline']}",
            item["summary"],
            f"**Source:** [{item['source']}]({item['link']})",
            f"**Post idea:** {item['post_idea']}",
            "",
        ]
    lines += ["---", "*Generated from RSS sources. Verify details before publishing.*", ""]
    return "\n".join(lines)


def main():
    all_stories: list[Story] = []
    errors = []
    for name, url in FEEDS:
        try:
            stories = fetch_feed(name, url)
            print(f"✓ {name}: {len(stories)} recent stories")
            all_stories.extend(stories)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            print(f"✗ {name}: {exc}")

    # Deduplicate by normalized URL, rank by recency and relevance.
    unique = {}
    for story in all_stories:
        key = story.link.split("?")[0].rstrip("/")
        if key not in unique:
            story.score = score_story(story)
            unique[key] = story
    ranked = sorted(
        unique.values(),
        key=lambda s: (s.score, s.published),
        reverse=True,
    )[:5]

    if len(ranked) < 5:
        raise RuntimeError(
            f"Only found {len(ranked)} recent stories; need 5. "
            "Increase LOOKBACK_HOURS or check feed availability. " + "; ".join(errors)
        )

    items = ai_digest(ranked) or fallback_digest(ranked)
    markdown = build_markdown(items)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    filename = OUTPUT_DIR / f"digest-{datetime.now().astimezone():%Y-%m-%d}.md"
    filename.write_text(markdown, encoding="utf-8")
    print(f"\nDigest saved: {filename.resolve()}")
    print("\n" + markdown)


if __name__ == "__main__":
    main()
