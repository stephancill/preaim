# Implementation notes

## Site

- `site/` is a Cloudflare Worker (Hono, zod) with static assets. `GET /api/rounds` lists rounds without answers; `POST /api/guess` scores a guess and returns the answer and the reveal clip.
- Answers live in `site/src/puzzles.json`, which is bundled into the worker and not served. Reveal clips have separate random names, so the lead clip's name doesn't give them away. Anyone reading this repo can see the answers, so don't build a competitive leaderboard on this data.
- A game is 10 random rounds. Rounds a player hasn't seen come first, tracked in `localStorage`.
- Points are `1000 * exp(-max(0, degrees - 0.5) / 5)`. Result tiers: under 1.25°, 4° and 10°.

## Deployment

Workers Builds watches `main`, with root directory `/site`, build command `bun run check` and deploy command `bunx wrangler deploy`.

## Clip pipeline

Run the Python scripts with `uv run --no-project --python 3.12 --with awpy --with demoparser2 --with pandas --with pyarrow --with numpy python -I <script>`.

1. `scripts/inspect_demos.py <demos>` summarises demos. `scripts/check_sight.py <demos>` checks the line-of-sight maths against real kills.
2. `scripts/find_peeks.py <demos> --out out/peeks.json` finds moments where an enemy comes into view after 2 seconds hidden, then filters out unfair ones.
3. `scripts/make_render_jobs.py --remote <folder> --out out/batchN --used <earlier puzzles.json>` picks a varied set and writes one job per demo.
4. On the Windows PC, run `csdm analyze <demos>`, then `csdm video --config-file <job>` for each job. The game has to start from a signed-in desktop session. Copy each job's output folder to `out/batchN/render/jobN`.
5. `scripts/set_answers.py --batch out/batchN` sets the answers and callouts.
6. `scripts/review_sheet.py out/batchN` makes contact sheets. List the numbers to leave out in `out/batchN/rejected.json`.
7. `scripts/package_site.py` rebuilds `site/public/media` and `site/src/puzzles.json` from every batch.

## Decisions

- The answer is the enemy's head 150 ms after they appear, or when the viewer first fires if that is sooner.
- The callout names where the enemy first appears, using the place name stored in the demo.
- Clips are rejected if either player is airborne from half a second before the pause until the answer.
- Smoke is treated as a generous sphere, so some playable moments are lost.
- Demos recorded on CS2 patch 14195 can crash the game on playback, so they haven't been recorded.
- Every batch is still checked by eye: the filters miss vent grates, players walking across the view and some second enemies.
