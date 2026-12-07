#!/usr/bin/env python
"""Unattended run: go through every batch from the last fetch, 30 tabs at a time. For each tab:
reach the application form, let Jobright autofill it, click the site's Submit button, and confirm
the application went through. Submitted jobs are removed from the batches, so `./jobs list` and
`./jobs open N` afterwards only show what is left for you to do by hand.

    ./jobs auto                 # all batches, submitting
    ./jobs auto --dry-run       # do everything except click Submit (test the setup)
    ./jobs auto --max-submits 50
    ./jobs nightly              # fetch + auto (what the 3am schedule runs)

A job is only marked submitted when a confirmation is seen (thank-you page / "application received").
Anything uncertain is left for you: CAPTCHA, email verification code, empty required fields, no
Jobright button, no Submit button, or no confirmation after clicking.

Output:
    output/applied.csv                  every confirmed submission (fetch skips these in future)
    output/runs/<date>/summary.md       what happened to every job in this run
    output/runs/<date>/shots/           a screenshot of each form right before Submit
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# The unattended run uses its OWN Chrome profile + port, so a stuck tab in the Chrome you browse with
# can't block it, and it can quit/restart Chrome between groups of 30. Cloned once from your profile
# (Jobright stays installed and logged in).
MAIN_PROFILE = Path(os.environ.get("JOBRIGHT_CHROME_PROFILE", "~/.jobright-chrome")).expanduser()
AUTO_PROFILE = Path(os.environ.get("JOBRIGHT_AUTO_PROFILE", "~/.jobright-chrome-auto")).expanduser()
os.environ["JOBRIGHT_CHROME_PROFILE"] = str(AUTO_PROFILE)
os.environ["JOBRIGHT_CDP_PORT"] = os.environ.get("JOBRIGHT_AUTO_CDP_PORT", "9223")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import open_batch as ob  # noqa: E402

CLONE_SKIP = ["Cache", "Code Cache", "GPUCache", "DawnCache", "GrShaderCache", "ShaderCache",
              "Service Worker/CacheStorage", "Sessions", "Current Session", "Current Tabs",
              "Last Session", "Last Tabs", "Singleton*", "RunningChromeVersion", "*.lock"]


def clone_profile() -> None:
    """Sync your Jobright Chrome profile (extensions + logins) into the unattended profile, without
    your open tabs. Runs at the start of every `./jobs auto`; rsync only copies what changed, so a
    fresh Jobright login in `./jobs open` is picked up automatically."""
    if not MAIN_PROFILE.exists():
        if AUTO_PROFILE.exists():
            return
        sys.exit(f"{MAIN_PROFILE} not found. Run ./jobs open 1 once to install Jobright and log in first.")
    if not shutil.which("rsync"):
        sys.exit("rsync is required (Ubuntu: sudo apt install -y rsync).")
    kill_auto_chrome()
    cmd = ["rsync", "-a", "--delete"] + [f"--exclude={x}" for x in CLONE_SKIP] + \
          [f"{MAIN_PROFILE}/", f"{AUTO_PROFILE}/"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode not in (0, 23, 24):          # 23/24 = some files vanished/unreadable mid-copy: fine
        sys.exit(f"Copying the Chrome profile failed: {r.stderr[:300]}")
    print(f"Synced {MAIN_PROFILE} -> {AUTO_PROFILE} (Jobright + logins, no tabs).", flush=True)


def kill_auto_chrome() -> None:
    subprocess.run(["pkill", "-f", f"user-data-dir={AUTO_PROFILE}"], check=False)
    for _ in range(20):
        if not ob._port_open():
            break
        time.sleep(0.5)
    time.sleep(1)

ROOT = ob.ROOT
OUT = ROOT / "output"
BATCHES = OUT / "batches"
APPLIED = OUT / "applied.csv"

SUBMIT_RE = re.compile(r"^\s*(submit|submit (your )?application|send application|apply|submit & apply)\s*$", re.I)
CONFIRM_WAIT_S = 25

# Marks every <input>/<button> that is a site Submit button (outside Jobright's UI), returns their texts.
FIND_SUBMIT_JS = r"""
([reSrc]) => {
  const R = new RegExp(reSrc, 'i');
  const isJR = el => { for (let n = el; n; n = n.parentNode || n.host) {
      if (n.nodeType === 1 && /jobright/i.test((n.tagName||'')+' '+(n.id||'')+' '+(typeof n.className==='string'?n.className:''))) return true; }
    return false; };
  document.querySelectorAll('[data-ojb-submit]').forEach(e => e.removeAttribute('data-ojb-submit'));
  const cands = [...document.querySelectorAll('button, input[type=submit], [role=button]')];
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const hits = cands.filter(e => !isJR(e) && vis(e) && R.test((e.innerText || e.value || '').trim()));
  // prefer type=submit / inside a form
  hits.sort((a, b) => ((b.type === 'submit') + !!b.closest('form')) - ((a.type === 'submit') + !!a.closest('form')));
  if (hits.length) hits[0].setAttribute('data-ojb-submit', '1');
  return hits.map(e => (e.innerText || e.value || '').trim()).slice(0, 3);
}
"""

# Required fields that are visible and still empty.
EMPTY_REQUIRED_JS = r"""
() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const out = [];
  const radios = new Set();
  for (const e of document.querySelectorAll('input, textarea, select')) {
    const req = e.required || e.getAttribute('aria-required') === 'true';
    if (!req || ['hidden', 'submit', 'button'].includes(e.type)) continue;
    let empty;
    if (e.type === 'file') {
      // ATS often keep the real file input hidden and show the uploaded filename instead
      const box = e.closest('[class*=upload], [class*=Upload], [class*=file], fieldset, .field') || e.parentElement;
      empty = !(e.files && e.files.length) && !/\.(pdf|docx?|txt|rtf)\b/i.test(box ? box.innerText : '');
      if (empty) out.push('file:' + (e.name || e.id || 'resume'));
      continue;
    }
    if (!vis(e)) continue;
    if (e.type === 'radio') {
      if (radios.has(e.name)) continue; radios.add(e.name);
      empty = !document.querySelector(`input[type=radio][name="${CSS.escape(e.name)}"]:checked`);
    } else if (e.type === 'checkbox') empty = !e.checked;
    else empty = !(e.value || '').trim();
    if (empty) {
      const lab = (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || e.name || e.id;
      out.push(String(lab).trim().slice(0, 50));
    }
  }
  return out;
}
"""

CAPTCHA_JS = r"""
() => {
  for (const f of document.querySelectorAll('iframe')) {
    const s = f.src || '', r = f.getBoundingClientRect();
    const shown = f.checkVisibility ? f.checkVisibility({visibilityProperty: true, opacityProperty: true}) : f.offsetParent !== null;
    const big = shown && r.width > 60 && r.height > 60;
    if (big && /recaptcha\/(api2|enterprise)\/(anchor|bframe)|hcaptcha\.com|challenges\.cloudflare\.com|turnstile/i.test(s)) return s.slice(0, 60);
  }
  return '';
}
"""

# Jobright's side panel says e.g. "18/18 required fields filled". Read it through its shadow roots.
JR_STATUS_JS = r"""
() => {
  const texts = [];
  const walk = root => { for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) { texts.push(el.shadowRoot.textContent || ''); walk(el.shadowRoot); } } };
  walk(document);
  const m = texts.join(' ').replace(/\s+/g, ' ').match(/(\d+)\s*\/\s*(\d+)\s*required fields? filled/i);
  return m ? [parseInt(m[1]), parseInt(m[2])] : null;
}
"""


async def jr_status(page):
    for _, r in await frames_eval(page, JR_STATUS_JS):
        return r
    return None


async def wait_for_jobright(page, max_s: float = 75) -> tuple[int, int] | None:
    """After clicking Autofill: wait until Jobright's panel shows N/N required filled and the form
    has stopped changing, or until max_s. Returns the last (filled, total) seen, or None."""
    start = time.time()
    last_sig, last_change, st = None, time.time(), None
    while time.time() - start < max_s:
        st = await jr_status(page)
        total = 0
        for fr in page.frames:
            try:
                total += await fr.evaluate(ob.FILLED_JS)
            except Exception:
                pass
        sig = (st, total)
        if sig != last_sig:
            last_sig, last_change = sig, time.time()
        quiet = time.time() - last_change
        if st and st[1] and st[0] >= st[1] and quiet >= 3:
            return st
        if time.time() - start > 20 and quiet >= 10:     # nothing moving any more
            return st
        await page.wait_for_timeout(700)
    return st


SUCCESS_TEXT = re.compile(
    r"thank(s| you) for (applying|your application|submitting)|application (has been |was )?(successfully )?"
    r"(submitted|received|sent)|we('ve| have) received your application|successfully (submitted|applied)|"
    r"your application (is|has been) (in|submitted|received)", re.I)
SUCCESS_URL = re.compile(r"/(confirmation|thanks|thank-you|thank_you|submitted|success)\b", re.I)
VERIFY_TEXT = re.compile(r"(security|verification) code|enter the code|code (was )?sent to your email", re.I)


async def body_text(page) -> str:
    parts = []
    for fr in page.frames:
        try:
            parts.append(await fr.evaluate("() => document.body ? document.body.innerText : ''"))
        except Exception:
            pass
    return "\n".join(parts)


async def frames_eval(page, js, arg=None):
    """Run js in every frame; return list of (frame, result) with truthy results."""
    out = []
    for fr in page.frames:
        try:
            r = await (fr.evaluate(js, arg) if arg is not None else fr.evaluate(js))
            if r:
                out.append((fr, r))
        except Exception:
            pass
    return out


async def try_submit(page, shot: Path, dry_run: bool, st) -> tuple[str, str]:
    """Returns (status, note). status: submitted | would-submit | needs-you"""
    await page.bring_to_front()
    if await frames_eval(page, CAPTCHA_JS):
        return "needs-you", "CAPTCHA on the form"
    if st:                                   # trust Jobright's own required-field count
        if st[0] < st[1]:
            return "needs-you", f"Jobright filled {st[0]}/{st[1]} required fields"
    else:                                    # no panel: fall back to our own check
        empty = []
        for _, r in await frames_eval(page, EMPTY_REQUIRED_JS):
            empty += r
        if empty:
            return "needs-you", f"{len(empty)} required field(s) empty: " + "; ".join(empty[:4])
    hits = await frames_eval(page, FIND_SUBMIT_JS, [SUBMIT_RE.pattern])
    if not hits:
        return "needs-you", "no Submit button found"
    frame, labels = hits[0]
    try:
        await page.screenshot(path=str(shot), full_page=True, type="jpeg", quality=45)
    except Exception:
        pass
    if dry_run:
        return "would-submit", f"all checks passed, would click '{labels[0]}'"

    before_url, before_text = page.url, await body_text(page)
    try:
        btn = frame.locator("[data-ojb-submit='1']").first
        await btn.scroll_into_view_if_needed(timeout=3000)
        await btn.click(timeout=5000)
    except Exception as e:
        return "needs-you", f"could not click Submit ({str(e)[:60]})"

    deadline = time.time() + CONFIRM_WAIT_S
    while time.time() < deadline:
        await page.wait_for_timeout(1000)
        # a click can open the confirmation in another page of the same tab group; check the URL first
        if page.url != before_url and SUCCESS_URL.search(page.url):
            return "submitted", f"confirmation page {page.url[:80]}"
        txt = await body_text(page)
        new = txt.replace(before_text, "") if before_text else txt
        if SUCCESS_TEXT.search(new) and not SUCCESS_TEXT.search(before_text):
            return "submitted", "confirmation message shown"
        if SUCCESS_TEXT.search(txt) and await ob.field_count(page) == 0:
            return "submitted", "form replaced by confirmation"
        if VERIFY_TEXT.search(new):
            return "needs-you", "asks for an email verification code (form is filled, enter the code)"
        if await frames_eval(page, CAPTCHA_JS):
            return "needs-you", "CAPTCHA appeared after Submit"
    return "needs-you", "clicked Submit but no confirmation seen (check errors on the form)"


async def handle_tab(i, url, ctx, load_sem, focus_lock, run_dir, dry_run, results, budget):
    async with load_sem:
        page = await ctx.new_page()
        target = ob.form_url(url)
        try:
            await page.goto(target, wait_until="domcontentloaded", timeout=45000)
        except Exception:
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            except Exception as e:
                results[i] = ("needs-you", url, f"page did not load ({str(e)[:50]})"); return
        await page.wait_for_timeout(1500)
        await ob.dismiss_cookies(page)
        form = await ob.reach_form(page, ctx)
    if form is None:
        results[i] = ("needs-you", url, "no application form found"); return
    if "myworkdayjobs.com" in form.url:
        results[i] = ("needs-you", url, "Workday needs a login"); return
    async with focus_lock:   # one tab in front at a time: fill, then submit
        await form.bring_to_front()
        btn, _ = await ob.click_jobright(form, ctx, None, background=False)
        if not btn:
            results[i] = ("needs-you", url, "Jobright button never appeared"); return
        st = await wait_for_jobright(form)
        if budget["left"] <= 0 and not dry_run:
            results[i] = ("needs-you", url, "filled; nightly submit cap reached"); return
        status, note = await try_submit(form, run_dir / "shots" / f"{i + 1:03d}.jpg", dry_run, st)
        if st:
            note += f" [Jobright {st[0]}/{st[1]}]"
        if status == "submitted":
            budget["left"] -= 1
        results[i] = (status, url, note)


def load_applied() -> set[str]:
    if not APPLIED.exists():
        return set()
    with APPLIED.open() as f:
        return {r["url"] for r in csv.DictReader(f)}


def record_applied(rows: list[tuple[str, str]]) -> None:
    new = not APPLIED.exists()
    with APPLIED.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "url", "note"])
        for url, note in rows:
            w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M"), url, note])


def rewrite_batches(remaining: list[str], size: int) -> int:
    for f in BATCHES.glob("*.txt"):
        f.unlink()
    n = 0
    for k in range(0, len(remaining), size):
        n += 1
        (BATCHES / f"{n}.txt").write_text("\n".join(remaining[k:k + size]) + "\n")
    return n


async def run(dry_run: bool, chunk: int, max_submits: int, limit: int = 0) -> None:
    from playwright.async_api import async_playwright
    files = sorted(BATCHES.glob("*.txt"), key=lambda p: int(p.stem) if p.stem.isdigit() else 0)
    if not files:
        # not an error: a fetch that found no new jobs leaves no batches (nightly should still succeed)
        print("No batches: nothing new to apply to (or run ./jobs fetch first).")
        return
    applied = load_applied()
    urls, seen = [], set()
    for f in files:
        for line in f.read_text().splitlines():
            u = line.strip()
            if u.startswith("http") and u not in seen and u not in applied:
                seen.add(u); urls.append(u)
    if limit > 0:                      # test on the first N jobs only; the rest stay untouched
        rest, urls = urls[limit:], urls[:limit]
    else:
        rest = []
    run_dir = OUT / "runs" / datetime.now().strftime("%Y-%m-%d_%H%M")
    (run_dir / "shots").mkdir(parents=True, exist_ok=True)
    mode = "DRY RUN (no Submit clicks)" if dry_run else "SUBMITTING"
    print(f"{mode}: {len(urls)} jobs, {chunk} tabs at a time. Log: {run_dir}", flush=True)

    clone_profile()
    if not ob.jobright_installed():
        sys.exit(f"Jobright is not installed in {AUTO_PROFILE}. Install it and log in via ./jobs open 1, "
                 f"then run ./jobs auto --reclone.")
    results: dict[int, tuple[str, str, str]] = {}
    aborted = ""
    budget = {"left": max_submits if max_submits > 0 else 10 ** 9}
    t0 = time.time()
    async with async_playwright() as p:
        for start in range(0, len(urls), chunk):
            part = list(enumerate(urls))[start:start + chunk]
            # fresh Chrome for every group of 30: open, fill+submit, then quit Chrome completely
            kill_auto_chrome()
            ob.ensure_chrome()
            ob.ensure_window()
            browser = await p.chromium.connect_over_cdp(f"http://127.0.0.1:{ob.PORT}", timeout=120000)
            ctx = browser.contexts[0]
            lock, load_sem = asyncio.Lock(), asyncio.Semaphore(chunk)
            try:
                await asyncio.gather(*(handle_tab(i, u, ctx, load_sem, lock,
                                                  run_dir, dry_run, results, budget) for i, u in part))
            finally:
                for pg in list(ctx.pages):          # close the tabs (no session restore next time)
                    try:
                        await pg.close()
                    except Exception:
                        pass
                try:
                    await browser.close()
                except Exception:
                    pass
                kill_auto_chrome()
            # health check: if Jobright showed up on none of the forms, it is missing or logged out
            notes = [results.get(i, ("", "", ""))[2] for i, _ in part]
            reached = [n for n in notes if not n.startswith(("page did not load", "no application form", "Workday"))]
            if len(reached) >= 5 and all(n.startswith("Jobright button never appeared") for n in reached):
                aborted = ("STOPPED EARLY: Jobright's button appeared on none of the forms in a group of "
                           f"{len(part)}. Jobright is probably logged out or missing in {AUTO_PROFILE}. "
                           "Fix: ./jobs open 1, log in to Jobright, then run ./jobs auto again.")
                print(aborted, flush=True)
            sub = [results[i] for i, _ in part if results.get(i, ("",))[0] == "submitted"]
            if sub and not dry_run:
                record_applied([(u, n) for _, u, n in sub])
            done = start + len(part)
            n_ok = sum(1 for r in results.values() if r[0] in ("submitted", "would-submit"))
            print(f"  {done}/{len(urls)} processed | {n_ok} {'would submit' if dry_run else 'submitted'} | "
                  f"{(time.time() - t0) / 60:.0f} min", flush=True)
            if aborted:
                break

    # leftovers -> batches for the morning
    left = [u for i, u in enumerate(urls) if results.get(i, ("needs-you",))[0] != "submitted"] + rest
    n_batches = rewrite_batches(left, chunk)

    by = {}
    for i, u in enumerate(urls):
        st, _, note = results.get(i, ("needs-you", u, "not processed"))
        by.setdefault(st, []).append((i + 1, u, note))
    L = [f"# Auto-apply run {run_dir.name} — {mode}", "",
         f"- Jobs: {len(urls)}",
         f"- {'Would submit' if dry_run else 'Submitted'}: {len(by.get('would-submit' if dry_run else 'submitted', []))}",
         f"- Left for you: {len(left)} (in output/batches/1..{n_batches}.txt, run ./jobs open 1)",
         f"- Took {(time.time() - t0) / 60:.0f} min", ""] + ([f"**{aborted}**", ""] if aborted else [])
    for st in ("submitted", "would-submit", "needs-you"):
        if by.get(st):
            L.append(f"\n## {st} ({len(by[st])})\n")
            L += [f"- {n:03d}. {u}  — {note}" for n, u, note in by[st]]
    (run_dir / "summary.md").write_text("\n".join(L) + "\n")
    (OUT / "last_run.md").write_text("\n".join(L) + "\n")
    print("\n" + "\n".join(L[:6]))
    print(f"Full summary: {run_dir / 'summary.md'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="fill and check everything, but never click Submit")
    ap.add_argument("--chunk", type=int, default=30, help="tabs open at a time (default 30)")
    ap.add_argument("--max-submits", type=int, default=0, help="stop submitting after this many (0 = no cap)")
    ap.add_argument("--limit", type=int, default=0, help="only process the first N jobs (for testing)")
    ap.add_argument("--reclone", action="store_true",
                    help="re-copy your Jobright Chrome profile into the automation profile (e.g. after re-login)")
    a = ap.parse_args()
    if a.reclone:                             # full fresh copy instead of an incremental sync
        kill_auto_chrome()
        shutil.rmtree(AUTO_PROFILE, ignore_errors=True)

    asyncio.run(run(a.dry_run, a.chunk, a.max_submits, a.limit))


if __name__ == "__main__":
    main()
