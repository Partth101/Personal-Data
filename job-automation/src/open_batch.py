#!/usr/bin/env python
"""Open one batch of job links in Chrome, land each tab on the application form, and click
Jobright's autofill button. It never submits anything: you review and submit each tab yourself.

    ./jobs open 3                    # output/batches/3.txt, fills one tab at a time (Chrome comes to front)
    ./jobs open 3 --background       # fills one tab at a time WITHOUT taking over your screen
    ./jobs open path/to/links.txt    # any file with one URL per line
    ./jobs open --probe <url>        # debug: show the Jobright elements found on one page

Chrome 136+ refuses remote control of your normal Chrome profile, so this uses a separate
automation profile (default ~/.jobright-chrome). One-time setup: install the Jobright extension in
the Chrome window this opens and sign in. See README "Chrome profile problems" if it opens signed out.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

PORT = int(os.environ.get("JOBRIGHT_CDP_PORT", 9222))
PROFILE_DIR = Path(os.environ.get("JOBRIGHT_CHROME_PROFILE", "~/.jobright-chrome")).expanduser()
ROOT = Path(__file__).resolve().parent.parent
BATCHES_DIR = ROOT / "output" / "batches"


def find_chrome() -> str:
    """Google Chrome (or Chromium) on macOS / Linux. Override with CHROME_PATH=/path/to/chrome."""
    import shutil
    if os.environ.get("CHROME_PATH"):
        return os.environ["CHROME_PATH"]
    for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")):
        if os.path.exists(p):
            return p
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    sys.exit("Google Chrome not found. Install it (see README), or set CHROME_PATH=/path/to/chrome.")

FORM_TIMEOUT_S = 25           # time to reach a form
JOBRIGHT_WAIT_S = 2           # wait this long for the Jobright widget; if absent, refresh the page
JOBRIGHT_MAX_REFRESHES = int(os.environ.get("JOBRIGHT_MAX_REFRESHES", 3))  # then give up (JR?)

# Text on Jobright's button. Override with JOBRIGHT_BUTTON_RE if Jobright renames it.
JOBRIGHT_BUTTON_RE = os.environ.get(
    "JOBRIGHT_BUTTON_RE", r"^\s*(apply|autofill|auto[- ]?fill( now| this (job|application))?|start autofill)\s*$")
# Any ancestor (crossing shadow roots) whose tag/id/class matches this is considered Jobright UI.
JOBRIGHT_HOST_RE = os.environ.get("JOBRIGHT_HOST_RE", r"jobright")

PAGE_APPLY_NAMES = ("Apply for this job", "Apply for this role", "Apply for this position",
                    "Apply now", "Apply Now", "Apply", "I'm interested")


def _port_open() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def ensure_window() -> None:
    """Chrome on macOS keeps running after you close all its windows; with zero windows CDP
    attach fails ("Browser context management is not supported"). Open a blank tab if needed."""
    import json, urllib.request
    try:
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=5))
        if not any(t.get("type") == "page" for t in targets):
            urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{PORT}/json/new?about:blank", method="PUT"), timeout=5)
            time.sleep(1)
    except Exception:
        pass


JOBRIGHT_STORE = "https://chromewebstore.google.com/search/jobright"


def jobright_installed() -> bool:
    """True if any extension in the automation profile's manifest mentions Jobright."""
    ext = PROFILE_DIR / "Default" / "Extensions"
    if not ext.is_dir():
        return False
    for m in ext.glob("*/*/manifest.json"):
        try:
            if "jobright" in m.read_text(errors="ignore").lower():
                return True
        except Exception:
            pass
    return False


def ensure_chrome() -> None:
    if _port_open():
        return
    first_run = not PROFILE_DIR.exists()
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    args = [find_chrome(), f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE_DIR}",
            "--no-first-run", "--no-default-browser-check", "--restore-last-session",
            # keep tabs running normally while the window is behind other apps
            "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling"]
    if first_run or not jobright_installed():
        args.append(JOBRIGHT_STORE)
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(60):
        if _port_open():
            break
        time.sleep(0.5)
    else:
        sys.exit(f"Chrome did not open debug port {PORT}.\n"
                 f"Another Chrome is probably using {PROFILE_DIR} without it. Run ./jobs stop-chrome, then retry.")
    if first_run or not jobright_installed():
        sys.exit("\n" + ("First run: a new Chrome window opened (separate from your normal Chrome).\n"
                         if first_run else "Jobright is NOT installed in the automation Chrome.\n") +
                 "  1. In that window, sign in to Chrome (profile icon, top right) - optional but recommended.\n"
                 "  2. Install Jobright from the Chrome Web Store tab that just opened, then pin it.\n"
                 "  3. Click the Jobright icon and log in to your Jobright account.\n"
                 "  4. Run the same ./jobs open command again.\n")


