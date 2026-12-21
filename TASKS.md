# Tasks

Status board. `[ ]` open · `[~]` in progress · `[x]` done. Owner in **bold**.

## Track A — Manual tagging (Claude)
- [x] **Claude** — Pitchside Tagger v1 (pass/cross/shot, xG, xA, shot map, pass map, hot areas, CSV export)
- [x] **Claude** — xG model fitted on StatsBomb open data → `src/xg_model.py`
- [x] **Claude** — Tagger v2: xT + progressive passes + passes into box; receiver # + pass network; defensive events (tackle, interception, recovery, clearance, foul) → PPDA, field tilt; xG race chart; lineups
- [x] **Claude** — xT grid fitted on StatsBomb open data → `src/xt_model.py`, `models/xt_grid.json`, `scripts/fit_xt.py`
- [x] **Claude** — `src/download_match.py` (yt-dlp, 720p H.264, optional start/end)
- [ ] **Rizki** — download the match with `src/download_match.py`, tag the first 15 minutes, export CSV to `data/`
- [x] **Claude** — fixes from ChatGPT's review (xT refit, storage errors, xA, import validation, xG precision, PPDA label)
- [x] **Claude** — `DATA_CONTRACT.md` (shared format for both tracks)
- [x] **Claude** — downloader v2: 30 fps cap, trim without re-encode, disk check, JS runtime, `--crop auto`
- [x] **Claude** — `src/club_db.py` local club/player/match database; Tagger "Load from file" for lineups
- [x] **Claude** — ChatGPT review round 2: xT play_pattern, match_id, video_seconds, downloader path, storage/assist edge cases, contract (extra-time, tolerance)
- [x] **Claude** — no-terminal downloader GUI (`src/download_gui.pyw` + `Unduh Video.bat`) with Full / Babak Pertama / Babak Kedua
- [x] **Claude** — Tagger v3: moment reels (per-player / team-attack / team-defence), confidence flags (unmarked→review→wrong→ok, `review` CSV column), telestration, lineup quick-pick chips
- [x] **Claude** — Track B cut-list importer in the reel ("Imported (Track B)"): 7-col contract, `label`=confidence, one file per track, multi-load
- [x] **Claude** — local JSON club/player DB: `data/clubs.json` + `src/export_squads.py` + Tagger "Load squads JSON" / "From squads" lineup loader (no cloud)
- [ ] **both** — run Track B `build_player_moments.py` on the 20-min CSV, import the per-track cut-lists into the reel, check player-near-ball and label usefulness
- [x] **Claude** — scraped all 23 Liga Nusantara clubs / 660 players from ileague.id into `data/clubs.json` (`scripts/build_clubs_json.py`)
- [x] **Claude** — League Hub web app (`hub/`): standings, fixtures, clubs, squads, player search, scorers + import-a-Tagger-CSV analysis (score/xG/shot map), `scripts/build_hub_data.py`
- [ ] **Claude** — refresh hub data as the season goes (re-scrape standings/fixtures/scorers); add W/D/L if ileague ever exposes it
- [ ] **Claude** — check the first real CSV: tagging speed, missing receivers, any stat that looks off
- [ ] **Claude** — match report page from a finished CSV (one shareable page per match)
- [ ] **Claude** — export to SPADL so socceraction (VAEP) and mplsoccer work on our data
- [x] **Claude** — Hub: Sofascore-style match stats in Edit match (+ paste reader EN/ID), match page "your stats vs Track B / Tagger", sources strip (21 Dec)
- [x] **Claude** — `scripts/build_match_analysis.py`: possession by area, passing, attacking, defending, GK proxies from football.db (21 Dec)
- [x] **Claude** — Hub: club season summary, GK-first squads, former players, scouting matchup summary, Analysis/Status filters for all groups; `site/matchday_review.html` (21 Dec)
- [ ] **Rizki** — enter Sofascore stats for a few Track B matches, then check the "Seen / Share gap" columns to see which Track B counts hold up

