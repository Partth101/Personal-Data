"""Second job source: Indeed search results (via the open-source python-jobspy library).

Why: our own scan only sees Greenhouse / Lever / Ashby boards. Indeed also lists jobs that live on
Workday, iCIMS, Avature, Oracle, and big-company career sites (Google, Amazon, Microsoft, Apple...),
which is where most of the AI/ML volume you see on LinkedIn/Indeed actually is.

What fetch_jobs.py does with these:
  - Indeed job whose apply link is Greenhouse/Lever/Ashby -> normal batches (auto-apply works there),
    and the company's board is remembered in output/discovered_companies.txt so the main scan
    covers it from then on.
  - anything else -> output/other/N.txt, a list for you to open by hand (./jobs open output/other/1.txt).
    These never go into the unattended ./jobs auto batches (Workday etc. need accounts/logins).

LinkedIn is NOT used: it blocks unauthenticated scraping almost immediately (HTTP 429 after ~10
results from a home connection).
"""
from __future__ import annotations

import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

ATS_PATTERNS = {
    "greenhouse": re.compile(r"greenhouse\.io/(?:embed/job_app\?for=)?([A-Za-z0-9_-]+)", re.I),
    "lever": re.compile(r"jobs\.lever\.co/([A-Za-z0-9_-]+)", re.I),
    "ashby": re.compile(r"jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)", re.I),
}
NOT_SLUG = {"embed", "v1", "jobs", "job", "api", "o", "j"}
# link shorteners / ad trackers that hide the real destination
REDIRECTORS = ("grnh.se", "appcast.io", "recruitics.com", "indeed.com/applystart", "click.")

SITE_NAMES = [("myworkdayjobs", "Workday"), ("icims", "iCIMS"), ("avature", "Avature"),
              ("oraclecloud", "Oracle"), ("taleo", "Taleo"), ("successfactors", "SuccessFactors"),
              ("smartrecruiters", "SmartRecruiters"), ("workable", "Workable"), ("jobvite", "Jobvite"),
              ("eightfold", "Eightfold"), ("paylocity", "Paylocity"), ("adp.com", "ADP"),
              ("ultipro", "UKG"), ("rippling", "Rippling"), ("dayforce", "Dayforce"),
              ("bamboohr", "BambooHR"), ("phenom", "Phenom"), ("amazon.jobs", "Amazon"),
              ("google.com", "Google"), ("apple.com", "Apple"), ("microsoft.com", "Microsoft"),
              ("metacareers", "Meta"), ("usajobs", "USAJobs")]


def find_ats(url: str) -> tuple[str, str] | tuple[None, None]:
    for ats, pat in ATS_PATTERNS.items():
        m = pat.search(url or "")
        if m and m.group(1).lower() not in NOT_SLUG:
            return ats, m.group(1)
    return None, None


def site_name(url: str) -> str:
    u = (url or "").lower()
    for key, name in SITE_NAMES:
        if key in u:
            return name
    host = re.sub(r"^https?://(www\.)?", "", u).split("/")[0]
    return host or "unknown"


def resolve(url: str) -> str:
    """Follow redirect/short links (grnh.se, ad trackers) to the real job page. Best effort."""
    if not url or not any(r in url for r in REDIRECTORS):
        return url
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return r.geturl()
    except Exception:
        return url


def indeed_jobs(terms: list[str], hours: float, per_term: int = 1000) -> list[dict]:
    """Indeed results for each search term, posted within `hours`. [] if jobspy isn't installed."""
    try:
        from jobspy import scrape_jobs
    except Exception:
        print("  Indeed: skipped (python-jobspy not installed: re-run ./setup.sh)", flush=True)
        return []
    rows, t0 = [], time.time()
    for term in terms:
        try:
            df = scrape_jobs(site_name=["indeed"], search_term=term, location="United States",
                             results_wanted=per_term, hours_old=max(1, int(hours)),
                             country_indeed="USA", verbose=0)
        except Exception as e:
            print(f"  Indeed: '{term}' failed ({type(e).__name__}); continuing", flush=True)
            continue
        for r in df.to_dict("records"):
            url = r.get("job_url_direct")
            url = url if isinstance(url, str) and url.startswith("http") else r.get("job_url")
            if not isinstance(url, str):
                continue
            loc = ", ".join(str(r[k]) for k in ("city", "state") if isinstance(r.get(k), str))
            rows.append({"company": str(r.get("company") or "?"), "title": str(r.get("title") or ""),
                         "location": loc or str(r.get("location") or "United States"),
                         "url": url, "indeed_url": r.get("job_url"),
                         "is_remote": bool(r.get("is_remote"))})
        time.sleep(2)                                   # be polite; Indeed tolerates this pace
    # de-dup before resolving links
    seen, uniq = set(), []
    for r in rows:
        k = (r["company"].lower(), r["title"].lower().strip())
        if k in seen or r["url"] in seen:
            continue
        seen |= {k, r["url"]}
        uniq.append(r)
    with ThreadPoolExecutor(12) as pool:
        for r, final in zip(uniq, pool.map(lambda r: resolve(r["url"]), uniq)):
            r["url"] = final
            r["ats"], r["slug"] = find_ats(final)
            r["site"] = r["ats"] or site_name(final)
    now = datetime.now(timezone.utc)
    for r in uniq:
        r["posted"] = now                               # Indeed already filtered by hours_old
    print(f"  Indeed: {len(uniq)} unique jobs from {len(terms)} searches ({time.time() - t0:.0f}s)", flush=True)
    return uniq
