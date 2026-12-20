# -*- coding: utf-8 -*-
"""Read a job posting from its detail page and remove personal contact details.

The sites embed structured schema.org/JobPosting data (<script type="application/ld+json">). This module reads that
block and maps it to one common record. On TopDev the JobPosting description is truncated, so the content is also
read from the page body.
"""
import html as _html
import json
import re

from bs4 import BeautifulSoup

# --------------------------------------------------------------------------- #
# Remove personal contact details (Vietnam Law 91/2025/QH15 on personal data protection)
# --------------------------------------------------------------------------- #
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Vietnamese phone numbers: 0xx or +84, digits may be separated by spaces, dots or hyphens
_PHONE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){8,10}(?!\d)")
# A line that starts with a contact label, for example "Contact: ...", "Zalo: ...", "Hotline: ...".
# The label must start the line and be followed by a colon, so that sentences such as
# "use Email Outlook" or "contact center" are kept. The pattern also matches the Vietnamese
# labels used on the job sites (contact, contact person, phone number, telephone).
_CONTACT_LINE = re.compile(
    r"^[ \t]*[-•*+]?[ \t]*(li[êe]n h[ệe]|ng[ưư][ờo]i li[êe]n h[ệe]|contact( person| us)?|hotline|zalo|"
    r"e-?mail|s[đd]t|[đd]i[ệe]n tho[ạa]i|phone|tel)[ \t]*[:：].*$",
    re.IGNORECASE | re.MULTILINE)

# JobPosting keys that can hold details about the recruiter
_DROP_KEYS = {"applicationContact", "email", "telephone", "contactPoint",
              "potentialAction", "employerOverview"}


def remove_contacts(text):
    """Replace emails, phone numbers and contact lines with neutral placeholders."""
    if not text:
        return text
    text = _EMAIL.sub("[EMAIL]", text)
    text = _PHONE.sub("[TEL]", text)
    text = _CONTACT_LINE.sub("[CONTACT INFO WAS REMOVED]", text)
    return text


def _clean_dict(obj):
    """Drop contact keys and remove contact details from every string (recursive)."""
    if isinstance(obj, dict):
        return {k: _clean_dict(v) for k, v in obj.items() if k not in _DROP_KEYS}
    if isinstance(obj, list):
        return [_clean_dict(v) for v in obj]
    if isinstance(obj, str):
        return remove_contacts(obj)
    return obj


# --------------------------------------------------------------------------- #
# HTML to plain text
# --------------------------------------------------------------------------- #
def html_to_text(fragment):
    """Convert HTML to plain text, one block per line."""
    if not fragment:
        return ""
    s = _html.unescape(str(fragment))
    s = re.sub(r"(?i)<br\s*/?>|</(p|li|div|h[1-6]|ul|ol|tr)>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "\n- ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*", "\n", s)
    return s.strip()


def _find_jobposting(html):
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.S):
        raw = m.group(1).strip()
        try:
            d = json.loads(raw)
        except json.JSONDecodeError:
            try:  # some pages have control characters inside the JSON
                d = json.loads(re.sub(r"[\x00-\x1f]", " ", raw))
            except json.JSONDecodeError:
                continue
        items = d if isinstance(d, list) else d.get("@graph", [d]) if isinstance(d, dict) else []
        for it in items:
            if isinstance(it, dict) and it.get("@type") == "JobPosting":
                return it
    return None


