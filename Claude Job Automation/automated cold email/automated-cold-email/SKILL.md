---
name: automated-cold-email
description: Job-search cold outreach. Builds a list of startups in a target industry, finds founders/CTOs/technical recruiters, gets verified work emails through Apollo, researches each company, and saves personalized emails as Gmail drafts with the right resume attached, plus a tracker. Use when someone wants to cold-email companies about roles.
---

# Automated cold email for job seekers

This skill turns "I want to reach founders and hiring teams directly" into ready-to-send Gmail drafts:
a researched company list → the right people at each company → verified work emails → one
personalized email per person, with the right resume attached → a tracker with send and follow-up dates.

Nothing is ever sent automatically. Every email lands in Gmail **Drafts** for the user to review and send.

---

## 0. Prerequisites (check these first, every run)

| Need | Why | How to check / fix |
|---|---|---|
| **Apollo.io connector** (required) | People search (free) + verified work emails (1 credit per matched person) | Search tools for `apollo`. If missing, tell the user to connect Apollo.io in their Claude connectors settings. |
| **Gmail connector** (required) | Creates drafts with attachments and the user's own signature | Search tools for `gmail` / `create_draft`. If missing, ask the user to connect Gmail. |
| **Two resumes** (required) | One domain-specific (e.g. `Resume_H.pdf` for healthcare) and one generic (`Resume_N.pdf`) | Ask the user to upload both in the chat. If they only have one, use it for every email. |
| **Gmail signature set up** (recommended) | Drafts use `includeSignature: true`, so the user's real signature is appended | Ask the user. If they have none, end the body with their name and contact line instead. |
| Web search (recommended) | Funding news and company research | Built in for most Claude setups. |
| Spreadsheet output (optional) | Tracker | A Sheets artifact, Google Sheets connector, or a `.csv` file. |
| Browser automation (optional) | LinkedIn lookups when Apollo has gaps | Claude in Chrome or similar. Not needed for the main flow. |

---

## 1. Collect inputs (ask in ONE message, offer defaults)

1. **Target roles**: e.g. "Applied AI Engineer, Forward Deployed Engineer, GenAI Engineer".
2. **Target industry/domain**: e.g. healthcare AI, fintech, devtools. Decides which resume goes on each email (see section 7).
3. **Locations**: anywhere in US / remote only / specific cities.
4. **Work authorization**: does the user need visa sponsorship? If yes, skip companies whose postings say "no sponsorship", "USC/GC only" or "must be authorized without sponsorship". Prefer companies with 30+ employees and Series A or later (very small seed startups rarely sponsor). **Never mention visa status in the emails unless the user asks.**
5. **Batch size**: default 25 companies (≈ 2 contacts each ≈ 50 Apollo credits).
6. **Tone**: default is "expert peer, concise, clearly a candidate" (section 6).
7. **Resumes**: confirm which file is domain-specific and which is generic.

Read both resumes fully. Pull out 6–10 quantified achievements (metrics, scale, named systems) and the core skills list. These become the "proof library" for emails.

---

## 2. Build the company list

Sources, in order of signal:
1. **Recent funding rounds (last 3–6 months)** in the target industry. Search queries like
   `"<industry> startup raises Series A <month year>"`, industry funding trackers, Rock Health / Crunchbase-style roundups. Recently funded companies are hiring.
2. Well-known growth-stage companies in the space (Series B+).
3. Optional: companies with live postings for the target roles (LinkedIn "Past 24 hours" job search, Apollo job-postings filters).

For each company record: name, one-line product description, latest round (only if verified from a news source), HQ, and why it fits the user's resume. Rank by fit.
Keep the final list to the batch size.

---

## 3. Resolve domains (free)

For each company call `apollo_organizations_lookup` with `q_organization_fuzzy_name`. Pick the right entity
(watch for name collisions: check the domain and that it is the company from the news, e.g. `knit.health` vs `knithealth.com`).

---

## 4. Find the people (free)

Call `apollo_mixed_people_api_search` with `q_organization_domains_list` = all domains (up to ~25 per call), `per_page: 100`, twice:

- **Leaders**: `person_titles: ["CEO","Co-Founder","Founder","CTO","Chief Technology Officer","Chief AI Officer","Chief Scientist"]`, `include_similar_titles: false`
- **Talent**: `person_titles: ["Technical Recruiter","Head of Talent","Talent Acquisition","Recruiter","Head of People","Recruiting Lead","Talent Partner"]`

Pick **2 contacts per company**:
- Under ~50 employees: CEO/founder + CTO.
- Larger: CTO (or VP Eng) + a **technical** recruiter (prefer titles with "technical", "engineering", "AI/ML"; skip GTM/sales recruiters).
- Skip people with `has_email: false`.

Show the user the shortlist as a table (company → contacts) before spending credits. Last names are masked until enrichment; that is normal.

---

## 5. Get verified emails (costs credits, confirm first)

1. Call `apollo_users_api_profile` with `include_credit_usage: true` and `include_waterfall_capability: true`.
2. Ask, using Apollo's required wording: "Found N contacts. Enriching all will use up to N credits. You have X credits remaining. Do you want to proceed?"
3. On yes, call `apollo_people_bulk_match` in batches of 10, passing **only the `id`** from the search for each person.
4. Parse results: name, title, email, `email_status` (keep `verified`), LinkedIn URL, company.

