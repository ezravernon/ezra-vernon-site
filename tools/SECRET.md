# The secret section

The "Sign in" button (in the menu on every page; inside "Menu" on phones) opens a password prompt. The right password decrypts
`site/data/secret.json` in the browser and shows a full-screen black section with tabs:
**Summit log** and **Training** (the private training dashboard, see below).
Any new "Section" value used in the Summit Log gets its own tab automatically. The old Dreams, Notes, Wishlist and Gear
sections were removed (Nov 2026), and Thoughts moved to the public `thoughts.html` page (Nov 19, 2026; see tools/THOUGHTS.md);
rows with those Section values are ignored.

## Where the content lives

The content comes from Ezra's private Notion database **Summit Log**
(https://app.notion.com/p/d49a6821dca141bbba1928cd9b0fcc8e, data source `collection://e5bd3954-d98e-42e7-90be-964c5ca33205`).

| Property | Use |
|---|---|
| Name | entry title (peak name) |
| Section | Summit log (or a new value = new tab; Notes / Wishlist / Gear are retired and ignored) |
| Publish | only ticked rows go on the site |
| Date | summit day; also used to match a COROS activity |
| Elevation (m), Range / area, Route, Partners, Conditions, Rating | shown on Summit log entries when filled |
| Dream peak | shows a "Dream peak" badge on the entry |
| Photo keys | managed by Claude, one line per photo: `<id> <key> <WxH> <caption>` |
| page body | the write-up (headings, paragraphs, lists, bold/italic, links) |

Nothing from Notion is committed in plain text. The repo is public; only encrypted output is committed.

## Weekly rotation (done by the Saturday scheduled task, every week, even with no new activities)

1. Query the Summit Log data source for rows with Publish ticked. For each, fetch the page and write
   `tools/secret/entries.json`:
   ```json
   {"entries": [{"name": "...", "section": "Summit log", "date": "2026-08-16", "elevation": 1819,
     "range": "...", "route": "...", "partners": "...", "conditions": "...", "rating": "★★★★",
     "dream": "Tetrahedron Peak", "photo_keys": "<the Photo keys text, as is>", "body_md": "<page content, as is>"}]}
   ```
   Use "" for empty text fields and null for an empty elevation/date. Copy values exactly; don't rewrite Ezra's text.
2. Pull the COROS health data and write `tools/secret/health.json` (format in the docstring of `tools/dashboard.py`):
   - `queryRestingHeartRate` days=91 → `"rhr"` (skip "No data" days)
   - `querySleepOverview` startDate = 90 days ago, endDate = today → `"sleep"`: `[Sleep Score, Daily Sleep in minutes]`
     (use Main Sleep when there is no Daily Sleep line; skip days with score 0 or -1)
   - `querySleepHrv` twice, for the last 14 days in two 7-day ranges → `"hrv"`: `[HRV Avg, normal low, normal high, Baseline]`
     from the **assessment** section only (ignore the raw time series)
   - `queryTrainingLoadAssessment` days=31 → `"load"`: `[Short-Term Load, Long-Term Load, Load Ratio, "Comment"]`
   - `queryFitnessAssessmentOverview` → `"fitness"`: vo2max, level, threshold (e.g. "4:27"), predictions {"5 km": ..., "10 km": ..., "Half marathon": ..., "Marathon": ...}
   - `"pulled"`: today's date. Copy numbers exactly. If a call fails, leave that key out; the dashboard skips it.
   Run `python3 tools/build.py` before the next step, so `site/data/activities.json` is current.
3. `python3 tools/secret.py build` — renders the section, encrypts it with a **new** one-word password,
   and prints `PASSWORD: word` (also in `tools/secret/PASSWORD`).
4. Commit `site/data/secret.json` (and nothing from `tools/secret/`). Report the password at the top of the recap.

Watch stats: for each Summit log entry, the longest outdoor on-foot/ski activity in `tools/coros/activities.tsv`
on the same date is shown as "From the watch" (sport, time, distance, average heart rate).

## Adding photos (in a chat with Claude; Notion photo files can't be downloaded by the cloud update)

1. Ezra sends the photos in a chat and says which entry they belong to.
2. For each: `python3 tools/secret.py add-photo <file> <caption>` — strips EXIF/GPS, resizes to 1800 px, converts to
   WebP, encrypts it with its own random key into `site/data/secret/p/<id>.bin`, and prints the Photo keys line.
3. Append the printed line(s) to that entry's **Photo keys** property in Notion, and commit/push the `.bin` file(s).
   The photo appears at the next weekly rotation (or run the rotation right away and give Ezra the new password).

Photos are only decryptable with keys that live in Notion and inside the encrypted page, so they don't need
re-encrypting when the password changes. To remove a photo: delete its line in Notion and its `.bin` file.

## Security notes

- Page: PBKDF2-SHA256 (600k iterations) -> AES-256-GCM. A wrong password just fails to decrypt; no hash is stored.
- Passwords: 1 word from the EFF long wordlist (`tools/wordlist.txt`, words of 4–8 letters; EFF, CC BY 3.0). Changed from 4 words at Ezra's request (Nov 2026): easy to type, but only about 12 bits, so it keeps casual visitors out rather than a determined attacker. Pasted input is trimmed and lower-cased.
- Old versions of `secret.json` stay in git history; an old password only opens the content as it was that week.
- After unlocking, the page key is kept in `sessionStorage` until the tab closes or "Lock" is pressed.
- `python3 tools/secret.py demo` writes sample entries for testing the layout; never commit a build made from it.

## Training dashboard (the "Training" tab)

Built by `tools/dashboard.py` from `site/data/activities.json` (public) and `tools/secret/health.json` (private, never committed;
pulled fresh from COROS every Saturday, so nothing needs to be kept between weeks). Sections: today's tiles (load ratio, resting HR,
sleep HRV, sleep, VO2max), resting heart rate (13 weeks), sleep HRV with normal band (2 weeks), sleep hours by week, training load
(31 days), weekly volume (12 weeks, hours and running km vs the previous 4-week average), training calendar heatmap with streaks,
personal records (marked New for 7 days), aerobic efficiency (metres per heartbeat on steady runs, with trend), and fitness estimates.
Health numbers only ever appear inside the encrypted page. Fitness estimates are a snapshot (COROS has no history for them).
