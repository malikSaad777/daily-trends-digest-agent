# Daily Trends Digest Agent

A Python agent that reads five technology RSS feeds, selects five recent/relevant stories, and produces a daily five-item digest with source links and social post ideas. It is configured to use a **local model served by LM Studio**.

## 1. Requirements

- Python 3.10+
- LM Studio installed, with a chat/instruct model downloaded
- Internet access for RSS news feeds

## 2. Start your local model in LM Studio

1. Open LM Studio and download a chat/instruct model that fits your computer's RAM/VRAM.
2. Load the model in the Chat tab.
3. Open the **Developer** tab (Local Server).
4. Start the server. The default address is `http://localhost:1234`. Enable the OpenAI-compatible API server.
5. Check the server's model identifier. Use that exact identifier for `LM_STUDIO_MODEL`. Depending on the LM Studio version, it may look like a model path/name rather than `local-model`.

The API base URL should normally be `http://localhost:1234/v1`. Keep LM Studio running while the agent runs.

## 3. Install the agent

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

Copy `.env.example` to `.env`. Set your brand and model details:

   **Windows PowerShell**
   ```powershell
   Copy-Item .env.example .env

   ```

BRAND_NAME=Northstar Tech
INDUSTRY=technology
LLM_PROVIDER=lmstudio
LM_STUDIO_BASE_URL=http://localhost:1234/v1
LM_STUDIO_MODEL=YOUR_EXACT_LOADED_MODEL_ID
```

No OpenAI API key is required for LM Studio. The agent sends prompts to your local server.

## 4. Run the agent

```bash
python agent.py
```

It prints the digest and saves it to `digests/digest-YYYY-MM-DD.md`. If LM Studio is unreachable or the model returns invalid output, the agent falls back to a conservative RSS-based digest instead of stopping.

## 5. Five configured RSS sources

- TechCrunch — `https://techcrunch.com/feed/`
- The Verge — `https://www.theverge.com/rss/index.xml`
- WIRED — `https://www.wired.com/feed/rss`
- Ars Technica — `https://feeds.arstechnica.com/arstechnica/index`
- MIT Technology Review — `https://www.technologyreview.com/feed/`

Edit `FEEDS` in `agent.py` to monitor a different industry.

## 6. Daily schedule

### Windows Task Scheduler

Create a daily task. Set the program to the full path of `.venv\Scripts\python.exe`, arguments to the full path of `agent.py`, and **Start in** to the project folder. Ensure LM Studio is running and the model is loaded at the scheduled time.

### Linux/macOS cron

```cron
0 8 * * * cd /absolute/path/daily-trends-digest-agent && /absolute/path/daily-trends-digest-agent/.venv/bin/python agent.py
```

The process that runs the scheduled task must be able to reach the LM Studio server. If the machine sleeps or LM Studio is closed, the local model call will fail and the fallback digest will be used.

## 7. Other model providers

- `LLM_PROVIDER=lmstudio`: local LM Studio server (default).
- `LLM_PROVIDER=openai`: OpenAI API; requires `OPENAI_API_KEY`.
- `LLM_PROVIDER=openai_compatible`: another OpenAI-compatible server; configure `OPENAI_BASE_URL`.
- `LLM_PROVIDER=none`: skip AI generation and use the RSS fallback.

## 8. Editorial safeguard

The model only receives RSS titles and descriptions, not the full article text. The application preserves the original publisher and URL rather than trusting the model to reproduce them. Review linked articles and verify claims before publishing.

#NEXLEVR
