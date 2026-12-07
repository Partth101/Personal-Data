# Job Automation

Finds every new AI/ML job across about 23,000 company job boards (Greenhouse, Lever, Ashby) plus
Indeed (which adds Workday and big-company career sites), and applies with the **Jobright** Chrome
extension. Each job is listed once: later fetches skip what an earlier fetch already listed. Two ways to use it:

| Mode | Command | What happens |
|---|---|---|
| **Unattended** (nightly) | `./jobs nightly` (scheduled at 3am) | Fetches jobs, then 30 at a time: opens each application form, Jobright autofills it, clicks **Submit**, confirms it went through, closes Chrome, next 30. |
| **Manual** (whenever you want) | `./jobs list` → `./jobs open 1` | Opens 30 forms in Chrome with Jobright autofill started. **You** review and submit. After a night run, only the jobs the night run could not submit are left here. |

> **The unattended mode submits real applications in your name, unreviewed.** It only submits when
> Jobright reports every required field filled and the site shows a confirmation, and it screenshots
> every form before Submit. But wrong answers by Jobright go out as-is. Read the screenshots for the
> first few nights. **Never schedule it on two machines at once** (each keeps its own submitted list,
> so both would apply to the same jobs).

Primary target: **Ubuntu 22.04 / 24.04 desktop** (also works on macOS).

---

