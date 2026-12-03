#!/usr/bin/env python
"""Check whether Greenhouse / Lever / Ashby boards exist right now (HTTP status only, body not downloaded).

    python3 validate_boards.py IN.csv OUT.csv          # IN needs columns: ats, slug
                                                        # resumable: rows already in OUT are skipped

status_now: live (200), dead (404), error (anything else / network). Uses the same US API hosts as
our daily scraper, so "live" means the scraper can actually read it. ~8 requests/sec per host.
"""
import csv
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

RATE = float(os.environ.get("RATE_PER_HOST", 8))
MAX_SECONDS = float(os.environ.get("MAX_SECONDS", 0))   # stop cleanly after this long (0 = no limit); rerun to resume
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json&limit=1",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}
UA = {"User-Agent": "Mozilla/5.0 (board-validator)"}


class Throttle:
    def __init__(self, rate):
        self.gap, self.next, self.lock = 1.0 / rate, 0.0, threading.Lock()

    def wait(self):
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next)
            self.next = t + self.gap
        time.sleep(max(0.0, t - now))


THROTTLE = {a: Throttle(RATE) for a in URLS}


def check(ats, slug, tries=3):
    url = URLS[ats].format(urllib.parse.quote(slug, safe=""))
    for i in range(tries):
        THROTTLE[ats].wait()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return "live", r.status          # close without reading the (possibly huge) body
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "dead", 404
            if e.code == 429 or e.code >= 500:
                time.sleep(5 * (i + 1)); continue
            return "error", e.code
        except Exception as e:
            time.sleep(2 * (i + 1)); err = type(e).__name__
    return "error", locals().get("err", "retries")


def main(inp, out):
    rows = [r for r in csv.DictReader(open(inp)) if r["ats"] in URLS]
    done = set()
    if os.path.exists(out):
        done = {(r["ats"], r["slug"]) for r in csv.DictReader(open(out))}
    todo = [r for r in rows if (r["ats"], r["slug"]) not in done]
    import random; random.Random(0).shuffle(todo)   # interleave hosts so all three rate limits are used
    print(f"{len(rows)} boards, {len(done)} already checked, {len(todo)} to go", flush=True)
    new_file = not os.path.exists(out)
    f = open(out, "a", newline="")
    w = csv.writer(f)
    if new_file:
        w.writerow(["ats", "slug", "status_now", "http", "checked_at"])
    lock, n, t0 = threading.Lock(), [0], time.time()

    def work(r):
        if MAX_SECONDS and time.time() - t0 > MAX_SECONDS:
            return
        st, code = check(r["ats"], r["slug"])
        with lock:
            w.writerow([r["ats"], r["slug"], st, code, time.strftime("%Y-%m-%dT%H:%M:%S")])
            n[0] += 1
            if n[0] % 500 == 0:
                f.flush()
                print(f"  {n[0]}/{len(todo)}  ({time.time() - t0:.0f}s)", flush=True)

    with ThreadPoolExecutor(48) as ex:
        list(ex.map(work, todo))
    f.close()
    print(f"done in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
