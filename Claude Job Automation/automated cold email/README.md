# Automated cold email (job search)

A Claude skill that runs founder and recruiter cold outreach for you. You give it your resumes and the kind of companies you want. It gives you back personalized, ready-to-send **Gmail drafts** (resume attached) and a tracker.

What it does, end to end:

1. Builds a list of startups in your target industry (recent funding news first, since funded companies are hiring).
2. Finds the right people at each one (CEO/CTO at small startups, CTO + technical recruiter at bigger ones) with **Apollo.io**.
3. Gets their **verified work emails** (Apollo, 1 credit per person, always confirmed with you first).
4. Researches what each company actually builds and writes a short, specific email: one insight about their problem, your most relevant numbers, your background, and a clear ask.
5. Saves every email as a **Gmail draft** with your own Gmail signature and the right resume: domain resume for your specialty industry, generic resume for everything else.
6. Builds a tracker with send dates (20–25/day), follow-up dates, LinkedIn notes and a follow-up template.

**Nothing is sent automatically.** You review the drafts and hit send.

---

## What you need to do (one-time setup, ~10 minutes)

### 1. Add the skill to Claude
- **Claude (web/desktop):** zip the `automated-cold-email` folder (the one containing `SKILL.md`) and upload it as a custom skill (Settings → Capabilities → Skills).
- **Claude Code:** copy the `automated-cold-email` folder into `~/.claude/skills/`.
- **Other AI agents (Cursor, custom agents, etc.):** give the agent `automated-cold-email/SKILL.md` as its instructions. The agent also needs an Apollo.io MCP server and a Gmail MCP server/connector, with the same tool names or equivalents.

### 2. Connect two apps
- **Apollo.io**: finds people and verified emails. A free account works to start. Each verified email costs 1 credit, and the skill always asks before spending.
- **Gmail**: lets Claude create drafts (it never sends without your OK).

In Claude, both are under Settings → Connectors.

### 3. Set up your Gmail signature
Gmail → Settings → Signature. The drafts use your real signature, so set your name, email, phone and LinkedIn there.

### 4. Prepare two resumes (PDF)
- `YourName_Resume_H.pdf`: tuned for your specialty industry (for example healthcare: clinical terms, regulations, domain tools).
- `YourName_Resume_N.pdf`: general version for every other industry.

Only have one resume? That works too; it'll be used for every email.

---

## How to run it

Start a chat, upload both resumes, and paste something like:

> Use the automated cold email skill. I'm looking for **[roles, e.g. Applied AI Engineer / Forward Deployed Engineer]** roles at **[industry, e.g. healthcare AI]** startups, **[location, e.g. anywhere in the US]**. I **[do / don't]** need visa sponsorship. Start with **25 companies**. My healthcare resume is the H file and the generic one is the N file.

Claude will:
1. Ask any missing questions in one message.
2. Show you the company list and the people it picked (free).
3. Ask before spending Apollo credits on emails.
4. Show you two sample emails (one to a founder/CTO, one to a recruiter) for your approval.
5. Create all the drafts and the tracker.

Then you:
- Open Gmail → Drafts, skim each one, and send **20–25 a day** (Tue–Thu mornings work best).
- Send the LinkedIn connection note from the tracker the same day.
- Mark the tracker Status as you go, and use the follow-up template after 5 business days.

---

## Costs
- Apollo: about **2 credits per company** (2 contacts). A 25-company batch ≈ 50 credits.
- Everything else uses your existing Claude, Gmail and web search.

## Tips from the first run
- Recently funded companies (last 3–6 months) reply most.
- Two people per company is the sweet spot: the technical leader plus a technical recruiter.
- If you need sponsorship, skip postings that say "no sponsorship" or "USC/GC only", and lean toward Series A+ companies with 30+ people.
- Keep the emails short (100–135 words), specific to the company, and confident, written like an expert peer who also wants to join.
- Don't put the people you contact (names/emails) in a public repo; keep the tracker private.

## Folder contents
```
automated cold email/
├── README.md                     ← you are here
└── automated-cold-email/         ← the skill (upload/copy this folder)
    ├── SKILL.md                  ← full instructions Claude follows
    ├── templates/
    │   ├── email_templates.md    ← subjects, emails, LinkedIn note, follow-up, examples
    │   └── tracker_template.csv  ← tracker columns
    ├── scripts/
    │   └── generate_drafts.py    ← optional helper: JSON inputs → drafts.json + tracker.csv
    └── examples/                 ← sample profile / companies / contacts files
```