> Gotcha: Apollo's `apollo_agent_bulk_enrich` agent has misread person IDs as company IDs. If it starts "looking up company records", stop using it and use `apollo_people_bulk_match` directly.

---

## 6. Research each company and write the emails

### Research (per company, 2–3 minutes)
Use the Apollo organization data returned with each match (keywords, description), plus any news found in step 2.
Write down: **what they build, the hard technical problem behind it, and which 2–3 of the user's achievements map to it.**

### Email structure (100–135 words)

```
Subject: {Role} interested in contributing to {Company}

Hi {First},

{INSIGHT: one or two sentences on the hard problem behind their product, said like a practitioner.}

{PROOF: one or two sentences with the user's most relevant metrics for THIS company.}

Background: {one line: years of experience, core stack, degree}.

{CLOSE}

My resume is attached.
```

- `{Role}`: "Applied AI Engineer" by default, "Forward Deployed AI Engineer" for companies whose engineers sit with customers (integration-heavy, services-heavy). Adapt to the user's target roles.
- **CLOSE for founders/CTOs:** "I'd love to learn more about {Company} and the possibility of contributing to your mission, especially {their focus}. Would you be open to a 15-minute conversation?"
- **CLOSE for recruiters:** "I'd love to learn more about {Company} and the possibility of contributing to your mission. If you're hiring for {target role family} roles, I'd welcome a quick call." If a specific open role matches, name it.

### Writing rules
- Position the user as an expert who is also clearly a candidate. No begging, no "I know you're busy", no generic praise.
- Every company gets its own INSIGHT and PROOF. Never send one template to everyone.
- Use only facts you verified. Funding: mention a round only if a news source confirms it. Don't paraphrase a quote as if the person said it to you.
- Don't repeat the same metric in INSIGHT and PROOF; don't say "8+ practices" three times.
- Keep tenure claims exact ("2.5+ years", not a rounded "two years").
- Don't mention visa/sponsorship unless the user asks.
- **No custom signature block.** End with "My resume is attached." Gmail appends the user's signature. If their signature already starts with "Sincerely,", don't add "Best,".

Also write a **LinkedIn connection note** per contact (under 300 characters):
"Hi {First}, I build {one-line specialty}. {Company}'s work on {short focus} is close to my own; would be great to connect. - {Name}"

Show the user 1 leader email + 1 recruiter email and get approval on tone **before** creating all drafts.

---

## 7. Create Gmail drafts with the right resume

**Resume rule:** company in the user's specialty domain (e.g. healthcare: health tech, clinical AI, payers, providers, pharma/health services) → domain resume (`*_H.pdf`). Anything else → generic resume (`*_N.pdf`). Attach it as a clean filename like `Firstname_Lastname_Resume.pdf` so the H/N suffix is never visible.

For each contact call `create_draft` with:
- `to`, `subject`, `body` (plain text)
- `includeSignature: true`
- `attachments: [{"content": "sha256:<hex>:<absolute path to the PDF>", "filename": "Firstname_Lastname_Resume.pdf", "mimeType": "application/pdf"}]`
  (compute the hash with `sha256sum`; copy uploads into the working folder first)

After creating them:
- Open one draft (`get_draft`, format `RAW`), decode it, and confirm the attached PDF's sha256 matches the intended resume.
- Keep a list of every draft ID you created.

**Changing drafts later:** `update_draft` drops attachments. Create the new versions first, then delete the old drafts by ID. Deleting is permanent, so get an explicit yes and delete only drafts this skill created.

---

## 8. Tracker

Columns (most important first): Company · Contact · Title · Email · Status (dropdown: Draft in Gmail / Sent / Followed up / Replied / Call booked / No response) · Send on · Follow up on · Subject · What they do · LinkedIn · LinkedIn note.
Add a second tab with the follow-up template and sending tips. A blank CSV is in `templates/tracker_template.csv`.

---

## 9. Sending plan (tell the user)

- Send **20–25 per day** from Gmail to protect sender reputation. Split the batch across days in the tracker.
- Best window: Tue–Thu, 8–10am in the recipient's time zone.
- Send the LinkedIn note the same day as the email.
- Follow up after 5 business days, as a reply in the same thread (template in `templates/email_templates.md`).
- Strongest-fit companies first.

---

## 10. Safety and privacy

- Never send emails or LinkedIn messages on the user's behalf unless they explicitly approve that specific send.
- Always confirm Apollo credit spend before enrichment.
- Don't commit recipients' names or emails to any repository; the tracker lives in the user's own workspace.
- Don't fabricate facts about companies or people. If you can't verify something, leave it out.

## Files in this skill
- `templates/email_templates.md`: subject lines, leader/recruiter emails, LinkedIn note, follow-up, with filled examples.
- `templates/tracker_template.csv`: tracker header row.
- `scripts/generate_drafts.py`: turns `profile.json` + `companies.json` + Apollo contacts into `drafts.json` and `tracker.csv` (optional helper for agents that prefer scripted generation).
- `examples/`: example profile and company files showing the expected shapes.