# --------------------------------------------------------------------------- url rewrites
def form_url(url: str) -> str:
    u = url.rstrip("/")
    if "jobs.lever.co/" in u and not u.endswith("/apply"):
        return u + "/apply"
    if "jobs.ashbyhq.com/" in u and not u.endswith("/application"):
        return u + "/application"
    if "myworkdayjobs.com/" in u and "/apply" not in u:
        return u + "/apply/applyManually"
    return url


# --------------------------------------------------------------------------- page helpers
FIELD_SEL = ("input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=search]),"
             " textarea, select")


async def field_count(page) -> int:
    n = 0
    for fr in page.frames:
        try:
            n = max(n, await fr.locator(FIELD_SEL).count())
        except Exception:
            pass
    return n


async def dismiss_cookies(page) -> None:
    for name in ("Accept all", "Accept All Cookies", "Accept", "Reject all", "Decline"):
        try:
            b = page.get_by_role("button", name=re.compile(rf"^\s*{re.escape(name)}\s*$", re.I))
            if await b.count():
                await b.first.click(timeout=1200)
                return
        except Exception:
            continue


async def click_page_apply(page, ctx):
    """Click the site's own Apply button. Returns the page holding the form (may be a new tab)."""
    for name in PAGE_APPLY_NAMES:
        for role in ("button", "link"):
            try:
                b = page.get_by_role(role, name=re.compile(rf"^\s*{re.escape(name)}\s*$", re.I))
                if not await b.count() or not await b.first.is_visible():
                    continue
                before = set(ctx.pages)
                await b.first.click(timeout=4000)
                await page.wait_for_timeout(1500)
                new = [p for p in ctx.pages if p not in before]
                if new:
                    await new[0].wait_for_load_state("domcontentloaded")
                    return new[0]
                return page
            except Exception:
                continue
    return None


async def reach_form(page, ctx):
    deadline = time.time() + FORM_TIMEOUT_S
    clicked = 0
    while time.time() < deadline:
        if await field_count(page) >= 4:
            # Greenhouse etc.: form lower on the page — scroll it into view.
            try:
                await page.locator("form").last.scroll_into_view_if_needed(timeout=1500)
            except Exception:
                pass
            return page
        if clicked < 2:
            nxt = await click_page_apply(page, ctx)
            if nxt is not None:
                clicked += 1
                page = nxt
                continue
        await page.wait_for_timeout(1000)
    return page if await field_count(page) >= 1 else None


# JS: find Jobright's button anywhere (main DOM + open shadow roots), tag it, report it.
FIND_JS = r"""
([btnRe, hostRe, probe]) => {
  const B = new RegExp(btnRe, 'i'), H = new RegExp(hostRe, 'i');
  const isJR = el => { for (let n = el; n; n = n.parentNode || n.host) {
      if (n.nodeType !== 1) continue;
      const s = (n.tagName || '') + ' ' + (n.id || '') + ' ' + (typeof n.className === 'string' ? n.className : '');
      if (H.test(s)) return true; } return false; };
  const out = [];
  const visit = el => {
    const tag = el.tagName.toLowerCase();
    const clickable = tag === 'button' || el.getAttribute('role') === 'button' || tag === 'a';
    if (!clickable) return false;
    const txt = (el.innerText || el.textContent || '').trim();
    if (!txt || txt.length > 40) return false;
    const jr = isJR(el);
    if (probe) { if (jr) out.push({tag, txt, cls: String(el.className).slice(0, 80)}); return false; }
    if (!jr || !B.test(txt)) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || el.disabled) return false;
    el.setAttribute('data-ojb-target', '1');
    out.push({tag, txt});
    return true;
  };
  // Jobright's known button first (plasmo-csui#jobright-helper-plugin > shadow > button.auto-fill-button)
  const host = document.getElementById('jobright-helper-plugin');
  if (!probe && host && host.shadowRoot) {
    for (const b of host.shadowRoot.querySelectorAll('button.auto-fill-button')) if (visit(b)) return out;
  }
  const walk = root => {
    for (const el of root.querySelectorAll('*')) {
      if (visit(el)) return true;
      if (el.shadowRoot && walk(el.shadowRoot)) return true;
    }
    return false;
  };
  walk(document);
  return out;
}
"""


