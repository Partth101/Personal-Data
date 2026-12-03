"""Job-description eligibility check for ./jobs fetch.

Drops jobs whose description says the role
  - needs U.S. citizenship, permanent residency / a green card, or "U.S. person" status,
  - needs a security clearance (in practice limited to U.S. citizens), or
  - offers no visa sponsorship (now or in the future).

    check(description) -> None (eligible) | (reason, sentence)

Matching is per sentence and by phrase, not by single words, so equal-opportunity boilerplate
("without regard to ... citizenship status") and positive lines ("Visa sponsorship is available",
"may be eligible for visa sponsorship", "Company-sponsored events") do not trigger it.
Run this file to self-test against real sentences from job postings.
"""
from __future__ import annotations

import html
import re

_BLOCK = re.compile(r"</?(p|div|li|ul|ol|br|h[1-6]|tr|td|section|span)\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_BULLETS = "".join(map(chr, (0x2022, 0x00B7, 0x25AA, 0x25CF)))   # bullet characters used as list markers
_SPLIT = re.compile(r"(?<=[.!?;:])\s+|\s*[\n\r" + _BULLETS + r"]\s*|\s{3,}")


def sentences(text: str) -> list[str]:
    t = html.unescape(html.unescape(text or ""))          # Greenhouse content is double-escaped
    t = _BLOCK.sub("\n", t)
    t = _TAG.sub(" ", t)
    t = t.replace(chr(0x2019), "'").replace(chr(0x2018), "'").replace(chr(0x00A0), " ")   # curly quotes, nbsp
    # "U.S." / "e.g." would otherwise end a sentence mid-phrase ("Must be a U.S. | Person")
    t = re.sub(r"\bU\.\s?S\.(\s?A\.)?", lambda m: "USA" if m.group(1) else "US", t, flags=re.I)
    t = re.sub(r"\b(e\.g|i\.e|etc|incl|approx)\.", r"\1", t, flags=re.I)
    return [re.sub(r"\s+", " ", s).strip() for s in _SPLIT.split(t) if s and s.strip()]


_US = r"(?:u\.\s?s\.?|u\.s\b|\bus\b|\busa\b|united states|american)"

# Lines that only list protected characteristics (EEO statements) are never a requirement.
_EEO = re.compile(r"regardless of|without regard|discriminat|protected (class|characteristic|veteran|status)|"
                  r"equal (employment )?opportunit|e-verify|affirmative action", re.I)

# 1) citizenship / permanent residency / U.S. person
_CITIZEN_TERM = re.compile(
    rf"{_US}\s*citizen(s|ship)?\b|\bcitizenship (is |will be )?required|\bcitizens? only\b|"
    rf"permanent residen(t|ts|cy)\b|green[- ]card|lawful(ly)? permanent|{_US}\s*persons?\b", re.I)
_REQUIRED = re.compile(r"\b(must|required?|requires|requirement|only|eligib\w*|open to|limited to|restricted to|"
                       r"need(s|ed)? to (be|have|hold)|have to be|candidates? who (are|is)|applicants? who (are|is)|"
                       r"be an?|hold|holders?|possess|due to|in accordance with|itar|ear\b|export control)", re.I)

# "...either as a US citizen or through an appropriate work visa": a visa is allowed, so not a requirement
_ALTERNATIVE = re.compile(r"\bor\b[^.]{0,60}?\b(work )?(visas?|work authori[sz]ation|sponsor\w*|h-?1b)\b", re.I)
# "Visa sponsorship policy was not provided": the posting doesn't say, which is not a "no"
_UNKNOWN = re.compile(r"\b(policy|information|details?)\b[^.]{0,30}\b(not|wasn't|isn't) (provided|specified|listed|stated|mentioned)\b", re.I)

# 2) security clearance
_CLEARANCE = re.compile(r"\b(top[- ]secret|ts/sci|ts-sci|secret|security|government|dod|public trust|active|current)"
                        r"\s+(security\s+)?clearance\b|\bclearance (is )?required|\bpolygraph\b|\bts/sci\b", re.I)
_CLEARANCE_REQ = re.compile(r"\b(must|required?|requires|requirement|possess|hold|active|current|obtain|maintain|"
                            r"eligib\w*|ability to|able to|willing(ness)? to)\b", re.I)
_OPTIONAL = re.compile(r"\b(preferred|a plus|nice to have|bonus|not required|is helpful|desir\w+)\b", re.I)

# 3) no visa sponsorship
_NO_SPONSOR = [re.compile(p, re.I) for p in (
    r"\b(unable|not able|cannot|can ?not|can't|will not|won't|does not|do not|don't|is not|are not|not in a position)"
    r"\b[^.]{0,40}?\bsponsor(ship|ing)?\b",
    r"\bsponsorship\b[^.]{0,60}?\b(is|are|will|can|would)\s+not\b",
    r"\bsponsorship\b[^.]{0,40}?\b(unavailable|not available|not offered|isn't|won't)\b",
    r"\bnot (eligible|available|open) (for|to) [^.]{0,30}?sponsorship\b",
    r"\bno (visa |immigration |employment |work )?sponsorship\b",
    r"\bwithout (the )?(need (for|of)|requiring|requirement (for|of)|necessity of)?\s*[^.]{0,40}?sponsorship\b",
    r"\b(need|require|requiring)s? [^.]{0,60}?sponsorship\b[^.]{0,80}?\b(not eligible|ineligible|cannot be considered|"
    r"will not be considered|not be considered)\b",
    r"\btemporary visas?\b[^.]{0,120}?\b(not eligible|ineligible)\b",
)]


def check(text: str) -> tuple[str, str] | None:
    """None if nothing in the description rules the job out, else (reason, sentence)."""
    for s in sentences(text):
        if _EEO.search(s):
            continue
        if _CITIZEN_TERM.search(s) and _REQUIRED.search(s) and not _ALTERNATIVE.search(s):
            return "citizenship / green card required", s[:220]
        if _CLEARANCE.search(s) and _CLEARANCE_REQ.search(s) and not _OPTIONAL.search(s):
            return "security clearance required", s[:220]
        if re.search(r"sponsor|visa", s, re.I) and not _UNKNOWN.search(s) and any(p.search(s) for p in _NO_SPONSOR):
            return "no visa sponsorship", s[:220]
    return None


# --------------------------------------------------------------------------- self-test
# Real sentences from postings fetched 2026-12-03, plus common variants.
_EXCLUDE = [
    "This is not a position for which sponsorship will be provided.",
    "Individuals with temporary visas such as E, F-1, J-1, H-1, H-2, L, B, J or TN, or who need sponsorship for "
    "work authorization now or in the future, are not eligible for hire.",
    "We're unable to sponsor or take over sponsorship of employment visas or Labour Market Impact Assessments "
    "(Cdn) at this time.",
    "This role is not open to visa sponsorship or transfer of visa sponsorship including those on H1-B, F-1, OPT, "
    "STEM-OPT, or TN visa.",
    "This role is not eligible for visa sponsorship, including H-1B transfers.",
    "Figure will not sponsor work visas for this position.",
    "Employment visa or Canadian Labour Market Impact Assessment sponsorship is not available.",
    "U.S. citizenship is required due to the nature of the work and the security requirements of the environment.",
    "Must be a U.S. Person due to required access to U.S. export controlled information.",
    "Must possess an active Top Secret Clearance",
    "Must be willing and able to obtain a polygraph",
    "Ability to obtain and maintain a security clearance.",
    "Candidates must be authorized to work in the United States without the need for current or future visa sponsorship.",
    "Applicants must be U.S. citizens or permanent residents.",
    "Open to US Citizens and Green Card holders only.",
    "We do not offer visa sponsorship for this role.",
    "No visa sponsorship is available for this position.",
    "Sponsorship is not available for this role.",
    "We are not able to sponsor visas at this time.",
    "This position requires US citizenship.",
    "Must be a United States citizen.",
    "Active TS/SCI clearance required.",
    # more real sentences from the full test fetch, 2026-12-03
    "Applicants must be authorized to work for any employer in the U.S. We are unable to sponsor or take over "
    "sponsorship of an employment Visa at this time.",
    "Active Top Secret security clearance with eligibility for Sensitive Compartmented Information (SCI) access.",
    "Visa sponsorship is not offered for this role.",
    "Because we are an all-remote company, we do not sponsor visas.",
    "Authorized to work in the United States without visa sponsorship, and based in the NYC area.",
    "Active TS/SCI with Poly security clearance is required.",
    "US citizens or green card holders only; we cannot sponsor or a work visa transfer.",
]
_KEEP = [
    "Certain positions may be eligible for visa sponsorship.",
    "Visa sponsorship is available for this position.",
    "Visa sponsorship is available",
    "Visa sponsorship available depending on visa type, including J-1 and O-1 visas",
    "Bounteous is willing to sponsor eligible candidates for employment visas.",
    "Company-sponsored team events and opportunities for collaboration",
    "To help make a change, we sponsor bright women from disadvantaged backgrounds through their university degrees.",
    "We consider all qualified applicants without regard to race, religion, alienage or citizenship status, "
    "or any other characteristic protected by law.",
    "marital and civil partnership/union status, alienage or citizenship status, creed, genetic predisposition",
    "We are an equal opportunity employer and do not discriminate on the basis of citizenship.",
    "Candidates must be authorized to work in the United States.",
    "We sponsor H-1B visas and support green card applications.",
    "Security clearance is a plus but not required.",
    "Experience with security tooling and clearance processes is preferred.",
    "Join us to build AI for healthcare.",
    "We provide a sponsored 401(k) plan.",
    # real false positives found in the full test fetch, 2026-12-03
    "Visa sponsorship policy was not provided.",
    "Must be authorized to work in the United States, either as a U.S. citizen or through an appropriate work visa.",
]


if __name__ == "__main__":
    bad = 0
    for s in _EXCLUDE:
        if not check(s):
            bad += 1; print("MISSED (should exclude):", s)
    for s in _KEEP:
        r = check(s)
        if r:
            bad += 1; print("WRONG (should keep):", s, "->", r[0])
    print(f"{len(_EXCLUDE)} exclude + {len(_KEEP)} keep cases, {bad} wrong")
    raise SystemExit(1 if bad else 0)
