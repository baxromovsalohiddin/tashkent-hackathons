# Hackathons in Tashkent

Live site: https://baxromovsalohiddin.github.io/tashkent-hackathons/

A one-page site listing hackathons in Tashkent: what's on now, the events that come back every year, and fresh posts from Uzbek startup Telegram channels. English, O'zbek and Русский.

## How it updates

A GitHub Actions job (`.github/workflows/update.yml`) runs every day at 06:00 Tashkent time. It also runs on every push to `main`, and you can start it by hand from the Actions tab. It:

1. Runs `scripts/fetch_events.py`, which reads:
   - **hackathons.uz**: open and upcoming events (dates from each event page), kept if they mention Tashkent
   - **choyxona.tech** (Startup Choyxona): Uzbekistan events whose names look like hackathons, ideathons, CTFs or competitions and are in Tashkent
   - **Telegram** public previews of @startupchoyxona, @startup_choyxona, @startupbaseuz and @hackathoncy: posts from the last 45 days that mention a hackathon or competition and no other city
2. Writes `events.json` and commits it if anything changed.
3. Publishes `main` to the `gh-pages` branch, which GitHub Pages serves.

The page shows the hand-checked events in `index.html` and adds anything new from `events.json`, skipping duplicates.

The fetcher only finds what these sources publish. Telegram posts are free text, so they appear as a feed of posts rather than as dated events.