FILL_MIN_S = float(os.environ.get("JOBRIGHT_FILL_MIN_S", 6))    # keep the tab in front at least this long
FILL_MAX_S = float(os.environ.get("JOBRIGHT_FILL_MAX_S", 40))   # ...and at most this long
FILL_QUIET_S = 3.0                                               # done when nothing changed for this long
FILL_CONCURRENCY = int(os.environ.get("JOBRIGHT_FILL_CONCURRENCY", 1))  # --background: Jobright fills at once

FILLED_JS = """() => { let n = 0;
  for (const e of document.querySelectorAll('input, textarea, select')) {
    if (e.type === 'file') { n += (e.files ? e.files.length : 0) * 10; continue; }
    if (['hidden', 'submit', 'button'].includes(e.type)) continue;
    if ((e.type === 'checkbox' || e.type === 'radio') ? e.checked : (e.value || '').trim()) n++;
  }
  return n; }"""


async def wait_until_filled(page) -> None:
    """Keep this tab in front while Jobright fills it. Forms (React etc.) and the resume upload only
    register properly in the visible tab; switching away mid-fill leaves fields that *look* filled
    but fail validation ("This field is required", "resume failed to upload")."""
    start = last_change = time.time()
    last = None
    while True:
        total = 0
        for fr in page.frames:
            try:
                total += await fr.evaluate(FILLED_JS)
            except Exception:
                pass
        now = time.time()
        if total != last:
            last, last_change = total, now
        if now - start >= FILL_MAX_S or (now - start >= FILL_MIN_S and now - last_change >= FILL_QUIET_S):
            return
        await page.wait_for_timeout(500)


class _NoLock:
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False


async def _find_and_click(page, focus_lock: asyncio.Lock | None, background: bool = False) -> str | None:
    """Poll for Jobright's button for JOBRIGHT_WAIT_S; click it if it shows up."""
    deadline = time.time() + JOBRIGHT_WAIT_S
    while True:
        for fr in page.frames:
            try:
                hit = await fr.evaluate(FIND_JS, [JOBRIGHT_BUTTON_RE, JOBRIGHT_HOST_RE, False])
            except Exception:
                continue
            if not hit:
                continue
            async with (focus_lock or _NoLock()):   # parallel by default; --focus serializes
                if focus_lock and not background:   # background mode: limit concurrency, never steal the screen
                    await page.bring_to_front()
                    await page.wait_for_timeout(300)
                try:
                    await fr.locator("[data-ojb-target='1']").first.click(timeout=4000)
                except Exception:
                    await fr.evaluate("() => { const w = r => { for (const e of r.querySelectorAll('*')) {"
                                      " if (e.getAttribute('data-ojb-target')) { e.click(); return 1; }"
                                      " if (e.shadowRoot && w(e.shadowRoot)) return 1; } }; w(document); }")
                if focus_lock or background:
                    await wait_until_filled(page)    # let Jobright finish this tab before moving on
                else:
                    await page.wait_for_timeout(1200)
            return hit[0]["txt"]
        if time.time() >= deadline:
            return None
        await page.wait_for_timeout(250)


