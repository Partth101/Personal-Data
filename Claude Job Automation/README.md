# Claude Job Automation

Claude skills that automate parts of a job search. Each folder holds one automation with its own README and setup steps.

| Automation | What it does |
|---|---|
| [automated cold email](./automated%20cold%20email/) | Finds startups in your target industry, the right founders/CTOs/recruiters, their verified emails (Apollo), and writes personalized Gmail drafts with the right resume attached, plus a tracker. |
| [job-batch-apply](./job-batch-apply/) | Fetches every AI/ML job posted in the last 24h from ~23k Greenhouse/Lever/Ashby boards, splits them into batches of 30, and opens a batch in Chrome on the application forms with Jobright autofill started. Two commands: `./jobs fetch`, `./jobs open 1`. |