def _topdev_page_body(html):
    """TopDev: take the text from 'Your role & responsibilities' to 'Benefits for you'."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    txt = soup.get_text("\n", strip=True)
    i = txt.find("Your role & responsibilities")
    if i < 0:
        return ""
    j = txt.find("Benefits for you", i)
    return txt[i: j if j > 0 else i + 15000]


def _value(x):
    if isinstance(x, dict):
        return x.get("name") or x.get("value") or ""
    if isinstance(x, list):
        return ", ".join(str(_value(v)) for v in x)
    return x if x is not None else ""


def _location(loc):
    """Keep only the province or city and the district, drop street addresses."""
    locs = loc if isinstance(loc, list) else [loc]
    out = []
    for l in locs:
        addr = (l or {}).get("address", {}) if isinstance(l, dict) else {}
        if isinstance(addr, dict):
            out.append(addr.get("addressRegion") or addr.get("addressLocality") or "")
    return "; ".join(dict.fromkeys(x for x in out if x))


def _salary(sal):
    if not isinstance(sal, dict):
        return ""
    v = sal.get("value", {})
    if isinstance(v, dict):
        lo, hi, val = v.get("minValue"), v.get("maxValue"), v.get("value")
        unit = v.get("unitText", "")
        rng = f"{lo}-{hi}" if lo or hi else str(val or "")
        return f"{rng} {sal.get('currency', '')}/{unit}".strip()
    return str(v)


def parse_posting(html, site):
    """Return the posting record with contact details removed, or None when the page has no JobPosting."""
    jp = _find_jobposting(html)
    if jp is None:
        return None
    jp = _clean_dict(jp)
    description = html_to_text(jp.get("description"))
    if site == "topdev":
        body = _topdev_page_body(html)
        if len(body) > len(description) * 0.5:
            description = (description + "\n" + body).strip()
    description = remove_contacts(description)
    exp = jp.get("experienceRequirements")
    return {
        "title": _value(jp.get("title")),
        "company": _value(jp.get("hiringOrganization")),
        "posted_date": str(jp.get("datePosted") or "")[:10],
        "deadline": str(jp.get("validThrough") or "")[:10],
        "industry": _value(jp.get("industry")),
        "seniority": _value(jp.get("occupationalCategory")),
        "experience_months": exp.get("monthsOfExperience") if isinstance(exp, dict) else None,
        "employment_type": _value(jp.get("employmentType")),
        "location": _location(jp.get("jobLocation")),
        "salary": _salary(jp.get("baseSalary")),
        "site_skill_tags": _value(jp.get("skills")),  # skill tags added by the site, NOT used as gold labels
        "description": description,
        "benefits": html_to_text(jp.get("jobBenefits")),
        "jobposting_raw": jp,  # original block (contacts removed) kept for checking
    }


# --------------------------------------------------------------------------- #
# VietnamWorks: the server HTML has no JobPosting (it is added by JavaScript), but the posting
# data is in the Next.js data blocks (self.__next_f.push) of the public page.
# Checked with a browser and Python on 14/12/2026.
# --------------------------------------------------------------------------- #
def _flight_vnw(html):
    parts = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', html)
    flight = "".join(json.loads(p) for p in parts)
    refs = {}
    for m in re.finditer(r"([0-9a-f]+):T([0-9a-f]+),", flight):  # text block: <id>:T<hex length>,<content>
        n = int(m.group(2), 16)
        refs[m.group(1)] = flight[m.end():].encode("utf-8")[:n].decode("utf-8", "ignore")
    for line in flight.split("\n"):  # JSON block: <id>:{...} or <id>:[...]
        m = re.match(r"^([0-9a-f]+):([\[{].*)$", line)
        if m and m.group(1) not in refs:
            try:
                refs[m.group(1)] = json.loads(m.group(2))
            except ValueError:
                pass
    return refs


def _resolve_ref(x, refs, depth=0):
    if depth > 8:
        return x
    if isinstance(x, str) and re.fullmatch(r"\$[0-9a-f]+", x):
        return _resolve_ref(refs.get(x[1:], ""), refs, depth + 1)
    if isinstance(x, list):
        return [_resolve_ref(v, refs, depth + 1) for v in x]
    if isinstance(x, dict):
        return {k: _resolve_ref(v, refs, depth + 1) for k, v in x.items()}
    return x


def _find_dict(obj, keys):
    if isinstance(obj, dict):
        if all(k in obj for k in keys):
            return obj
        obj = list(obj.values())
    if isinstance(obj, list):
        for v in obj:
            r = _find_dict(v, keys)
            if r is not None:
                return r
    return None


def parse_posting_vnw(html):
    refs = _flight_vnw(html)
    job = None
    for v in refs.values():
        job = _find_dict(v, ("jobTitle", "jobDescription", "jobRequirement"))
        if job:
            break
    if not job:
        return None
    g = lambda k: _resolve_ref(job.get(k, ""), refs)
    names = lambda xs, k: ", ".join(dict.fromkeys(str(x.get(k, "")) for x in xs if isinstance(x, dict) and x.get(k))) if isinstance(xs, list) else ""
    jf = g("jobFunction")
    description = remove_contacts((html_to_text(g("jobDescription")) + "\n" + html_to_text(g("jobRequirement"))).strip())
    return {
        "title": job.get("jobTitle", ""),
        "company": job.get("companyName", "") or "",
        "posted_date": str(job.get("approvedOn") or job.get("createdOn") or "")[:10],
        "deadline": str(job.get("expiredOn") or "")[:10],
        "industry": (jf.get("parentNameVI") or jf.get("parentName") or "") if isinstance(jf, dict) else "",
        "seniority": job.get("jobLevelVI") or job.get("jobLevel") or "",
        "experience_months": None,
        "employment_type": "",
        "location": names(g("workingLocations"), "cityNameVI") or names(g("workingLocations"), "cityName"),
        "salary": "",
        "site_skill_tags": names(g("skills"), "skillName"),  # skill tags added by the site, NOT used as gold labels
        "description": description,
        "benefits": "",
        "jobposting_raw": None,
    }
