A silly idea that I had. One of my friends ho goes by @inmytanks on YouTube sometimes jokingly sometimes semi-seriously talks about being the "hardest worki8ng fish streamer".
But... is he?

Idea: starting from a list of fish streamers on youtube,
check in the last xx days (configurable) what the leaderboard looks like for:
1. most streams done
2. longest total streaming time
3. longest single stream

I expect more details will be needed.

Further ideas:
1. See how the trend changes over time, like looking over 6 months with a 7day moving average
2. Producing visuals, including maybe channel logos
3. Making it able to be served over the web (static files for safety i guess)

## Running it

1. Put a YouTube Data API v3 key in `.env` as `YOUTUBE_API_KEY=...` (gitignored).
2. List channel handles in `channels.yaml`.
3. `python3 fetch.py --days 180` fetches streams, prints leaderboards, and writes
   `docs/data.js` + `docs/logos/`.
4. Open `docs/index.html` in a browser (works from `file://`), or serve the `docs/`
   folder from any static host.

A run over 8 channels × 180 days uses roughly 50 of the 10,000 daily API units.

## Publishing

The site is served by GitHub Pages from `docs/` on `main`. `publish.sh` refreshes
the data, re-renders the link-preview image (`docs/og.png`, from `tools/og-card.html`
via headless Chrome), commits `docs/` if it changed, and pushes. A cron job on the local
machine runs it daily at 6am and logs to `publish.log`.