## Track B — Automatic tracking (ChatGPT, review by Claude)
- [!] **Performance** — local full-match tracking is too slow on the laptop (39 min for 60 s; hung twice). Move heavy CV to Colab; keep local runs to short clips. See DECISIONS.
- [x] **Rizki** — Git installed on D:\Codingan\Git
- [~] **Rizki** — Python 3.10 env on D:, PyTorch cu118, ultralytics — CUDA must report True
- [ ] **Rizki** — download roboflow/sports models (players, ball, pitch) into `data/`
- [ ] **ChatGPT** — review `DATA_CONTRACT.md`, then Automatic Tracking v1 on `test20.mp4` (branch `track-b/...`)
- [ ] **ChatGPT** — run PLAYER_TRACKING and RADAR on a 720p clip
- [ ] **ChatGPT** — export per-frame player positions (metres, per team) to CSV
- [ ] **Claude** — review the export script; heatmaps via `src/heatmap_from_positions.py`
- [ ] **both** — camera-state filter so close-ups/replays don't poison pitch mapping
- [ ] **later** — try SoccerNet ball-action spotting (lRomul/ballaction-spotting) to pre-fill passes automatically; humans fix the rest

## Open questions
- Which competitions should the xG/xT models eventually be refit on? Indonesian league data isn't public; StatsBomb open data is the best free proxy for now.

## Done 2026-12-21 — shot detail, xA, ratings, reports, post cards
- Tagger: shot outcomes goal / saved / blocked / off the line / wide / over / woodwork / own goal; goal-mouth spot, ball end point and keeper position per shot; Situation on passes (corner, free kick, throw-in, goal kick) and shots (from corner, other set piece). New CSV columns `goal_y, goal_z, gk_x, gk_y` (DATA_CONTRACT §4).
- Track B (`build_match_analysis.py`): xG per shot, shot-assist xA, key passes, pass value (xT), xG faced, data grade good/partial/weak, video links.
- Hub: Tagger shot detail + set pieces + player table on match/analysis pages; Track B chances card with video links; player match ratings and player of the match; season trends on club pages; Analysis → League styles; Status pipeline (video / ran on / reviewed); opponent report (EN/ID, download as HTML); post cards (result, stats, shot map, zone control, player of the match, preview, opponent profile; 1080×1350 or 1080×1080; caption).

## Rizki
- Re-import Tagger CSVs in the Hub (Analysis → Imports) so older matches get players, xA, set pieces and shot detail.
- Run Rebuild Data.bat so match_analysis.json gets xG / xA / grades.

## Done 2026-12-22 — Player Trace Lab ideas, in the Tagger
- **Clips tab**: clip library (manual In `[` / Out `]`, moments switched on in Moments, tagged or Track B); clips remember their video file, so playlists can mix matches (the Tagger asks for the next file and carries on). Playlists with order, play, export settings (title cards, sound, 720p/1080p, corner text). Library export/import (JSON).
- **Drawing on paused frames**: telestrate now has arrow, run, line, player ring, circle, zone, spotlight, pen and text; *Save to clip* attaches the drawing with a pause time, and playback freezes there with the drawing. Fixed the telestrate stage being 0 px wide.
- **MP4 export**: ⏺ Record in the browser (real time, MP4 where the browser supports it, else WebM) and ⤓ Laptop render — a `.render.json` job for `scripts/render_clips.py` / **Render Klip.bat** (ffmpeg, full quality, AAC sound).
- **Board tab**: tactics board with formations (numbers from the line-up), drag players, pass / run / dribble arrows, zones, pen, text, steps + animation, PNG and video export, positions from a paused video frame (Track B replay file `site/replay/<match>.json`, with half-file offset from the match config), player's-eye view (3D from the selected player, looking at the ball).

## Done 2026-12-22 — story mode, timeline, tracking overlay
- **Story mode** (telestrate): marking lines, free player (red circle + gap line + label), player tag, soft glow with dimming, caption card (number, title, text, takeaway bar), signature ("Analyst by …") on recordings, PNGs and laptop renders.
- **Timeline** under the Tagger video: possession strip, passes, losses, shots/goals, defensive actions, "player on screen" (from the tracking overlay), click/drag to jump. Source: your tags, Track B candidates, or both.
- **Tracking overlay on the moving video**: Track B now saves screen positions (`<match>_screen.csv.gz`, DATA_CONTRACT §5b) into the bundle; the Tagger loads the bundle zip directly (no unpacking) and draws rings, labels (shirt numbers from track_map + line-up names), ball, trails, team shape, pitch lines; "→ Board" puts the frame on the tactics board. Half-file offset from the match config. Only matches tracked after this change have the screen file.
