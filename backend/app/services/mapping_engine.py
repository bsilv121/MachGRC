"""Map document passages to framework requirements.

Approach (deterministic, no model download required):
  1. Normalize text and expand security *concepts* (e.g. "2FA", "two-factor", "MFA" -> concept:mfa)
     so wording differences between a policy and a framework do not hide a match.
  2. Score every (passage, requirement) pair with IDF-weighted term coverage blended with TF-IDF
     cosine similarity.
  3. Boost pairs where the passage explicitly cites the requirement ID (e.g. "AC.L2-3.1.1",
     "§164.312(a)(1)", "A.5.15", "CC6.1").
  4. Optionally let an LLM confirm the best candidates and write a rationale (when configured).

Mappings are always *suggestions*: a person confirms them before they count as evidence.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from uuid import UUID

from app.config import get_settings
from app.services.document_ingest import Chunk, _STOPWORDS

logger = logging.getLogger(__name__)

# concept -> phrases (lowercase). A phrase found in the text adds the concept token.
CONCEPTS: dict[str, list[str]] = {
    "mfa": ["multifactor", "multi-factor", "multi factor", "mfa", "2fa", "two-factor", "two factor", "second factor", "authenticator app", "hardware token", "one-time passcode", "otp"],
    "password": ["password", "passphrase", "passcode", "credential complexity", "password manager"],
    "encryption": ["encrypt", "encryption", "cryptograph", "aes", "tls", "ssl", "fips", "bitlocker", "filevault", "key management", "kms", "ciphers"],
    "access_control": ["access control", "authorized user", "authorised user", "least privilege", "role-based", "rbac", "need-to-know", "need to know", "access request", "access authorization", "permissions"],
    "account_mgmt": ["account management", "user account", "provisioning", "deprovision", "offboarding", "onboarding", "disable account", "terminated employee", "account review", "access review", "recertification"],
    "privileged": ["privileged", "administrator", "admin account", "root access", "sudo", "elevated"],
    "remote_access": ["remote access", "vpn", "remote session", "telework", "remote desktop", "rdp", "jump host", "bastion"],
    "wireless": ["wireless", "wi-fi", "wifi", "wpa2", "wpa3", "802.11", "ssid"],
    "mobile": ["mobile device", "smartphone", "tablet", "mdm", "byod", "mobile application management", "intune", "jamf"],
    "logging": ["audit log", "audit record", "logging", "event log", "syslog", "siem", "log retention", "log review", "audit trail", "log management"],
    "time_sync": ["ntp", "time synchronization", "clock synchronization", "time source", "time stamp", "timestamp"],
    "monitoring": ["monitor", "detection", "intrusion", "ids", "ips", "alerting", "alert", "edr", "xdr", "soc", "threat detection"],
    "incident": ["incident response", "incident handling", "security incident", "breach", "incident report", "csirt", "playbook", "tabletop", "post-incident", "forensic"],
    "vulnerability": ["vulnerability", "vulnerabilities", "vulnerability scan", "nessus", "qualys", "penetration test", "pentest", "cve", "cvss"],
    "patching": ["patch", "patching", "flaw remediation", "security update", "hotfix", "software update", "patch management"],
    "malware": ["malware", "malicious code", "antivirus", "anti-virus", "anti-malware", "endpoint protection", "ransomware", "virus"],
    "config_mgmt": ["configuration management", "baseline configuration", "hardening", "cis benchmark", "stig", "golden image", "configuration baseline", "change control", "change management", "change request"],
    "inventory": ["asset inventory", "inventory", "asset register", "cmdb", "hardware inventory", "software inventory"],
    "network": ["firewall", "network segmentation", "dmz", "subnet", "vlan", "boundary protection", "network diagram", "deny all", "default deny", "perimeter", "acl", "network security"],
    "backup": ["backup", "back-up", "restore", "recovery point", "rpo", "rto", "disaster recovery", "business continuity", "continuity plan"],
    "media": ["removable media", "usb", "portable storage", "media sanitization", "media protection", "sanitize", "sanitise", "degauss", "shred", "disposal", "media destruction", "nist 800-88"],
    "physical": ["physical access", "badge", "visitor", "escort", "secure area", "data center", "datacenter", "facility", "lock", "cctv", "camera", "physical security", "key card", "access card"],
    "training": ["security awareness", "awareness training", "training", "phishing", "insider threat", "annual training", "role-based training", "onboarding training"],
    "personnel": ["background check", "screening", "personnel security", "termination", "transfer", "nda", "non-disclosure", "employee screening", "hr"],
    "risk": ["risk assessment", "risk management", "risk register", "risk analysis", "risk treatment", "threat assessment", "likelihood", "impact analysis"],
    "assessment": ["security assessment", "control assessment", "audit", "self-assessment", "continuous monitoring", "effectiveness"],
    "poam": ["plan of action", "poa&m", "poam", "milestones", "corrective action", "remediation plan"],
    "ssp": ["system security plan", "ssp", "system boundary", "authorization boundary", "security plan"],
    "cui": ["cui", "controlled unclassified", "fci", "federal contract information", "cdi", "covered defense information", "export controlled", "itar", "ear"],
    "phi": ["phi", "ephi", "protected health information", "hipaa", "covered entity", "business associate", "baa"],
    "cardholder": ["cardholder", "pan", "primary account number", "pci", "payment card", "cvv", "sad", "sensitive authentication data", "tokenization"],
    "session": ["session lock", "screen lock", "inactivity", "session timeout", "session termination", "idle", "auto-lock", "screensaver"],
    "lockout": ["account lockout", "unsuccessful logon", "failed login", "failed logon", "lockout threshold", "invalid login"],
    "separation_duties": ["separation of duties", "segregation of duties", "dual control", "two-person"],
    "banner": ["login banner", "warning banner", "privacy notice", "security notice", "consent banner", "system use notification"],
    "maintenance": ["maintenance", "maintenance personnel", "diagnostic", "repair", "off-site maintenance", "remote maintenance"],
    "external_systems": ["external system", "third party", "third-party", "interconnection", "isa", "mou", "cloud service provider", "csp", "fedramp", "vendor", "supplier"],
    "public_info": ["publicly accessible", "public website", "public information", "approval before posting", "social media"],
    "data_classification": ["data classification", "classification", "marking", "labeling", "labelling", "handling instructions", "data handling"],
    "identity": ["unique identifier", "unique user", "user identification", "identify users", "device identification", "identity management", "active directory", "sso", "single sign-on", "idp", "okta", "entra"],
    "dlp": ["data loss prevention", "dlp", "exfiltration", "data leakage"],
    "key_mgmt": ["cryptographic key", "key rotation", "key management", "hsm", "key custodian"],
    "mobile_code": ["mobile code", "javascript", "macro", "activex", "applet"],
    "voip": ["voip", "voice over ip", "sip", "telephony"],
    "collab_devices": ["collaborative computing", "webcam", "microphone", "conference room", "video conferencing"],
    "sdlc": ["secure development", "sdlc", "code review", "secure coding", "static analysis", "sast", "dast", "software development"],
    "privacy": ["privacy", "personal data", "pii", "personally identifiable", "data subject", "consent"],
    "governance": ["governance", "policy review", "management review", "roles and responsibilities", "security officer", "ciso", "steering committee", "board oversight", "code of conduct"],
}

_SUFFIXES = ("ations", "ation", "ments", "ment", "ities", "ity", "ings", "ing", "ness", "ies", "ed", "es", "ly", "s")


def _stem(word: str) -> str:
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


_WORD_RE = re.compile(r"[a-z][a-z0-9]{2,}")


def tokens_for(text: str) -> tuple[list[str], set[str]]:
    """Return (stemmed word tokens + concept tokens, concept names present)."""
    lowered = text.lower()
    words = [_stem(w) for w in _WORD_RE.findall(lowered) if w not in _STOPWORDS]
    concepts: set[str] = set()
    for concept, phrases in CONCEPTS.items():
        for phrase in phrases:
            if len(phrase) <= 4:
                if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", lowered):
                    concepts.add(concept)
                    break
            elif phrase in lowered:
                concepts.add(concept)
                break
    # concept tokens carry more signal than any single word
    tokens = words + [f"c:{c}" for c in concepts for _ in range(2)]
    return tokens, concepts


@dataclass
class RequirementRef:
    id: UUID
    framework_id: UUID
    framework_name: str
    code: str
    title: str
    description: str
    domain_name: str = ""
    keywords: list[str] = field(default_factory=list)


@dataclass
class MappingCandidate:
    requirement_id: UUID
    framework_id: UUID
    score: float
    confidence: str
    method: str
    rationale: str
    excerpts: list[dict]


_CONTEXT_WORDS = r"(?:nist|800-171|800-53|cmmc|pci|dss|requirement|req\.?|control|practice|section|§|clause|objective)"


def _citation_regexes(code: str) -> list[re.Pattern]:
    patterns: list[re.Pattern] = []
    clean = code.strip()
    if not clean:
        return patterns
    escaped = re.escape(clean)
    if re.fullmatch(r"\d+(?:\.\d+)+", clean):
        patterns.append(re.compile(rf"{_CONTEXT_WORDS}[^\n]{{0,40}}(?<![\d.]){escaped}(?![\d])", re.I))
    else:
        patterns.append(re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![\d])", re.I))
        # CMMC style: also match the bare NIST number when CMMC/NIST context is present
        m = re.search(r"\.L\d-(\d+(?:\.\d+)+)$", clean)
        if m:
            bare = re.escape(m.group(1))
            patterns.append(re.compile(rf"{_CONTEXT_WORDS}[^\n]{{0,40}}(?<![\d.]){bare}(?![\d])", re.I))
        if clean.startswith("§"):
            patterns.append(re.compile(rf"(?<![A-Za-z0-9]){re.escape(clean.lstrip('§'))}(?![\d])", re.I))
    return patterns


def _citation_key(code: str) -> str:
    """Cheap lowercase substring that must appear in text before running the citation regexes."""
    m = re.search(r"(\d+(?:\.\d+)+)$", code)
    return (m.group(1) if m else code.lstrip("\u00a7")).lower()


def _confidence(score: float) -> str:
    if score >= 0.55:
        return "high"
    if score >= 0.38:
        return "medium"
    return "low"


def _excerpt(text: str, matched_stems: list[str], limit: int = 420) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    lowered = text.lower()
    best = 0
    for stem in matched_stems:
        idx = lowered.find(stem.replace("c:", ""))
        if idx >= 0:
            best = idx
            break
    start = max(0, best - limit // 3)
    snippet = text[start : start + limit].strip()
    return ("…" if start > 0 else "") + snippet + ("…" if start + limit < len(text) else "")


def map_chunks_to_requirements(
    chunks: list[Chunk],
    requirements: list[RequirementRef],
    *,
    min_score: float | None = None,
    max_results: int | None = None,
) -> list[MappingCandidate]:
    settings = get_settings()
    min_score = settings.MAPPING_MIN_SCORE if min_score is None else min_score
    max_results = max_results or settings.MAPPING_MAX_PER_DOCUMENT
    if not chunks or not requirements:
        return []

    # ---- Index requirements --------------------------------------------------------
    req_tokens: dict[UUID, Counter] = {}
    req_concepts: dict[UUID, set[str]] = {}
    for req in requirements:
        text = f"{req.title}. {req.description} {' '.join(req.keywords)}"
        toks, concepts = tokens_for(text)
        req_tokens[req.id] = Counter(toks)
        req_concepts[req.id] = concepts

    chunk_tokens: list[Counter] = []
    chunk_concepts: list[set[str]] = []
    for chunk in chunks:
        toks, concepts = tokens_for(chunk.text)
        chunk_tokens.append(Counter(toks))
        chunk_concepts.append(concepts)

    # ---- IDF over requirements + chunks --------------------------------------------
    doc_freq: Counter = Counter()
    for counter in list(req_tokens.values()) + chunk_tokens:
        doc_freq.update(counter.keys())
    n_docs = len(req_tokens) + len(chunk_tokens)
    idf = {t: math.log(1 + n_docs / (1 + df)) for t, df in doc_freq.items()}

    def vec(counter: Counter) -> dict[str, float]:
        return {t: (1 + math.log(c)) * idf.get(t, 0.0) for t, c in counter.items()}

    req_vecs = {rid: vec(c) for rid, c in req_tokens.items()}
    req_norm = {rid: math.sqrt(sum(v * v for v in vv.values())) or 1.0 for rid, vv in req_vecs.items()}
    chunk_vecs = [vec(c) for c in chunk_tokens]
    chunk_norm = [math.sqrt(sum(v * v for v in vv.values())) or 1.0 for vv in chunk_vecs]

    # inverted index: token -> chunk indexes (prunes pairs that share nothing)
    inverted: dict[str, list[int]] = defaultdict(list)
    for ci, counter in enumerate(chunk_tokens):
        for token in counter:
            inverted[token].append(ci)

    citation_cache = {req.id: _citation_regexes(req.code) for req in requirements}

    candidates: list[MappingCandidate] = []
    for req in requirements:
        rvec = req_vecs[req.id]
        if not rvec:
            continue
        total_idf = sum(idf.get(t, 0.0) for t in rvec) or 1.0
        candidate_chunks: set[int] = set()
        for token in rvec:
            candidate_chunks.update(inverted.get(token, ()))
        # an explicit citation is evidence of intent even when no keywords are shared
        key = _citation_key(req.code)
        cited_chunks = {
            ci for ci, chunk in enumerate(chunks)
            if key in chunk.text.lower() and any(p.search(chunk.text) for p in citation_cache[req.id])
        }
        candidate_chunks.update(cited_chunks)

        scored: list[tuple[float, int, bool, list[str]]] = []
        for ci in candidate_chunks:
            cvec = chunk_vecs[ci]
            shared = [t for t in rvec if t in cvec]
            cited = ci in cited_chunks
            if not shared and not cited:
                continue
            coverage = sum(idf.get(t, 0.0) for t in shared) / total_idf
            dot = sum(rvec[t] * cvec[t] for t in shared)
            cosine = dot / (req_norm[req.id] * chunk_norm[ci])
            shared_concepts = req_concepts[req.id] & chunk_concepts[ci]
            concept_bonus = min(0.18, 0.09 * len(shared_concepts))
            score = 0.62 * coverage + 0.38 * min(1.0, cosine * 2.0) + concept_bonus
            # a lone shared generic word is not evidence
            if len(shared) < 2 and not shared_concepts:
                score *= 0.4

            if cited:
                score = max(score + 0.35, 0.40)
            scored.append((min(score, 1.0), ci, cited, shared))

        if not scored:
            continue
        scored.sort(key=lambda s: s[0], reverse=True)
        best_score, best_ci, cited, shared = scored[0]
        supporting = [s for s in scored[1:4] if s[0] >= min_score * 0.9]
        final = min(1.0, best_score + 0.04 * len(supporting))
        if final < min_score:
            continue

        top = [scored[0]] + supporting
        excerpts = [
            {
                "page": chunks[ci].page,
                "text": _excerpt(chunks[ci].text, shared),
                "score": round(sc, 3),
            }
            for sc, ci, _c, shared in top[:3]
        ]
        concept_names = sorted(c.replace("_", " ") for c in (req_concepts[req.id] & chunk_concepts[best_ci]))
        terms = [t for t in shared if not t.startswith("c:")][:6]
        pages = sorted({e["page"] for e in excerpts if e["page"] is not None})
        rationale_bits = []
        if cited:
            rationale_bits.append(f"The document explicitly cites {req.code}.")
        if concept_names:
            rationale_bits.append("Shared topics: " + ", ".join(concept_names) + ".")
        if terms:
            rationale_bits.append("Matched terms: " + ", ".join(terms) + ".")
        if pages:
            rationale_bits.append("See page" + ("s " if len(pages) > 1 else " ") + ", ".join(map(str, pages)) + ".")

        candidates.append(
            MappingCandidate(
                requirement_id=req.id,
                framework_id=req.framework_id,
                score=round(final, 4),
                confidence=_confidence(final),
                method="citation" if cited else "lexical",
                rationale=" ".join(rationale_bits) or "Lexical similarity to the requirement text.",
                excerpts=excerpts,
            )
        )

    candidates.sort(key=lambda c: c.score, reverse=True)
    return candidates[:max_results]


async def refine_with_llm(
    doc_title: str,
    doc_type: str,
    candidates: list[MappingCandidate],
    requirements_by_id: dict[UUID, RequirementRef],
    top_n: int = 20,
) -> list[MappingCandidate]:
    """Ask the configured LLM to confirm each top candidate and explain it. Silent no-op without a key."""
    settings = get_settings()
    if not settings.llm_available or not candidates:
        return candidates

    from app.agents.common.llm import call_llm_json

    head = candidates[:top_n]
    items = []
    for i, cand in enumerate(head):
        req = requirements_by_id[cand.requirement_id]
        items.append({
            "i": i,
            "requirement": f"{req.code} {req.title}: {req.description}"[:600],
            "passage": (cand.excerpts[0]["text"] if cand.excerpts else "")[:700],
        })
    prompt = (
        "You are a GRC auditor. For each item decide whether the document passage is evidence that the "
        "organization addresses the framework requirement. Be strict: topical similarity is not enough.\n"
        f"Document: {doc_title} (type: {doc_type}).\n"
        'Return JSON: {"results": [{"i": <int>, "supports": true|false, "strength": 0.0-1.0, '
        '"rationale": "<one sentence>"}]}\n\nITEMS:\n' + __import__("json").dumps(items)
    )
    try:
        data = await call_llm_json([{"role": "user", "content": prompt}], max_tokens=3000)
    except Exception as exc:
        logger.warning("LLM mapping refinement skipped: %s", exc)
        return candidates

    verdicts = {r.get("i"): r for r in data.get("results", []) if isinstance(r, dict)}
    refined: list[MappingCandidate] = []
    for i, cand in enumerate(head):
        verdict = verdicts.get(i)
        if not verdict:
            refined.append(cand)
            continue
        if not verdict.get("supports", True):
            continue  # the model judged it a false positive
        try:
            strength = float(verdict.get("strength", cand.score))
        except (TypeError, ValueError):
            strength = cand.score
        blended = round(min(1.0, 0.5 * cand.score + 0.5 * max(0.0, min(1.0, strength))), 4)
        refined.append(
            MappingCandidate(
                requirement_id=cand.requirement_id,
                framework_id=cand.framework_id,
                score=blended,
                confidence=_confidence(blended),
                method="llm",
                rationale=str(verdict.get("rationale") or cand.rationale)[:600],
                excerpts=cand.excerpts,
            )
        )
    refined.extend(candidates[top_n:])
    refined.sort(key=lambda c: c.score, reverse=True)
    return refined
