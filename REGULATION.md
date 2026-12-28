# Regulasi Liga Nusantara 2026/27 — what the Hub and the pipeline apply

Source: *Regulasi Liga Nusantara 2026/27* (PSSI / I.League). Everything below only **ranks or warns**:
nothing in the Hub is ever blocked from being saved. Card, line-up and age checks use the match details
and player data you entered, so they are only as complete as that data (each view says how many matches
it is based on).

## Standings (Hub → Standings)

| Rule | Where | How it's applied |
|---|---|---|
| Points 3 / 1 / 0 (Pasal 7 (3)) | live table | as before |
| Tie-breakers (Pasal 7 (4)) | live table | points → **head-to-head among the tied clubs** (points, goal difference, goals; re-applied to the clubs still level) → overall goal difference → goals scored → **fair play** → draw (the ileague order stands in for the draw). A dotted position = level on points; hover it for the criterion used. The "ileague only" view keeps the published order. |
| Fair play (Lampiran 1) | tie-breaker + Analysis → Discipline | yellow 1 · red after a 2nd yellow **3 in total** · direct red 3 · yellow + direct red 4; fewer points rank higher. Only matches with cards in their match details count. |
| 8 besar (Pasal 7 (5), **updated**) | Standings | Sriwijaya FC couldn't take part, so there are 23 clubs: Group A 7 (12 matches each), B and C 8 (14). Top 2 of each group + the **3rd-placed clubs of Groups B and C**; Group A's 3rd doesn't go through. The two 3rds are ranked (points, GD, goals, fair play) to fill the #1 / #2 slots — the update doesn't say which goes where, so that part is an assumption. Shown: marked rows, a "3rd-placed clubs" table and an "If it ended today" X / Y draw (X = 1A, 2B, 2C, 3rd #1; Y = 1C, 1B, 2A, 3rd #2). |
| Withdrawal (Pasal 9) | club field *Withdrew on* | all results of that club are removed from the table (snapshot rounds included) and its row is dropped. |
| Awarded results (Pasal 27–30) | match editor *Result* | label only — enter the awarded score (0–3, or the bigger margin if it was already worse). |

## Discipline (Pasal 52) — Hub → Analysis → Discipline, club overview, next-match card

- Every **2 yellows in different matches** = 1-match ban (4, 6, … again).
- **Red after a 2nd yellow** = 1 match; those two yellows don't count toward the total.
- **Direct red** = 1 match; a yellow earlier in the same match still counts.
- Yellows are wiped from the **8 besar** on (any round not named "Pekan …"); reds are not.
- The ban is served in the club's next fixture, even if that match moves (Pasal 52 (18)).
- Lists: *Suspended for the next match*, *One yellow from a ban*, and *Check: listed while suspended?*
  (a banned player appears in the XI or came on in the match he should have missed).
- Automatic bans only — extra Komdis sanctions aren't modelled.

## Age rules (Pasal 12, 42, Lampiran 3) — need dates of birth

- **U20** = born on/after 1 Jan 2007 · **U23** = born on/after 1 Jan 2004 · otherwise free age (senior).
  Shown as a tag on the Players page, the squad grid and the profile; the Players filter has the categories.
- **Squad** (club → Squad): 18–30 players · max 10 senior · min 5 U20 · min 3 goalkeepers · WNI only.
- **Match** (match page *Age rules*, editor warnings): ≥ 1 U20 in the XI · U20 minutes ≥ 90 (minutes from
  the XI, subs and red cards; a shortfall is added to the next match's requirement) · ≥ 5 U23 in the XI
  (extra U20s count as U23) · ≤ 5 seniors used.
- **Best young player** (Analysis → Scorers → age filter): U23 (U20s included) and U20 boards.

## Top scorer (Pasal 65 (3)) — Analysis → Scorers → From match details

Level on goals: fewer penalties → more assists → the lower total of goal minutes.

## Editor warnings

| Editor | Warnings |
|---|---|
| Player | number outside 1–99 · #1 for a non-goalkeeper (Pasal 39 (6)) · number changed without a transfer (Pasal 39 (7)) · not Indonesian (Pasal 12 (2)) · joined outside the registration windows 30 Sep–10 Nov and 7–11 Dec 2026 (Pasal 11) · an 11th senior in the squad |
| Transfer | date outside the windows · more than 3 clubs registered or a 3rd club played for in one season (Pasal 14 (3)) |
| Match | bench > 10 · more than 5 subs (6 after extra time; a head-injury sub is extra) · more than 3 in-play sub windows (45'/46' count as half-time) · a sub who isn't on the bench list · the age quotas above |
| Match (knockout) | *after extra time* and *penalties* fields, shown on the match page and the fixture row |

## Track B / Tagger

- OCR shirt numbers outside **1–99** (or with a leading zero) are dropped everywhere the track map is read
  (`scripts/number_fixes.py`); the Tagger's Fix numbers tab ignores them too and only accepts 1–99.
- Fix numbers warns when a **#1** track isn't a goalkeeper, or a track looks like a referee.
- Track A in Fix numbers = the matchday squad: 11 starters + up to 10 subs (Pasal 42).
- Extra time (2 × 15', Pasal 24) was already supported: periods 3 and 4 plus `home_dir_et1` in the config,
  ET1 / ET2 in the Tagger.
- Kick-off times are **WIB (UTC+7)** (Pasal 23 (4)); the Hub labels them.

## Not modelled

Fines, ticketing, media and commercial rules; officials' cards; Komdis decisions. Note Pasal 63 (6) and 56 (7):
match video can't be published without I.League approval — keep analysis clips internal and use graphics or
stills for anything public.
