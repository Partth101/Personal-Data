#!/usr/bin/env python3
"""Fetch jobs posted in the last N hours from every Greenhouse / Lever / Ashby board in
data/companies.txt, filter titles with src/title_filter.py, and split the links into batches of 30.

    ./jobs fetch                  # uses config.json (default: last 24h, US, AI/ML titles)
    ./jobs fetch --hours 48       # widen the window
    ./jobs fetch --h1b-only       # only companies that sponsored H-1B visas in FY2026

Output (inside this project, so no macOS Desktop/Downloads permission issues):
    output/batches/1.txt, 2.txt, ...    30 links each  -> ./jobs open 1
    output/jobs_latest.md               readable list (company, title, location, date, link)
    output/history/jobs_YYYY-MM-DD.md   a copy per day

Only uses each ATS's public job-board API (no login, no scraping of HTML). Python stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
UA = {"User-Agent": "Mozilla/5.0 (job-batch-apply)"}
WORKERS = 32


@dataclass
class Job:
    company: str
    title: str
    location: str
    ats: str
    slug: str
    url: str
    posted: datetime
    text: str = ""          # job description (Lever/Ashby: from the list; Greenhouse: fetched later)


# ----------------------------------------------------------------------------- helpers
def get_json(url: str):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(3 * (attempt + 1)); continue
            return None                                   # 404 = board gone; skip quietly
        except Exception:
            time.sleep(1 + attempt)
    return None


def parse_dt(v) -> datetime | None:
    if v in (None, ""):
        return None
    try:
        if isinstance(v, (int, float)):                   # Lever: epoch milliseconds
            return datetime.fromtimestamp(v / 1000, tz=timezone.utc)
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def nice_name(slug: str) -> str:
    return unquote(slug).replace("-", " ").replace("_", " ").title()


# ----------------------------------------------------------------------------- per-ATS fetchers
def fetch_greenhouse(slug: str) -> list[Job]:
    d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    out = []
    for j in (d or {}).get("jobs", []) if isinstance(d, dict) else []:
        # first_published = real posting date (updated_at changes on every edit)
        posted = parse_dt(j.get("first_published")) or parse_dt(j.get("updated_at"))
        if not posted or not j.get("id"):
            continue
        out.append(Job(j.get("company_name") or nice_name(slug), j.get("title", ""),
                       (j.get("location") or {}).get("name", ""), "greenhouse", slug,
                       # the hosted form URL; absolute_url often points at a branded page hiding the form
                       f"https://job-boards.greenhouse.io/{slug}/jobs/{j['id']}", posted))
    return out


def fetch_lever(slug: str) -> list[Job]:
    d = get_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    out = []
    for j in d if isinstance(d, list) else []:
        posted = parse_dt(j.get("createdAt"))
        if not posted or not j.get("hostedUrl"):
            continue
        cat = j.get("categories") or {}
        loc = cat.get("location", "") or ", ".join(cat.get("allLocations") or [])
        if (j.get("workplaceType") or "") == "remote" and "remote" not in loc.lower():
            loc = f"{loc} (Remote)".strip()
        text = " ".join([j.get("descriptionPlain") or j.get("description") or ""]
                        + [f"{x.get('text', '')}: {x.get('content', '')}" for x in j.get("lists") or []]
                        + [j.get("additionalPlain") or j.get("additional") or ""])
        out.append(Job(nice_name(slug), j.get("text", ""), loc, "lever", slug, j["hostedUrl"], posted, text))
    return out


def fetch_ashby(slug: str) -> list[Job]:
    d = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    out = []
    for j in (d or {}).get("jobs", []) if isinstance(d, dict) else []:
        if j.get("isListed") is False:
            continue
        posted = parse_dt(j.get("publishedAt") or j.get("publishedDate"))
        url = j.get("jobUrl") or j.get("applyUrl")
        if not posted or not url:
            continue
        loc = j.get("location", "") or ""
        if j.get("isRemote") and "remote" not in loc.lower():
            loc = f"{loc} (Remote)".strip()
        text = j.get("descriptionPlain") or j.get("descriptionHtml") or ""
        out.append(Job(nice_name(slug), j.get("title", ""), loc, "ashby", slug, url, posted, text))
    return out


FETCHERS = {"greenhouse": fetch_greenhouse, "lever": fetch_lever, "ashby": fetch_ashby}


def fill_greenhouse_text(jobs: list[Job]) -> int:
    """Greenhouse's job list has no descriptions: fetch them, only for jobs that passed the other
    filters (~1 request each). Returns how many could not be fetched (those jobs are kept)."""
    gh = [j for j in jobs if j.ats == "greenhouse" and not j.text]

    def one(j: Job):
        jid = j.url.rstrip("/").rsplit("/", 1)[-1]
        d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{j.slug}/jobs/{jid}")
        j.text = (d or {}).get("content", "") if isinstance(d, dict) else ""

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, gh))
    return sum(1 for j in gh if not j.text)


# ----------------------------------------------------------------------------- filters
US_STATES = set("al ak az ar ca co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh "
                "nj nm ny nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy dc".split())
US_STATE_NAMES = ("alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut",
                  "delaware", "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa",
                  "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts", "michigan",
                  "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada", "new hampshire",
                  "new jersey", "new mexico", "new york", "north carolina", "north dakota", "ohio",
                  "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota",
                  "tennessee", "texas", "utah", "vermont", "virginia", "washington", "west virginia",
                  "wisconsin", "wyoming")
US_STRONG = re.compile(r"\b(united states|usa|u\.s\.a?\.?|us|u\.s)\b")   # whole words only ("lausanne" != usa)
US_WEAK = ("anywhere", "nationwide", "america")                     # only if no foreign place is named
US_CITIES = ("san francisco", "new york", "nyc", "seattle", "boston", "austin", "chicago", "los angeles",
             "denver", "atlanta", "palo alto", "mountain view", "menlo park", "sunnyvale", "san jose",
             "san diego", "washington dc", "pittsburgh", "philadelphia", "miami", "dallas", "houston",
             "bay area", "silicon valley", "brooklyn", "cambridge, ma", "redwood city", "san mateo")
NON_US = ("canada", "toronto", "vancouver", "montreal", "ontario", "united kingdom", " uk", "uk,", "(uk)",
          "u.k", "england", "london", "scotland", "ireland", "dublin", "emea", "europe", "eu ", "germany",
          "berlin", "munich", "france", "paris", "spain", "madrid", "barcelona", "portugal", "lisbon",
          "italy", "netherlands", "amsterdam", "belgium", "switzerland", "zurich", "austria", "poland",
          "warsaw", "czech", "prague", "romania", "hungary", "sweden", "stockholm", "norway", "denmark",
          "finland", "estonia", "ukraine", "serbia", "croatia", "greece", "turkey", "israel", "tel aviv",
          "india", "bangalore", "bengaluru", "hyderabad", "pune", "mumbai", "delhi", "gurgaon", "chennai",
          "singapore", "australia", "sydney", "melbourne", "new zealand", "japan", "tokyo", "korea",
          "seoul", "china", "shanghai", "beijing", "hong kong", "taiwan", "philippines", "manila",
          "vietnam", "indonesia", "malaysia", "thailand", "pakistan", "brazil", "são paulo", "sao paulo",
          "mexico", "argentina", "colombia", "chile", "peru", "latam", "apac", "south africa", "nigeria",
          "kenya", "egypt", "uae", "dubai", "saudi", "costa rica", "latin america", "south america",
          "lausanne", "geneva", "luxembourg", "cyprus", "malta", "bulgaria", "lithuania", "latvia",
          "slovakia", "slovenia", "armenia", "georgia (country)", "kyiv", "krakow", "bucharest", "sofia")


def is_us(location: str) -> bool:
    loc = f" {(location or '').lower()} "
    strong = (US_STRONG.search(loc) or any(n in loc for n in US_STATE_NAMES) or any(c in loc for c in US_CITIES)
              or any(m in US_STATES for m in re.findall(r",\s*([a-z]{2})\b", loc)))
    if strong:
        return True                                   # "London or San Francisco" -> keep
    if any(n in loc for n in NON_US):
        return False                                  # "Remote - Czech Republic", "Anywhere in India"
    if any(w in loc for w in US_WEAK):
        return True
    return loc.strip() in ("remote", "(remote)", "remote (remote)", "")   # plain "Remote": keep


from title_filter import keep as title_tier   # 1 = AI/ML/DS/FDE role, 2 = generic presales (skim), None = drop
from eligibility import check as ineligible   # None = OK, else (reason, sentence) from the description


# ----------------------------------------------------------------------------- main
DISCOVERED = OUT / "discovered_companies.txt"   # boards found through Indeed (not in git)


def load_companies() -> list[tuple[str, str]]:
    out, have = [], set()
    for path in (ROOT / "data" / "companies.txt", DISCOVERED):
        if not path.exists():
            continue
        for line in open(path):
            p = line.split()
            if len(p) == 2 and not line.startswith("#") and p[0] in FETCHERS and (p[0], p[1].lower()) not in have:
                have.add((p[0], p[1].lower()))
                out.append((p[0], p[1]))
    return out


def clean_url(url: str) -> str:
    """Greenhouse/Lever/Ashby links without tracking parameters, in the same form the scan produces."""
    m = re.search(r"greenhouse\.io/([A-Za-z0-9_-]+)/jobs/(\d+)", url)
    if m:
        return f"https://job-boards.greenhouse.io/{m.group(1)}/jobs/{m.group(2)}"
    m = re.search(r"greenhouse\.io/embed/job_app\?for=([A-Za-z0-9_-]+)&token=(\d+)", url)
    if m:
        return f"https://job-boards.greenhouse.io/{m.group(1)}/jobs/{m.group(2)}"
    if "jobs.lever.co/" in url or "jobs.ashbyhq.com/" in url:
        return url.split("?")[0].split("#")[0].removesuffix("/apply").removesuffix("/application")
    return url


def load_h1b() -> dict[tuple[str, str], int]:
    f = ROOT / "data" / "h1b_sponsors.csv"
    if not f.exists():
        return {}
    return {(r["ats"], r["slug"].lower()): int(float(r["fy2026_h1b_approvals"] or 0))
            for r in csv.DictReader(open(f))}


DEFAULT_TERMS = ["machine learning engineer", "ML engineer", "AI engineer", "applied scientist",
                 "research scientist machine learning", "data scientist", "forward deployed engineer",
                 "LLM engineer", "generative AI", "NLP engineer", "computer vision engineer", "deep learning",
                 "MLOps engineer", "machine learning platform", "applied AI", "AI research engineer",
                 "agentic AI", "AI architect"]

SEEN = OUT / "seen.csv"


def job_key(j) -> str:
    return f"{j.company.lower()}|" + re.sub(r"\s+", " ", j.title.lower()).strip()


def load_seen() -> set[str]:
    """URLs + company|title keys listed by any earlier fetch."""
    if not SEEN.exists():
        return set()
    with SEEN.open() as f:
        return {k for r in csv.DictReader(f) for k in (r["url"], r["key"]) if k}


def save_seen(jobs: list, day: str) -> None:
    new = not SEEN.exists()
    with SEEN.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["first_listed", "url", "key"])
        for j in jobs:
            w.writerow([day, j.url, job_key(j)])


def main():
    cfg = json.load(open(ROOT / "config.json"))
    ap = argparse.ArgumentParser(description="Fetch recent jobs and split them into batches.")
    ap.add_argument("--hours", type=float, default=cfg.get("hours", 24))
    ap.add_argument("--h1b-only", action="store_true", help="only H-1B sponsoring companies")
    ap.add_argument("--limit", type=int, default=0, help="scan only the first N boards (quick test)")
    ap.add_argument("--include-seen", action="store_true",
                    help="also list jobs an earlier fetch already listed (ignores output/seen.csv)")
    ap.add_argument("--no-indeed", action="store_true", help="skip the Indeed search (src/fetch_indeed.py)")
    a = ap.parse_args()

    companies = load_companies()
    if a.limit:
        companies = companies[:a.limit]
    h1b = load_h1b()
    if a.h1b_only:
        companies = [c for c in companies if (c[0], c[1].lower()) in h1b]
    cutoff = datetime.now(timezone.utc) - timedelta(hours=a.hours)
    us_only = cfg.get("us_only", True)

    print(f"Scanning {len(companies):,} job boards for jobs posted in the last {a.hours:g}h "
          f"(takes ~10-20 min)...", flush=True)
    t0, jobs, done = time.time(), [], 0
    with ThreadPoolExecutor(WORKERS) as pool:
        futs = [pool.submit(FETCHERS[ats], slug) for ats, slug in companies]
        for f in as_completed(futs):
            done += 1
            try:
                for j in f.result():
                    if j.posted >= cutoff and (not us_only or is_us(j.location)):
                        tier = title_tier(j.title)
                        if tier:
                            j.tier = tier
                            jobs.append(j)
            except Exception:
                pass
            if done % 1000 == 0 or done == len(futs):
                print(f"  {done:,}/{len(futs):,} boards  |  {len(jobs)} matching jobs  |  "
                      f"{time.time() - t0:.0f}s", flush=True)

    # second source: Indeed. Greenhouse/Lever/Ashby links join the normal batches (and their board is
    # remembered for the main scan); everything else goes to a by-hand list, never to ./jobs auto
    others = []
    if cfg.get("indeed", True) and not a.no_indeed and not a.limit and not a.h1b_only:
        from fetch_indeed import indeed_jobs
        print("Searching Indeed (Workday, company career sites, boards we don't know yet)...", flush=True)
        known = {(at, sl.lower()) for at, sl in companies}
        new_boards = set()
        for r in indeed_jobs(cfg.get("indeed_terms", DEFAULT_TERMS), a.hours):
            tier = title_tier(r["title"])
            if not tier:
                continue
            if r["ats"] in FETCHERS:
                j = Job(r["company"], r["title"], r["location"], r["ats"], r["slug"], clean_url(r["url"]), r["posted"])
                j.tier, j.via_indeed = tier, True
                jobs.append(j)
                if (r["ats"], r["slug"].lower()) not in known:
                    new_boards.add((r["ats"], r["slug"]))
            elif tier == 1:
                j = Job(r["company"], r["title"], r["location"], r["site"], "", r["url"], r["posted"])
                j.tier = tier
                others.append(j)
        if new_boards:
            with DISCOVERED.open("a") as f:
                f.write("".join(f"{at} {sl}\n" for at, sl in sorted(new_boards)))
            print(f"  Indeed: {len(new_boards)} new company boards added to output/discovered_companies.txt", flush=True)

    # de-duplicate (same link, or same company + title), newest first
    # ...and skip anything already submitted by ./jobs auto (output/applied.csv)
    # ...and anything an earlier fetch already listed (output/seen.csv), so a wide look-back window
    # (default 72h: survives a missed night, catches late-indexed boards) still shows each job ONCE
    seen, uniq = set(), []
    if (OUT / "applied.csv").exists():
        with (OUT / "applied.csv").open() as f:
            seen |= {r["url"] for r in csv.DictReader(f)}
    ledger = load_seen()
    n_before = len(jobs)
    if not a.include_seen:
        seen |= ledger
    for j in sorted(jobs, key=lambda j: j.posted, reverse=True):
        k1, k2 = j.url, job_key(j)
        if k1 in seen or k2 in seen:
            continue
        seen |= {k1, k2}
        uniq.append(j)
    n_already = n_before - len(uniq)

    # drop jobs whose description rules you out: US citizen / green card / clearance / no sponsorship
    excluded, unchecked = [], 0
    if cfg.get("exclude_ineligible", True):
        print(f"Checking {len(uniq)} job descriptions for citizenship / clearance / no-sponsorship ...", flush=True)
        unchecked = fill_greenhouse_text(uniq)
        kept = []
        for j in uniq:
            r = ineligible(j.text) if j.text else None
            (excluded.append((j, r)) if r else kept.append(j))
        uniq = kept
    # generic Solutions/Sales Engineer, MTS etc. with no AI word in the title: list them for a
    # human skim, but keep them OUT of the batches so ./jobs auto never submits to them
    other_uniq = []
    for j in others:
        k1, k2 = j.url, job_key(j)
        if k1 in seen or k2 in seen:
            continue
        seen |= {k1, k2}
        other_uniq.append(j)
    others = other_uniq
    skim = [j for j in uniq if j.tier == 2]
    uniq = [j for j in uniq if j.tier == 1]
    if cfg.get("h1b_sponsors_first"):
        uniq.sort(key=lambda j: (j.ats, j.slug.lower()) not in h1b)   # stable: keeps newest-first inside

    # batches
    size = int(cfg.get("batch_size", 30))
    bdir = OUT / "batches"
    today = datetime.now().strftime("%Y-%m-%d")
    if bdir.exists():
        # links the last run left unsubmitted won't come back (they are in seen.csv): keep a copy
        left = [l.strip() for f in sorted(bdir.glob("*.txt")) for l in f.read_text().splitlines()
                if l.strip().startswith("http")]
        if left:
            (OUT / "history").mkdir(parents=True, exist_ok=True)
            with (OUT / "history" / f"unapplied_before_{today}.txt").open("a") as f:
                f.write("".join(u + "\n" for u in left))
        shutil.rmtree(bdir)
    bdir.mkdir(parents=True)
    n_batches = 0
    for i in range(0, len(uniq), size):
        n_batches += 1
        (bdir / f"{n_batches}.txt").write_text("\n".join(j.url for j in uniq[i:i + size]) + "\n")

    odir = OUT / "other"
    if odir.exists():
        shutil.rmtree(odir)
    odir.mkdir(parents=True)
    n_other = 0
    for i in range(0, len(others), size):
        n_other += 1
        (odir / f"{n_other}.txt").write_text("\n".join(j.url for j in others[i:i + size]) + "\n")

    save_seen(uniq + skim + others, today)

    # readable list
    L = [f"# New jobs posted in the last {a.hours:g}h — fetched {datetime.now():%Y-%m-%d %H:%M}",
         f"_{len(uniq)} new jobs ({n_already} skipped: listed by an earlier fetch, submitted, or duplicate) · {n_batches} batches of {size} · open a batch with `./jobs open <number>`_", ""]
    for b in range(n_batches):
        L.append(f"\n## Batch {b + 1}  —  `./jobs open {b + 1}`\n")
        for j in uniq[b * size:(b + 1) * size]:
            tag = f" · H-1B ({h1b[(j.ats, j.slug.lower())]} FY26)" if (j.ats, j.slug.lower()) in h1b else ""
            when = "via Indeed" if getattr(j, "via_indeed", False) else f"{j.posted.astimezone():%b %d %H:%M}"
            L.append(f"- **{j.company}** — {j.title} · {j.location or '?'} · {when}{tag} · [link]({j.url})")
    if skim:
        L.append(f"\n## Skim only — generic presales / MTS, no AI word in title ({len(skim)}, not in batches)\n")
        for j in skim:
            L.append(f"- **{j.company}** — {j.title} · {j.location or '?'} · "
                     f"{j.posted.astimezone():%b %d %H:%M} · [link]({j.url})")
    if others:
        L.append(f"\n## Other sites — apply by hand ({len(others)}, from Indeed; Workday/company career "
                 f"sites, never auto-submitted)  —  `./jobs open output/other/1.txt`\n")
        for b in range(n_other):
            L.append(f"\n### output/other/{b + 1}.txt\n")
            for j in others[b * size:(b + 1) * size]:
                L.append(f"- **{j.company}** — {j.title} · {j.location or '?'} · {j.ats} · [link]({j.url})")
    (OUT / "skim.txt").write_text("".join(j.url + "\n" for j in skim))
    E = [f"# Excluded by the description check — {datetime.now():%Y-%m-%d %H:%M}",
         f"_{len(excluded)} jobs: the description requires US citizenship / a green card / a security clearance, "
         "or says no visa sponsorship. If one is wrong, apply by hand and tell us the sentence._", ""]
    for j, (reason, sentence) in excluded:
        E.append(f"- **{j.company}** — {j.title} · {reason} · [link]({j.url})\n  > {sentence}")
    (OUT / "excluded.md").write_text("\n".join(E) + "\n")
    (OUT / "history").mkdir(parents=True, exist_ok=True)
    (OUT / "jobs_latest.md").write_text("\n".join(L) + "\n")
    shutil.copy(OUT / "jobs_latest.md", OUT / "history" / f"jobs_{today}.md")

    print(f"\nDone in {time.time() - t0:.0f}s: {len(uniq)} new jobs -> {n_batches} batches of {size} "
          f"({n_already} skipped: already listed by an earlier fetch, submitted, or duplicate).")
    print(f"  List:    output/jobs_latest.md")
    print(f"  Batches: output/batches/1.txt ... {n_batches}.txt" if n_batches else "  Batches: none (no new jobs)")
    print(f"  Skim:    output/skim.txt  ({len(skim)} generic presales roles, never auto-applied)")
    print(f"  By hand: output/other/1.txt ... {n_other}.txt  ({len(others)} jobs on Workday / company "
          f"career sites, from Indeed; ./jobs open output/other/1.txt)" if n_other else "  By hand: none")
    if cfg.get("exclude_ineligible", True):
        by = {}
        for _, (reason, _) in excluded:
            by[reason] = by.get(reason, 0) + 1
        print(f"  Excluded: output/excluded.md  ({len(excluded)}: "
              + (", ".join(f"{n} {r}" for r, n in sorted(by.items(), key=lambda x: -x[1])) or "none") + ")"
              + (f"  [{unchecked} descriptions could not be fetched; kept]" if unchecked else ""))
    if n_batches:
        print(f"\nNext: ./jobs open 1      (then ./jobs open 2, 3, ... up to {n_batches})")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
