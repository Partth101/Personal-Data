# Email templates

Placeholders are in `{braces}`. Write a fresh INSIGHT and PROOF for every company. These templates set the shape, not the content.

## Subject lines

- `Applied AI Engineer interested in contributing to {Company}`
- `Forward Deployed AI Engineer interested in contributing to {Company}` (customer-facing / integration-heavy companies)
- Swap the role for the user's target title (e.g. "ML Engineer", "Data Engineer", "Product Engineer").

## Founder / CTO / engineering leader

```
Hi {First},

{INSIGHT about the hard problem behind their product, 1–2 sentences.}

{PROOF: the user's 1–2 most relevant achievements with numbers.}

Background: {role}, {N}+ years in {field}. {Core stack}. {Degree, school}.

I'd love to learn more about {Company} and the possibility of contributing to your mission, especially {their focus area}. Would you be open to a 15-minute conversation?

My resume is attached.
```

## Recruiter / talent partner

```
Hi {First},

{INSIGHT, same as the leader email for this company.}

{PROOF, same as the leader email for this company.}

Background: {role}, {N}+ years in {field}. {Core stack}. {Degree, school}.

I'd love to learn more about {Company} and the possibility of contributing to your mission. If you're hiring for {role family} roles, I'd welcome a quick call.

My resume is attached.
```

If a specific open role fits, name it: "...and I'd be glad to be considered for the {Exact Role Title} role. Open to a quick call?"

## LinkedIn connection note (under 300 characters)

```
Hi {First}, I build {one-line specialty} across {scale}. {Company}'s work on {short focus} is close to my own; would be great to connect. - {Name}
```

## Day-5 follow-up (reply in the same thread)

```
Hi {First},

Following up on my note below. I'd still love to learn more about {Company} and the possibility of contributing to your mission. Happy to walk through {one concrete thing you built, e.g. "how we took clinical extraction from 36% to 95%"} if that's useful.

Would 15 minutes next week work?
```

---

## Filled examples (from the original run, healthcare AI, Applied AI Engineer)

**Kidney-care company, CTO**

> Subject: Applied AI Engineer interested in contributing to Strive Health
>
> Hi Alex,
>
> Kidney care runs on lab trends and timely chart context, and in nephrology both are harder than they look because labs come from many vendors.
>
> I work with 8+ nephrology practices every week. I built LOINC normalization across 4M+ lab observations for cross-vendor trending, and nightly pre-visit pipelines that precompute charts for 1,000+ patients.
>
> Background: applied AI engineer, 5+ years in data and AI. Python/Go on AWS EKS, RAG and MCP, multi-agent systems, LLM evals. MS in AI, Boston University.
>
> I'd love to learn more about Strive Health and the possibility of contributing to your mission, especially your kidney care platform. Would you be open to a 15-minute conversation?
>
> My resume is attached.

**Claims-automation company, technical recruiter**

> Subject: Forward Deployed AI Engineer interested in contributing to Candid Health
>
> Hi Sam,
>
> Claims automation depends on clean data coming out of every customer's EHR, and the fastest way to get there is engineers who sit with customers.
>
> That's my current role: engineering point of contact for 8+ practices, owning their FHIR R4/HL7 v2 integrations and shipping LLM pipelines that extract diagnoses, ICD-10 codes and orders at 95% accuracy.
>
> Background: applied AI engineer, 5+ years in data and AI. Python/Go on AWS EKS, RAG and MCP, multi-agent systems, LLM evals. MS in AI, Boston University.
>
> I'd love to learn more about Candid Health and the possibility of contributing to your mission. If you're hiring for applied AI or forward-deployed engineering roles, I'd welcome a quick call.
>
> My resume is attached.

## What makes an INSIGHT good

- It names the **hard part** of their product (traceability, data quality across vendors, integration depth, evals that survive model updates), not their marketing tagline.
- It's something the user has personally fought with, so the PROOF that follows feels earned.
- One sentence is often enough.

Weak: "I love what {Company} is doing in healthcare AI!"
Strong: "Autonomous coding is only as good as the model's read of the note, and closing the gap from mostly right to billable is largely an evals problem."
