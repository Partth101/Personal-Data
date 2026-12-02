#!/usr/bin/env python3
"""Generate personalized cold-email drafts and a tracker from three JSON files.

Usage:
    python3 generate_drafts.py --profile profile.json --companies companies.json \
        --contacts contacts.json --out-dir out/ [--per-day 23] [--start 2026-12-02]

Inputs (see ../examples/ for the exact shapes):
  profile.json    who is writing: background line, role titles, resume files, specialty domains
  companies.json  one entry per company: insight, proof, focus, whether it is customer-facing
  contacts.json   people to email. Either a plain list of contacts, or raw Apollo
                  `apollo_people_bulk_match` results (objects with a "matches" list),
                  or a list of such results.

Outputs:
  out/drafts.json  [{to, subject, body, resume_file, kind, company, name, linkedin_note}]
  out/tracker.csv  one row per draft, with send and follow-up dates

The agent then calls Gmail `create_draft` once per entry in drafts.json, with
includeSignature=true and the resume in `resume_file` attached.
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys

RECRUITER_WORDS = ("recruit", "talent", "people", "sourcer", "hiring")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def flatten_contacts(raw):
    """Accept plain contacts or raw Apollo bulk_match responses."""
    items = raw if isinstance(raw, list) else [raw]
    out = []
    for item in items:
        if isinstance(item, dict) and "matches" in item:
            for m in item.get("matches") or []:
                if not m:
                    continue
                org = m.get("organization") or {}
                out.append({
                    "first_name": m.get("first_name") or "",
                    "name": m.get("name") or "",
                    "title": m.get("title") or "",
                    "email": m.get("email") or "",
                    "email_status": m.get("email_status") or "",
                    "linkedin": m.get("linkedin_url") or "",
                    "company": org.get("name") or "",
                    "company_domain": org.get("primary_domain") or "",
                })
        elif isinstance(item, dict):
            out.append(item)
    return out


def is_recruiter(title):
    t = (title or "").lower()
    return any(w in t for w in RECRUITER_WORDS) and "founder" not in t


def possessive(name):
    return name + ("'" if name.endswith("s") else "'s")


def find_company(contact, companies):
    dom = (contact.get("company_domain") or "").lower()
    name = (contact.get("company") or "").lower()
    for c in companies:
        if dom and dom == (c.get("domain") or "").lower():
            return c
    for c in companies:
        cname = c["name"].lower()
        if name and (name == cname or name.startswith(cname) or cname.startswith(name)):
            return c
    return None


def build(profile, companies, contacts):
    drafts, skipped = [], []
    specialty = {d.lower() for d in profile.get("specialty_domains", [])}
    for p in contacts:
        if p.get("email_status") and p["email_status"] != "verified":
            skipped.append((p.get("name"), "email not verified"))
            continue
        if not p.get("email"):
            skipped.append((p.get("name"), "no email"))
            continue
        c = find_company(p, companies)
        if not c:
            skipped.append((p.get("name"), f"no company entry for {p.get('company') or p.get('company_domain')}"))
            continue
        first = p.get("first_name") or (p.get("name") or "").split(" ")[0] or "there"
        role = profile["roles"]["customer_facing"] if c.get("customer_facing") else profile["roles"]["default"]
        subject = f"{role} interested in contributing to {c['name']}"
        recruiter = is_recruiter(p.get("title"))
        if recruiter:
            if c.get("open_role"):
                close = (f"I'd love to learn more about {c['name']} and the possibility of contributing to your mission, "
                         f"and I'd be glad to be considered for the {c['open_role']} role. Open to a quick call?")
            else:
                close = (f"I'd love to learn more about {c['name']} and the possibility of contributing to your mission. "
                         f"If you're hiring for {profile['recruiter_role_family']} roles, I'd welcome a quick call.")
        else:
            close = (f"I'd love to learn more about {c['name']} and the possibility of contributing to your mission, "
                     f"especially {c['focus']}. Would you be open to a 15-minute conversation?")
        body = "\n\n".join([
            f"Hi {first},",
            c["insight"],
            c["proof"],
            f"Background: {profile['background_line']}",
            close,
            "My resume is attached.",
        ])
        if profile.get("signoff_in_body"):
            body += "\n\n" + profile["signoff_in_body"]
        in_specialty = (c.get("industry_domain") or "").lower() in specialty
        resume = profile["resumes"]["domain"] if in_specialty else profile["resumes"]["generic"]
        note = (f"Hi {first}, I build {profile['linkedin_specialty']}. "
                f"{possessive(c['name'])} work on {c.get('short_focus') or c['focus']} is close to my own; "
                f"would be great to connect. - {profile['name'].split(' ')[0]}")
        if len(note) > 300:
            note = note[:297] + "..."
        drafts.append({
            "company": c["name"], "name": p.get("name"), "title": p.get("title"), "to": p["email"],
            "kind": "recruiter" if recruiter else "leader", "subject": subject, "body": body,
            "resume_file": resume, "resume_type": "H" if in_specialty else "N",
            "linkedin": p.get("linkedin") or "", "linkedin_note": note,
            "what_they_do": c.get("what_they_do", ""), "words": len(body.split()),
        })
    return drafts, skipped


def business_days(start, n):
    d = start
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--companies", required=True)
    ap.add_argument("--contacts", required=True)
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--per-day", type=int, default=23)
    ap.add_argument("--start", default=None, help="first send date, YYYY-MM-DD (default: next business day)")
    args = ap.parse_args()

    profile = load(args.profile)
    companies = load(args.companies)
    contacts = flatten_contacts(load(args.contacts))
    drafts, skipped = build(profile, companies, contacts)

    start = dt.date.fromisoformat(args.start) if args.start else business_days(dt.date.today(), 1)
    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "drafts.json"), "w", encoding="utf-8") as f:
        json.dump(drafts, f, indent=1, ensure_ascii=False)
    with open(os.path.join(args.out_dir, "tracker.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Company", "Contact", "Title", "Email", "Status", "Send on", "Follow up on", "Subject",
                    "What they do", "LinkedIn", "LinkedIn note", "Resume sent (H/N)"])
        for i, d in enumerate(drafts):
            send = start if i < args.per_day else business_days(start, i // args.per_day)
            follow = business_days(send, 5)
            w.writerow([d["company"], d["name"], d["title"], d["to"], "Draft in Gmail", send.isoformat(),
                        follow.isoformat(), d["subject"], d["what_they_do"], d["linkedin"], d["linkedin_note"],
                        d["resume_type"]])

    print(f"{len(drafts)} drafts written to {args.out_dir}/drafts.json")
    if drafts:
        words = [d["words"] for d in drafts]
        print(f"words per email: {min(words)}-{max(words)}")
    for name, why in skipped:
        print(f"skipped {name}: {why}", file=sys.stderr)


if __name__ == "__main__":
    main()
