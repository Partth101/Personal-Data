# Job Batch Apply

Find every AI/ML job posted in the last 24 hours across about 23,000 company job boards
(Greenhouse, Lever and Ashby), split the list into batches of 30, and open a batch in Chrome
with each tab already on the application form and **Jobright** autofill started.

**You still review and submit every application yourself. Nothing is ever submitted automatically.**

It needs two commands a day:

```bash
./jobs fetch      # 1. get the last 24h of jobs -> batches of 30   (~10 min)
./jobs open 1     # 2. open batch 1 in Chrome and autofill it     (then ./jobs open 2, 3, ...)
```

Works on **macOS and Linux**. No API keys or accounts are needed, apart from your own (free) Jobright account.

---

## Contents
1. [Prerequisites](#1-prerequisites)
2. [Install (one time)](#2-install-one-time)
3. [Set up Chrome and Jobright (one time)](#3-set-up-chrome-and-jobright-one-time)
4. [Daily use](#4-daily-use)
5. [Customize your search](#5-customize-your-search)
6. [All commands](#6-all-commands)
7. [Troubleshooting](#7-troubleshooting), including the [Chrome profile problem](#71-chrome-opens-signed-out-without-jobright-the-chrome-profile-problem)
8. [How it works](#8-how-it-works)

---

## 1. Prerequisites

You need Git, Python 3.9 or newer, and Google Chrome.

**macOS**
```bash
xcode-select --install                 # gives you git (skip if `git --version` already works)
python3 --version                      # needs 3.9+; if missing: brew install python  (https://brew.sh)
```
Install Google Chrome from https://www.google.com/chrome/ and drag it into Applications.

**Linux (Ubuntu / Debian)**
```bash
sudo apt update
sudo apt install -y git python3 python3-venv wget
wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
sudo apt install -y ./google-chrome-stable_current_amd64.deb
```

**Linux (Fedora / RHEL)**
```bash
sudo dnf install -y git python3
sudo dnf install -y https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm
```

Chromium also works on Linux. If Chrome is installed somewhere unusual, set
`export CHROME_PATH=/path/to/chrome`. On Linux you need a desktop session (X11 or Wayland),
because a headless server can't show the browser.

---

## 2. Install (one time)

```bash
git clone https://github.com/Partth101/Personal-Data.git
cd Personal-Data/job-batch-apply
./setup.sh
```

`setup.sh` creates a Python virtual environment in `.venv/`, installs Playwright and checks that
Chrome can be found. It doesn't download a separate browser, because it uses your installed Chrome.

> The folder name has spaces, so keep the quotes in the `cd` command.
> Every `./jobs ...` command below is run from inside `job-batch-apply`.

---

## 3. Set up Chrome and Jobright (one time)

The tool controls a **separate Chrome window with its own profile** (stored in `~/.jobright-chrome`),
not your everyday Chrome. Since version 136, Chrome refuses remote control of your normal profile,
so this is required. Your everyday Chrome is never touched.

1. Run any batch (or `./jobs fetch` first if you have no batches yet):
   ```bash
   ./jobs open 1
   ```
   On the first run, a **new Chrome window** opens on the Chrome Web Store's Jobright page, and the
   command stops with instructions.
2. In **that window**:
   - *(Recommended)* sign in to Chrome using the profile icon at the top right. This keeps logins and passwords handy.
   - Install **Jobright** (*Add to Chrome* → *Add extension*).
     Store page: https://chromewebstore.google.com/search/jobright
   - Click the puzzle icon, then the pin next to Jobright so it stays on the toolbar.
   - Click the Jobright icon and **log in to your Jobright account**. If you don't have one, create it at https://jobright.ai,
     and upload your resume and profile there. That's what the autofill uses.
3. Run `./jobs open 1` again. From now on it just works.

Check everything at any time with:
```bash
./jobs doctor
```
It should show `Jobright: installed`.

---

## 4. Daily use

```bash
cd Personal-Data/job-batch-apply

./jobs fetch          # ~10 min: scans ~23k boards, keeps jobs from the last 24h
./jobs list           # shows the batches:  batch 1  30 jobs  ./jobs open 1 ...
./jobs open 1         # opens 30 tabs, goes to each form, clicks Jobright autofill
#   ...review each tab, fix anything Jobright missed, press Submit yourself...
./jobs open 2         # next batch
```

- The readable list (company, title, location, time posted, H-1B sponsor tag) is in
  `output/jobs_latest.md`. There's a dated copy in `output/history/`.
- **While `./jobs open` runs, don't click around in that Chrome window** until it prints the
  summary. Jobright fills **one tab at a time**, which takes about 10–20 seconds per tab.
- To keep working in other apps while it fills, use background mode:
  ```bash
  ./jobs open 1 --background
  ```
  Chrome stays behind your other windows. Just don't **minimize** it until the summary prints.
- The summary marks each tab: `OK` means autofill was clicked, `JR?` means the Jobright button wasn't found
  (click it yourself), and `FORM` means the form couldn't be reached (click Apply yourself).

Want more or fewer jobs? `./jobs fetch --hours 48` looks back two days. `./jobs fetch --h1b-only`
keeps only companies that sponsored H-1B visas in FY2026.

---

## 5. Customize your search

Edit `config.json`:

| Setting | Meaning |
|---|---|
| `keywords` | A job is kept if its **title** contains any of these as a whole word or phrase (`"ML"` doesn't match "HTML"). |
| `exclude` | A job is dropped if its title contains any of these (for example `"sales"`, `" manager"`). |
| `hours` | How far back to look (default 24). |
| `batch_size` | Links per batch (default 30). |
| `us_only` | `true` keeps US and US-remote jobs only. Set it to `false` for every location. |
| `h1b_sponsors_first` | `true` puts companies that sponsor H-1B visas at the top of the batches. |
| `exclude_ineligible` | `false` turns off the description check that drops jobs needing US citizenship / a green card / a clearance, or with no visa sponsorship (default `true`). |

Example for a frontend developer: `"keywords": ["Frontend", "Front End", "React", "UI Engineer"]` and
remove `"designer"` from `exclude` if you want design-engineer roles.

The company list is `data/companies.txt` (one `ats slug` per line). To add a company, find its
job board URL, for example `https://job-boards.greenhouse.io/acme` → add `greenhouse acme`, or
`https://jobs.lever.co/acme` → `lever acme`, or `https://jobs.ashbyhq.com/acme` → `ashby acme`.
Lever slugs are case-sensitive. If a slug contains spaces, write them as `%20`.

---

## 6. All commands

| Command | What it does |
|---|---|
| `./setup.sh` | One-time install (run it again after `git pull` if `requirements.txt` changed) |
| `./jobs fetch [--hours N] [--h1b-only]` | Get recent jobs and write `output/batches/1.txt, 2.txt, ...` |
| `./jobs list` | List the batches from the last fetch |
| `./jobs open N [--background]` | Open batch N and autofill it with Jobright |
| `./jobs open path/to/file.txt` | Open any file with one job URL per line |
| `./jobs doctor` | Check Python, Chrome, Jobright, the profile and the debug port |
| `./jobs stop-chrome` | Close the automation Chrome only (your normal Chrome stays open) |
| `./jobs reset-chrome` | Set the automation profile aside and start fresh (see 7.1) |
| `./jobs validate-companies IN.csv OUT.csv` | Check which boards in a CSV (`ats,slug` columns) still exist |

---

## 7. Troubleshooting

### 7.1 Chrome opens signed out, without Jobright (the Chrome profile problem)

**Symptoms:** `./jobs open` opens a Chrome window that's signed out, has no extensions and no
Jobright button, and every tab ends as `JR?`. Or Chrome shows a *"Verify it's you"* popup.

**Why it happens:**
- The automation Chrome uses its own profile (`~/.jobright-chrome`). It **can't** see the
  extensions or logins in your everyday Chrome. That's a Chrome security rule (version 136+), not a bug here.
- **Don't copy your everyday Chrome profile folder into it.** It seems to work at first, but Chrome
  detects the copied profile, marks the extensions as corrupted, deletes them and signs you out.
  Sometimes that happens immediately, sometimes days later after a Chrome update. It can also restore
  your personal tabs, for example WhatsApp Web. We tried this and it broke twice.
- Very rarely, a Chrome update resets an existing profile.

**Fix (macOS and Linux, the same commands):**
```bash
./jobs doctor          # shows "Jobright: NOT installed" if this is the problem
./jobs reset-chrome    # closes the automation Chrome and moves the old profile to ~/.jobright-chrome.broken-<date>
./jobs open 1          # a fresh Chrome opens on the Jobright store page
```
Then repeat [step 3](#3-set-up-chrome-and-jobright-one-time): sign in to Chrome, install Jobright, pin it, log in to Jobright,
and run `./jobs open 1` again. It takes about 3 minutes. Once it works, delete the backup folder:

- macOS: `rm -rf ~/.jobright-chrome.broken-*` (or drag it to the Trash: in Finder press ⌘⇧G, type `~`, then press ⌘⇧. to show hidden folders)
- Linux: `rm -rf ~/.jobright-chrome.broken-*`

**Tip:** if you sign in to Chrome with sync turned on in the automation window, Chrome reinstalls your
synced extensions (including Jobright) by itself. You only need to log in to Jobright again.

**If you only see the "Verify it's you" popup**, complete it. It's Google's normal sign-in check.

### 7.2 Fields look filled, but Submit says "This field is required", or "Resume failed to upload"

This happens when Jobright fills many tabs at the same time. The text appears in the boxes, but the
form doesn't register it. The default mode avoids this by filling **one tab at a time**. Make sure that:
- you're **not** using `--parallel`;
- you don't switch tabs inside that Chrome window while it's filling (use `--background` if you want
  to work elsewhere);
- the Chrome window isn't minimized during the run.

For a slow site, give each tab more time:
`JOBRIGHT_FILL_MAX_S=60 ./jobs open 1`. If one tab still fails, click Jobright's autofill
button on that tab again by hand.

### 7.3 "Chrome did not open debug port 9222"

An automation Chrome is already running without remote control, or something else is using the port.
```bash
./jobs stop-chrome
./jobs open 1
```
If that doesn't help, find what's holding the port and close it:
- macOS: `lsof -nP -iTCP:9222 -sTCP:LISTEN`
- Linux: `ss -ltnp | grep 9222` (or `lsof -i :9222`)

Or use another port: `JOBRIGHT_CDP_PORT=9333 ./jobs open 1`.

### 7.4 "Google Chrome not found"
- macOS: install Chrome into `/Applications`.
- Linux: install `google-chrome-stable` (see [Prerequisites](#1-prerequisites)) or Chromium.
- Anywhere: `export CHROME_PATH="/full/path/to/chrome"`, then try again.

### 7.5 macOS: "Operation not permitted"
macOS blocks Terminal from some folders (Desktop, Downloads, Documents, and Chrome's own data folder)
until you allow it. This project keeps everything inside its own folder and `~/.jobright-chrome`, so
you normally won't see this. If you do (for example, because you cloned the repo into Desktop or Documents):
- System Settings → Privacy & Security → **Full Disk Access** (or *Files and Folders*) → turn on
  your terminal app (Terminal, iTerm, VS Code...), then **quit and reopen** the terminal; or
- move the project somewhere else, for example `~/code/`.

### 7.6 Linux notes
- `./setup.sh` says it can't create a virtualenv: `sudo apt install python3-venv`.
- The Chrome window doesn't appear over SSH: run the command from a terminal inside your desktop session.
- Snap-installed Chromium sometimes can't use a profile folder in a hidden directory. If Chrome
  won't start, install Google Chrome from the `.deb`/`.rpm` above, or set
  `JOBRIGHT_CHROME_PROFILE=$HOME/jobright-chrome`.

### 7.7 `./jobs fetch` finds 0 jobs or very few
- Some days are quiet, so try `./jobs fetch --hours 48`.
- Check that `keywords` in `config.json` aren't too narrow.
- On a slow or unreliable connection some boards time out. Running it again is safe.

### 7.8 `permission denied: ./jobs`
Run `chmod +x jobs setup.sh`. Git sometimes drops the executable flag.

---

## 8. How it works

**`./jobs fetch`** (`src/fetch_jobs.py`, Python standard library only)
- Reads `data/companies.txt` (22,906 boards: 12,040 Greenhouse, 5,064 Lever and 5,802 Ashby, each
  confirmed to exist on 2 Dec 2026) and asks each company's **public job-board API** for its open jobs:
  - Greenhouse `boards-api.greenhouse.io/v1/boards/<slug>/jobs` (uses `first_published`, the real posting date)
  - Lever `api.lever.co/v0/postings/<slug>` (uses `createdAt`)
  - Ashby `api.ashbyhq.com/posting-api/job-board/<slug>` (uses `publishedAt`)
- Keeps jobs posted in the last `hours`, whose title matches your keywords, that aren't excluded,
  and that are in the US if `us_only` is on. It removes duplicates, sorts newest first and writes
  `output/batches/N.txt` files of 30 links.
- Drops jobs whose **description** says the role needs **US citizenship, permanent residency / a green
  card, "US person" status or a security clearance** (unless the clearance is "preferred" / "a plus"), or
  offers **no visa sponsorship** ("unable to sponsor", "without sponsorship now or in the future", ...).
  This is done by `src/eligibility.py`, phrase by phrase within one sentence, so equal-opportunity text
  ("without regard to … citizenship status") and "sponsorship is available" lines don't count. Lever and
  Ashby send descriptions with the job list; for Greenhouse it asks for each remaining job's description
  (about one extra minute). Every dropped job goes to `output/excluded.md` with the sentence that ruled
  it out; if a description can't be downloaded, the job is kept. `python3 src/eligibility.py` runs its self-test.
- Tags companies found in `data/h1b_sponsors.csv` (3,242 boards matched to the public USCIS FY2026
  H-1B employer data, with approval counts).

**`./jobs open N`** (`src/open_batch.py`, Playwright connected to your real Chrome)
1. Starts (or reuses) the automation Chrome with `--remote-debugging-port=9222` and the profile `~/.jobright-chrome`.
2. Opens all links as tabs. Where the site allows it, it jumps straight to the form (Lever `/apply`,
   Ashby `/application`). Otherwise it clicks the page's own Apply button.
3. Waits for the Jobright widget, refreshing up to 3 times if it hasn't loaded, and clicks its
   autofill button. **One tab at a time**: it waits until the fields stop changing before moving to the next tab.
4. Stops there. You review and submit.

Workday isn't included. Its forms need a separate account for each company, and its job API is slow.

**Environment variables** (optional)

| Variable | Default | Purpose |
|---|---|---|
| `CHROME_PATH` | auto-detected | Chrome or Chromium binary |
| `JOBRIGHT_CHROME_PROFILE` | `~/.jobright-chrome` | Automation profile folder |
| `JOBRIGHT_CDP_PORT` | `9222` | Remote-debugging port |
| `JOBRIGHT_FILL_MAX_S` | `40` | Maximum seconds to wait for one tab to finish filling |
| `JOBRIGHT_FILL_CONCURRENCY` | `1` | Tabs filled at once in `--background` mode |
| `JOBRIGHT_MAX_REFRESHES` | `3` | Page reloads while waiting for the Jobright widget |

---

### Notes
- Use this for your own job search, at a normal pace. It only reads public job-board APIs and
  never submits anything, but check each application before sending it. Autofill makes mistakes.
- Jobright is a third-party product, not affiliated with this project. Its features and button names can change.
  If tabs keep ending as `JR?` after a Jobright update, run `./jobs open --probe <job-url>` and open an issue.
- License: MIT (see `LICENSE`).