## Contents
- [0. Setup checklist (for an agent, e.g. OpenClaw)](#0-setup-checklist-for-an-agent-eg-openclaw)
- [1. Install on Ubuntu](#1-install-on-ubuntu)
- [2. One-time Jobright setup (human)](#2-one-time-jobright-setup-human)
- [3. Test it (dry run)](#3-test-it-dry-run)
- [4. Turn on the nightly run](#4-turn-on-the-nightly-run)
- [5. Ubuntu power and lock settings (required for the nightly run)](#5-ubuntu-power-and-lock-settings-required-for-the-nightly-run)
- [6. Daily use](#6-daily-use)
- [7. How the unattended run decides](#7-how-the-unattended-run-decides)
- [8. Files and output](#8-files-and-output)
- [9. Customize your search](#9-customize-your-search)
- [10. All commands](#10-all-commands)
- [11. Troubleshooting](#11-troubleshooting)
- [12. How it works (internals)](#12-how-it-works-internals)

---

## 0. Setup checklist (for an agent, e.g. OpenClaw)

Run these **in a terminal inside the logged-in Ubuntu desktop session** (not over plain SSH: Chrome
needs the display). Steps marked **HUMAN** need the person at the keyboard; stop and ask them.

```bash
# 1. system packages (sudo)
sudo apt update && sudo apt install -y git python3 python3-venv rsync wget libnotify-bin
wget -q https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb -O /tmp/chrome.deb
sudo apt install -y /tmp/chrome.deb                      # Google Chrome (NOT the snap Chromium)

# 2. code
git clone https://github.com/Partth101/Personal-Data.git ~/Personal-Data
cd ~/Personal-Data/job-automation
chmod +x jobs setup.sh && ./setup.sh                     # Python venv + Playwright

# 3. HUMAN: one-time Jobright install + login (section 2)
./jobs open 1                                            # opens Chrome on the Jobright store page, then exits
#    -> person installs Jobright, pins it, logs in to Jobright (and optionally to Chrome)
./jobs doctor                                            # must show "Jobright: installed"

# 4. fetch + dry run (no submissions), check the result
./jobs fetch                                             # ~10-20 min, writes output/batches/*.txt
./jobs auto --dry-run --limit 10                         # first 10 jobs, nothing is submitted
./jobs last                                              # expect most jobs as "would-submit [Jobright N/N]"

# 5. power settings so the laptop stays awake overnight (section 5)
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'nothing'
gsettings set org.gnome.desktop.session idle-delay 0
gsettings set org.gnome.desktop.screensaver lock-enabled false
#    lid: HUMAN decides; either keep the lid open or set HandleLidSwitchExternalPower=ignore (section 5)

# 6. HUMAN confirms, then schedule (submits for real every night from now on)
./jobs schedule 03:00
./jobs schedule status
```

**Expected results:**
- `./jobs doctor` shows Chrome found, `Jobright: installed`, a Display value (not `NONE`), `rsync` present.
- In the dry run, roughly 60–80% of jobs end as `would-submit`. The rest are `needs-you` with a reason
  (CAPTCHA, `Jobright filled 12/13`, no Submit button…). That is normal.
- If **every** job says `Jobright button never appeared`, Jobright is not logged in: redo step 3.

Things an agent must **not** do: auto-submit without the human's go-ahead, run the schedule on a second
machine, copy the person's everyday Chrome profile into `~/.jobright-chrome` (see 11.2), or try to solve
CAPTCHAs.

---

## 1. Install on Ubuntu

```bash
sudo apt update
sudo apt install -y git python3 python3-venv rsync wget libnotify-bin
wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
sudo apt install -y ./google-chrome-stable_current_amd64.deb
```

Use **Google Chrome from the `.deb`**. The snap Chromium that Ubuntu offers can't use profile folders
in hidden directories like `~/.jobright-chrome`, and the Chrome Web Store (Jobright) works best in Chrome.

```bash
git clone https://github.com/Partth101/Personal-Data.git ~/Personal-Data
cd ~/Personal-Data/job-automation
./setup.sh
```

`setup.sh` creates `.venv/` with Playwright (it drives your installed Chrome, no extra browser download)
and warns if `rsync` or a desktop display is missing. Python 3.10+ is needed (Ubuntu 22.04 has 3.10, 24.04 has 3.12).

---

## 2. One-time Jobright setup (human)

The tool uses **its own Chrome profile** (`~/.jobright-chrome`), separate from your everyday Chrome.
Chrome 136+ refuses remote control of your normal profile, so this is required.

1. `./jobs open 1` (if there are no batches yet it still opens Chrome; or run `./jobs fetch` first).
   On the first run a **new Chrome window** opens on the Chrome Web Store's Jobright page and the
   command stops with instructions.
2. In **that window**:
   - *(Recommended)* sign in to Chrome (profile icon, top right).
   - Install **Jobright** (*Add to Chrome*): https://chromewebstore.google.com/search/jobright
   - Pin it (puzzle icon → pin).
   - Click the Jobright icon and **log in to your Jobright account**. Your resume, profile and
     standard answers in Jobright are what gets filled in, so make sure they're complete and correct
     (work authorization, sponsorship, salary, location, EEO answers).
3. `./jobs doctor` → `Jobright: installed`.

The unattended run uses a **copy** of this profile (`~/.jobright-chrome-auto`, port 9223), re-synced at
the start of every run, so it is never disturbed by tabs you have open, and a fresh Jobright login
here carries over automatically. No passwords or Jobright credentials are stored in this repo.

---

## 3. Test it (dry run)

```bash
./jobs fetch               # last 24h of jobs -> output/batches/1.txt, 2.txt, ... (30 each)
./jobs auto --dry-run      # does everything except clicking Submit
./jobs last                # summary
```

A Chrome window opens and works through the forms one tab at a time (about 30–60 s per job). Don't
use that window while it runs. Check:
- `output/last_run.md`: every job with `would-submit` or `needs-you` and the reason.
- `output/runs/<date>/shots/*.jpg`: a full-page screenshot of each form as it would be submitted.
  Look at a few: are the answers right?

To test on just a few jobs: `./jobs auto --dry-run --limit 10` (the other jobs are left untouched).

---

## 4. Turn on the nightly run

```bash
./jobs schedule 03:00      # run from a terminal in the desktop session
./jobs schedule status
./jobs schedule off        # stop it
```

On Ubuntu this installs a **systemd user timer** (`~/.config/systemd/user/job-automation-nightly.{timer,service}`)
that runs `./jobs nightly`: fetch, then `./jobs auto` (submitting), with sleep blocked via
`systemd-inhibit` while it runs, and a desktop notification at the end. The display variables
(`DISPLAY`, `WAYLAND_DISPLAY`, `XAUTHORITY`, …) of the session you ran it from are written into the
service, which is why it must be run from the desktop, not SSH. **Re-run `./jobs schedule 03:00` if you
switch between Wayland and Xorg, or the display number changes.**

Cap the number of submissions per night, if you want, by editing the service:
`ExecStart=…/jobs nightly --max-submits 100`, then `systemctl --user daemon-reload`.

Run it once right now without waiting (submits for real):
`systemctl --user start job-automation-nightly.service` and watch `tail -f output/logs/nightly_$(date +%F).log`.

A full night with ~400 jobs takes roughly 3–4 hours (fetch 10–20 min + ~30 s per job).

---

## 5. Ubuntu power and lock settings (required for the nightly run)

The timer only fires if the laptop is **on, logged in, and awake** at 3am. A suspended laptop
skips the run (the timer does not catch up later).

```bash
# never suspend when plugged in
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'nothing'
# don't blank or lock the screen (Jobright fills reliably only in a visible, rendering tab)
gsettings set org.gnome.desktop.session idle-delay 0
gsettings set org.gnome.desktop.screensaver lock-enabled false
```

- **Keep it plugged in.**
- **Lid:** either leave the lid open, or make a closed lid not suspend on AC power:
  `sudo nano /etc/systemd/logind.conf` → set `HandleLidSwitchExternalPower=ignore` (and
  `HandleLidSwitchDocked=ignore`) → `sudo systemctl restart systemd-logind` (this logs you out on some systems).
  With the lid closed and no external monitor, Chrome may stop rendering; test it with a dry run first.
- **Stay logged in.** At the login screen there is no desktop session, so Chrome can't open.
  (Ubuntu auto-login: Settings → Users → Automatic Login. With auto-login the GNOME keyring may stay
  locked and Chrome can show an "unlock keyring" prompt that blocks the run; see 11.6.)
- Undo later: `gsettings reset org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type`, and the same for the others.

---

## 6. Daily use

**Morning after a night run**
```bash
./jobs last               # what was submitted, what's left, and why
./jobs list               # only the jobs left for you
./jobs open 1             # manual: open them in Chrome with Jobright autofill, you submit
./jobs open 2 ...
./jobs applied 30         # the last 30 confirmed submissions
```

**Purely manual (no night run)**: the same as always:
```bash
./jobs fetch
./jobs open 1
```

Jobs that were submitted are recorded in `output/applied.csv`; `./jobs fetch` and `./jobs auto` skip
them from then on, so you never get them again. Every job a fetch lists is also recorded in
`output/seen.csv`, so the next day's fetch only shows new ones. Links a night run left unsubmitted are
saved to `output/history/unapplied_before_<date>.txt` before the next fetch replaces the batches.

---

## 7. How the unattended run decides

For each job (one tab in front at a time, so React forms and resume uploads register properly):

1. Open the form (Lever `/apply`, Ashby `/application`; otherwise click the page's Apply button).
2. Click Jobright's **Autofill** button (refresh up to 3 times if the widget hasn't loaded).
3. Wait until Jobright's side panel shows **`N/N required fields filled`** and the form stops changing
   (max ~75 s).
4. Decide:

| Result | When | You see |
|---|---|---|
| **submitted** | Jobright says all required fields filled, no visible CAPTCHA, Submit clicked, and a confirmation appears (URL `/confirmation`, `/thanks`, … or "Thank you for applying / application received") | Removed from batches, logged in `applied.csv` |
| **needs-you** | visible CAPTCHA · Jobright filled fewer than all required (`12/13`) · no Jobright button · no Submit button · email verification code requested · no confirmation within 25 s after Submit · Workday · page didn't load | Stays in `./jobs list` with the reason in the summary |

5. After every 30 jobs, all tabs are closed and the unattended Chrome is quit, then a fresh one starts
   for the next 30 (keeps memory flat: ~5 GB for 30 tabs).
6. If Jobright appears on **none** of the forms in a group, the run stops early ("Jobright is probably
   logged out") instead of wasting the night.

A form that got "no confirmation" may in rare cases have been submitted anyway (slow site). Its
screenshot is in `shots/`; check the company's email before re-applying.

---

## 8. Files and output

```
job-automation/
├── jobs                    entry point (bash)
├── setup.sh                one-time install
├── config.json             hours / batch size / US-only / H-1B ordering
├── data/companies.txt      ~23k job boards (ats slug)
├── data/h1b_sponsors.csv   H-1B sponsor tags (USCIS FY2026)
├── src/fetch_jobs.py       ./jobs fetch
├── src/fetch_indeed.py     ./jobs fetch, second source: Indeed (via python-jobspy)
├── src/title_filter.py     which job titles to keep (AI/ML/DS/GenAI/FDE)
├── src/eligibility.py      drops jobs needing US citizenship / green card / clearance, or with no sponsorship
├── src/open_batch.py       ./jobs open   (manual)
├── src/auto_apply.py       ./jobs auto   (unattended)
└── output/                 (git-ignored, created at runtime)
    ├── batches/N.txt       30 links each; after a night run only the leftovers
    ├── jobs_latest.md      readable list of the last fetch
    ├── skim.txt            generic presales roles to eyeball (never batched / auto-applied)
    ├── excluded.md         jobs dropped by the description check, with the sentence that ruled them out
    ├── other/N.txt         Indeed jobs on Workday / company career sites: apply by hand, never auto
    ├── seen.csv            every job any fetch listed (so the next fetch shows only new ones)
    ├── discovered_companies.txt  boards found through Indeed, scanned like data/companies.txt
    ├── applied.csv         every confirmed submission (date, url, note)
    ├── last_run.md         summary of the last unattended run
    ├── runs/<date>/        summary.md + shots/NNN.jpg (form right before Submit)
    └── logs/               nightly_<date>.log, scheduler.log
```

Chrome profiles: `~/.jobright-chrome` (manual, port 9222) and `~/.jobright-chrome-auto`
(unattended copy, port 9223).

---

## 9. Customize your search

**Which titles are kept** is decided by `src/title_filter.py`:

- `INCLUDE`: keep a title containing any of these as a whole word or phrase (`"ML"` doesn't match "HTML").
  It covers AI/ML/GenAI, data science and research, forward-deployed / solutions roles, document AI /
  information extraction, and clinical / health data engineering, including
  newer titles like Inference, RL, Post-training, Evals, Perception, Decision Scientist and Member of Technical Staff.
- `HARD_EXCLUDE`: always drop (whole words): managers and directors, sales and recruiting, legal, interns,
  new-grad roles and fellowships, support and front-desk agents, and AI-training gig work.
- Words that can mean several things (`Agent`, `Field Engineer`, `Sales Engineer`) only count when the
  title also has an AI signal or an engineering word.
- `Consultant` titles count only with an AI word ("Senior Consultant, GenAI" yes, "Senior Consultant" no).
- Generic Solutions/Sales Engineer roles with no AI word go to `output/skim.txt` and the bottom of
  `jobs_latest.md`, never into the batches.

**Which jobs are dropped for eligibility** is decided by `src/eligibility.py`, from the job description
(Lever and Ashby send it with the job list; for Greenhouse `./jobs fetch` asks for each remaining job's
description, about one extra minute). A job is dropped when a sentence says it:

- needs **US citizenship, permanent residency / a green card**, or **"US person"** status;
- needs a **security clearance** (active / Top Secret / TS/SCI / polygraph; in practice US citizens only),
  unless the sentence calls it preferred or a plus;
- offers **no visa sponsorship**: "unable to sponsor", "not eligible for visa sponsorship", "must be
  authorized to work … without sponsorship now or in the future", "temporary visas … are not eligible".

It matches phrases within one sentence, so equal-opportunity text ("without regard to … citizenship
status") and positive lines ("Visa sponsorship is available", "may be eligible for sponsorship") don't
count. Every dropped job is listed in `output/excluded.md` with the sentence that ruled it out. If a
description can't be downloaded, the job is kept. `python3 src/eligibility.py` runs its self-test.

Other settings, in `config.json`:

| Setting | Meaning |
|---|---|
| `hours` | How far back to look (default 72). Jobs an earlier fetch already listed are skipped (`output/seen.csv`), so a daily run still shows only new jobs; the wider window just covers a missed night. `--include-seen` shows everything again. |
| `batch_size` | Links per batch (default 30). |
| `us_only` | `true` keeps US and US-remote jobs only. |
| `h1b_sponsors_first` | `true` puts companies that sponsor H-1B visas first. |
| `exclude_ineligible` | `false` turns the description check above off (default `true`). |

Companies: `data/companies.txt`, one `ats slug` per line, e.g. `greenhouse acme`
(from `https://job-boards.greenhouse.io/acme`), `lever acme`, `ashby acme`. Lever slugs are case-sensitive.

---

## 10. All commands

| Command | What it does |
|---|---|
| `./setup.sh` | One-time install (re-run after `git pull` if `requirements.txt` changed) |
| `./jobs fetch [--hours N] [--h1b-only]` | Get recent jobs → `output/batches/N.txt` (skips already-submitted) |
| `./jobs list` | List current batches |
| `./jobs open N [--background]` | Manual: open batch N, Jobright autofill, you submit |
| `./jobs open path/to/file.txt` | Manual: any file with one URL per line |
| `./jobs auto [--dry-run] [--limit N] [--max-submits N] [--chunk 30] [--reclone]` | Unattended: fill + submit all batches |
| `./jobs nightly [same options as auto]` | fetch + auto with logs (what the timer runs) |
| `./jobs schedule [HH:MM \| off \| status]` | Nightly timer (systemd user timer on Linux, launchd on macOS) |
| `./jobs last` | Summary of the last unattended run |
| `./jobs applied [N]` | Total submitted and the last N |
| `./jobs doctor` | Check Python, Chrome, Jobright, profiles, display, schedule |
| `./jobs stop-chrome` | Close the automation Chromes (your normal Chrome stays open) |
| `./jobs reset-chrome` | Set the manual profile aside and start fresh (11.2) |
| `./jobs validate-companies IN.csv OUT.csv` | Check which boards in a CSV (`ats,slug`) still exist |

---

## 11. Troubleshooting

### 11.1 The nightly run didn't happen
```bash
./jobs schedule status
systemctl --user status job-automation-nightly.service --no-pager
journalctl --user -u job-automation-nightly.service --since yesterday --no-pager | tail -50
ls output/logs/ && tail -50 output/logs/nightly_$(date +%F).log
```
- Laptop was suspended / at the login screen → section 5.
- `Missing X server or $DISPLAY` / Chrome didn't open → re-run `./jobs schedule 03:00` from a terminal
  on the desktop (it captures the current display variables).

### 11.2 Every job says "Jobright button never appeared" / run "STOPPED EARLY"
Jobright is logged out or missing in the unattended profile.
```bash
./jobs doctor              # "Jobright: NOT installed" ?
./jobs open 1              # log in to Jobright in that window (or install it again)
./jobs auto --reclone --dry-run   # fresh copy of the fixed profile, then test
```
If the manual Chrome itself opens signed out with no extensions: `./jobs reset-chrome`, then repeat
section 2. **Don't copy your everyday Chrome profile into `~/.jobright-chrome`**: Chrome detects copied
profiles, marks extensions as corrupted and signs you out (sometimes days later).

### 11.3 Many jobs are `needs-you`
Read the reasons in `./jobs last`:
- `CAPTCHA`: the site showed a challenge. Do those by hand; the tool never tries to solve CAPTCHAs.
- `Jobright filled 12/13`: a question Jobright couldn't answer. Add the answer to your Jobright profile.
- `no confirmation seen`: check the screenshot; usually a validation error.
- `asks for an email verification code`: Greenhouse sometimes emails a code; do it by hand.

### 11.4 It hangs at "connect" / Playwright timeout
A frozen tab in that Chrome blocks the connection. `./jobs stop-chrome`, then run again. (The
unattended run already restarts its own Chrome for every group of 30.)

### 11.5 "Chrome did not open debug port 9222/9223"
```bash
./jobs stop-chrome
ss -ltnp | grep -E '9222|9223'        # something else on the port?
JOBRIGHT_CDP_PORT=9333 ./jobs open 1  # manual on another port
JOBRIGHT_AUTO_CDP_PORT=9334 ./jobs auto --dry-run
```

### 11.6 Chrome asks to unlock the keyring
With Ubuntu auto-login, the GNOME login keyring isn't unlocked, and Chrome pops up a password prompt
that blocks the run. Options: log in with your password normally (keyring unlocks), or in *Passwords and
Keys* (seahorse) change the "Login" keyring password to empty (less secure). Do not switch the profile
to `--password-store=basic` after setup: the saved logins would become unreadable.

### 11.7 Fields look filled but the site says "required" / resume failed
The tab wasn't visible while filling. Don't use the unattended Chrome window while it runs, don't
minimize it, and keep screen blanking/lock off (section 5). For slow sites in manual mode:
`JOBRIGHT_FILL_MAX_S=60 ./jobs open 1`.

### 11.8 Wayland
Ubuntu's default GNOME on Wayland runs Chrome through XWayland, which works. If the window never shows
up, log in with "Ubuntu on Xorg" (gear icon on the login screen) and re-run `./jobs schedule 03:00`.

### 11.9 Other
- `./setup.sh` can't create a virtualenv → `sudo apt install python3-venv`.
- `permission denied: ./jobs` → `chmod +x jobs setup.sh`.
- `./jobs fetch` finds very few jobs → check the `Indeed:` lines in its output (if it says "skipped", re-run `./setup.sh`), or add terms to `INCLUDE` in `src/title_filter.py`. To backfill once after a break: `./jobs fetch --hours 168` (seen jobs still won't repeat).
- Chrome not found → install the `.deb` (section 1) or `export CHROME_PATH=/path/to/chrome`.

---

## 12. How it works (internals)

**`./jobs fetch`** (`src/fetch_jobs.py`, Python stdlib only) asks each company's **public job-board API**
for open jobs (Greenhouse `boards-api.greenhouse.io/v1/boards/<slug>/jobs`, Lever
`api.lever.co/v0/postings/<slug>`, Ashby `api.ashbyhq.com/posting-api/job-board/<slug>`), keeps jobs posted
within `hours` whose title passes `src/title_filter.py` (tier-2 generic presales go to `output/skim.txt`), US-only if set, not already in
`output/applied.csv` or `output/seen.csv`; de-duplicates, sorts newest first, writes batches of 30.

Then (`src/fetch_indeed.py`, `"indeed": true` in `config.json`, skip with `--no-indeed`) it runs ~18 AI/ML
searches on Indeed through the open-source `python-jobspy` library, follows short/tracking links to the
real job page, and applies the same title filter. Indeed jobs on Greenhouse/Lever/Ashby join the normal
batches, and their board is added to `output/discovered_companies.txt` so the main scan covers it from
then on. Jobs on Workday, iCIMS, Avature, Oracle, Google/Amazon/Microsoft/Apple career sites etc. go to
`output/other/N.txt` and a section of `jobs_latest.md`: open them with `./jobs open output/other/1.txt`.
They are **never** put in the unattended batches (Workday needs an account per company; other sites are
untested). LinkedIn is not used: it blocks unauthenticated scraping after ~10 results.

**`./jobs open N`** (`src/open_batch.py`, Playwright over the Chrome DevTools Protocol): starts/reuses
Chrome with `--remote-debugging-port=9222 --user-data-dir=~/.jobright-chrome`, opens all links, lands on
each form, clicks Jobright autofill one tab at a time, stops. You submit.

**`./jobs auto`** (`src/auto_apply.py`): rsyncs `~/.jobright-chrome` → `~/.jobright-chrome-auto` (no
caches, no open tabs), then for every group of 30: start Chrome on port 9223, open the 30 forms in
parallel, then per tab (in front): Jobright autofill → wait for `N/N required fields filled` (read from
Jobright's panel through its shadow DOM) → checks → screenshot → Submit → wait for confirmation; then
close all tabs and quit Chrome. Submitted URLs go to `applied.csv`; the batches are rewritten with
the leftovers.

Workday is skipped (it needs a separate account per company).

**Environment variables** (optional)

| Variable | Default | Purpose |
|---|---|---|
| `CHROME_PATH` | auto-detected | Chrome binary |
| `JOBRIGHT_CHROME_PROFILE` | `~/.jobright-chrome` | Manual profile (and source of the unattended copy) |
| `JOBRIGHT_AUTO_PROFILE` | `~/.jobright-chrome-auto` | Unattended profile |
| `JOBRIGHT_CDP_PORT` / `JOBRIGHT_AUTO_CDP_PORT` | `9222` / `9223` | Debug ports |
| `JOBRIGHT_FILL_MAX_S` | `40` | Manual mode: max seconds per tab fill |
| `JOBRIGHT_MAX_REFRESHES` | `3` | Reloads while waiting for the Jobright widget |

---

### Notes
- For your own job search. Jobright is a third-party product (not affiliated); its UI can change. If
  the panel text `N/N required fields filled` or the `Autofill` button changes, the unattended run will
  leave everything as `needs-you` (safe), and `src/auto_apply.py` (`JR_STATUS_JS`) /
  `src/open_batch.py` (`JOBRIGHT_BUTTON_RE`) need updating. `./jobs open --probe <url>` shows what it finds.
- License: MIT (see `LICENSE`).