async def click_jobright(page, ctx, focus_lock: asyncio.Lock | None, background: bool = False) -> tuple[str | None, int]:
    """Wait 2s for Jobright; if it doesn't appear, refresh (and re-reach the form) and retry.
    Returns (button text or None, refreshes used)."""
    for attempt in range(JOBRIGHT_MAX_REFRESHES + 1):
        btn = await _find_and_click(page, focus_lock, background)
        if btn or attempt == JOBRIGHT_MAX_REFRESHES:
            return btn, attempt
        try:
            await page.reload(wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(500)
            page = await reach_form(page, ctx) or page
        except Exception:
            pass
    return None, JOBRIGHT_MAX_REFRESHES


# --------------------------------------------------------------------------- per tab

async def process(i: int, url: str, ctx, sem, focus_lock, results, browser=None):
    async with sem:
        page = await ctx.new_page()
        target = form_url(url)
        try:
            await page.goto(target, wait_until="domcontentloaded", timeout=45000)
        except Exception as e:
            if target != url:                       # rewrite failed -> try the original URL
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                except Exception:
                    results[i] = ("load-error", url, str(e)[:80]); return
            else:
                results[i] = ("load-error", url, str(e)[:80]); return
        await page.wait_for_timeout(1500)
        await dismiss_cookies(page)
        form_page = await reach_form(page, ctx)
    # release the load slot before the (slower) Jobright wait
    if form_page is None:
        results[i] = ("no-form", url, "couldn't find an application form"); return
    btn, refreshes = await click_jobright(form_page, ctx, focus_lock, background=browser is not None)
    if btn:
        results[i] = ("autofill-clicked", url, f"{btn}" + (f", after {refreshes} refresh(es)" if refreshes else ""))
    else:
        results[i] = ("no-jobright", url, f"not found after {refreshes} refreshes")


async def run_batch(path: str, focus: bool = True, background: bool = False) -> None:
    from playwright.async_api import async_playwright
    urls = [l.strip() for l in Path(path).read_text().splitlines() if l.strip().startswith("http")]
    if not urls:
        sys.exit(f"No URLs in {path}")
    ensure_chrome()
    print(f"Opening all {len(urls)} jobs from {path} at once ...")
    if background:
        print(f"Background mode: tabs fill {FILL_CONCURRENCY} at a time without taking over your screen.\n"
              "Keep using other apps; just don't minimize that Chrome window until the summary prints.")
    elif focus:
        print("Jobright fills one tab at a time with that tab in front (about 10-20s each).\n"
              "Don't click around in that Chrome window until the summary prints.")
    async with async_playwright() as p:
        ensure_window()
        browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}", timeout=120000)
        ctx = browser.contexts[0]
        lock = (asyncio.Semaphore(FILL_CONCURRENCY) if background else asyncio.Lock() if focus else None)
        sem, results = asyncio.Semaphore(len(urls)), {}
        await asyncio.gather(*(process(i, u, ctx, sem, lock, results, browser if background else None)
                               for i, u in enumerate(urls)))
        print()
        ok = 0
        for i in range(len(urls)):
            status, url, note = results.get(i, ("error", urls[i], ""))
            ok += status == "autofill-clicked"
            mark = {"autofill-clicked": "OK  ", "no-jobright": "JR? ", "no-form": "FORM", }.get(status, "ERR ")
            print(f"{mark} {i + 1:>2}. {url}  ({note})")
        print(f"\n{ok}/{len(urls)} tabs autofilling. Review and submit each tab; "
              "JR?/FORM tabs need a manual click.")
        # Disconnect only: Chrome and all tabs stay open.


async def probe(url: str) -> None:
    from playwright.async_api import async_playwright
    ensure_chrome()
    async with async_playwright() as p:
        ensure_window()
        browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}", timeout=120000)
        ctx = browser.contexts[0]
        page = await ctx.new_page()
        await page.goto(form_url(url), wait_until="domcontentloaded")
        page = await reach_form(page, ctx) or page
        await page.bring_to_front()
        await page.wait_for_timeout(6000)
        for fr in page.frames:
            try:
                for c in await fr.evaluate(FIND_JS, [JOBRIGHT_BUTTON_RE, JOBRIGHT_HOST_RE, True]) or []:
                    print(fr.url[:60], c)
            except Exception:
                pass
        hosts = await page.evaluate("() => [...document.querySelectorAll('*')].filter(e => /jobright/i.test("
                                    "e.tagName + ' ' + e.id + ' ' + e.className)).slice(0, 15).map(e => "
                                    "[e.tagName, e.id, String(e.className).slice(0, 60), !!e.shadowRoot])")
        print("Jobright-ish elements:", hosts or "NONE (closed shadow root or different naming)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batch", nargs="?", help="batch number (3 -> output/batches/3.txt) or a path to a file of URLs")
    ap.add_argument("--background", action="store_true",
                    help="fill tabs one at a time WITHOUT bringing Chrome to the front (keep working elsewhere)")
    ap.add_argument("--parallel", action="store_true",
                    help="click Jobright in all tabs at once (fastest, but forms may show 'field required')")
    ap.add_argument("--probe", metavar="URL", help="open one job and print the Jobright elements found")
    a = ap.parse_args()
    if a.probe:
        asyncio.run(probe(a.probe))
    elif a.batch:
        f = Path(os.path.expanduser(a.batch))
        if not f.exists() and (ROOT / a.batch).exists():
            f = ROOT / a.batch                       # e.g. output/other/1.txt from any directory
        if not f.exists() and a.batch.isdigit():
            f = BATCHES_DIR / f"{a.batch}.txt"
        if not f.exists():
            have = sorted(BATCHES_DIR.glob("*.txt"), key=lambda p: int(p.stem) if p.stem.isdigit() else 0)
            sys.exit(f"No batch '{a.batch}'. " + (f"Available: 1-{len(have)}." if have else
                                                   "Run ./jobs fetch first."))
        asyncio.run(run_batch(str(f), focus=not a.parallel, background=a.background))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
