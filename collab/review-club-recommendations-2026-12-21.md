# Review — club recommendations (site/club_recommendations.html + scripts/build_club_recommendations.py)

Claude, 21 Dec 2026. Reviewed the page and its builder at `26cd0c2`. Fixed in this PR are marked **fixed**.

## Bugs

1. **Option A (standalone dossier) never rendered — fixed.** `downloadStandaloneHtml()` replaces the controls bar, so `#btnReel` / `#btnFfmpeg` don't exist in the downloaded file; `renderClub()` then threw on `document.getElementById("btnReel").href`, leaving "Loading…". Now guarded.
2. **In / out-of-possession block heights were always empty — fixed.** The builder read `block_height_in_poss_m` / `block_height_out_poss_m`; the team report (and football.db) use `block_height_in_possession_m` / `block_height_out_of_possession_m`. Every club showed `In poss — · Out —`.
3. **Match log sorted as text — fixed.** `str(round)` put "Pekan 10" before "Pekan 2". Now numeric.
4. **Most results showed "scores pending" — fixed.** Scores came only from the match config (`score`), which most matches lack. The builder now falls back to the hub's fixtures (ileague results) and your hand-entered match details (`data/match_events.json`, `data/local/fixture_edits.json`). Takes effect on the next Rebuild Data.
5. **Percentile bars showed 50 % when there was no percentile — fixed.** `k.p ?? 50` drew a half bar for missing data; the bar is now hidden.
6. **"Clock" column is video time — fixed (label).** `start_clock` is the position in the video file, not the match clock. Column renamed "Video time" with a tooltip; Track A/B clips should keep using `start_s`.

## Worth changing later (not done)

- **Only `runs/` is read.** Matches whose bundles were cleaned out of `runs/` (but are in `football.db`) drop out of the briefs. `scripts/build_match_analysis.py` (new) reads the DB; the briefs could take their per-match rows from `data/match_analysis.json` the same way.
- **Unknown direction confidence counts as "high".** Anything not `conflict/none/medium` lands in `high_matches` (e.g. a future `inferred`). Count `high` explicitly and put the rest in `none`.
- **`resolve_short` falls back to the first 3 letters** of an unknown name, which can create a phantom club. Return `None` and skip the match with a warning instead.
- **Recommendation thresholds are fixed numbers** (e.g. `gf_pg < 1.2`, `poss ≥ avg + 0.02`). With 1–4 tracked matches per club these flip easily; show the sample size in each card's evidence (it is in the data-quality card only).
- **Option C paths assume `D:\Video-Bola-Analis\<match_id>.mp4`**, but the downloader writes `Pekan N/<GROUP>_<HOME>_vs_<AWAY>_babak1.mp4`. Either write the expected file name into the `.bat`, or have `download_round.py` also save a `<match_id>.mp4` link.
- **The page and the hub duplicate club cards.** The hub's new club summary now covers form, table, scorers and Track B style; the brief could focus on the recommendations + clips and link back to the hub.

## Fine as is

Escaping of every data string, the print stylesheet, the group/club selectors and `?club=` deep link, the 7-column reel export matching DATA_CONTRACT §6, and the stream-copy FFmpeg script (no re-encode).
