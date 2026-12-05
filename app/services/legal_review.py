import re
from datetime import UTC, datetime

from app.schemas.contracts import (
    Clause,
    DueDiligenceFinding,
    DueDiligenceStatus,
    Obligation,
    ObligationCategory,
    RiskLevel,
)


class ObligationExtractor:
    CATEGORIES = {
        ObligationCategory.PAYMENT: ("pay", "payment", "invoice", "fees"),
        ObligationCategory.RENEWAL: ("renew", "renewal", "auto-renew"),
        ObligationCategory.NOTICE: ("notice", "notify", "written notice"),
        ObligationCategory.REPORTING: ("report", "reporting", "statement"),
        ObligationCategory.AUDIT: ("audit", "records", "inspection"),
        ObligationCategory.DATA_PROTECTION: ("personal data", "security incident", "breach"),
        ObligationCategory.SERVICE_LEVEL: ("service level", "uptime", "availability"),
        ObligationCategory.DELIVERY: ("deliver", "delivery", "milestone"),
        ObligationCategory.INSURANCE: ("insurance", "insured", "coverage"),
        ObligationCategory.CONFIDENTIALITY: ("confidential", "non-disclosure"),
        ObligationCategory.TERMINATION: ("terminate", "termination", "cure period"),
    }
    ACTION_RE = re.compile(
        r"\b(shall|must|will|agrees? to|is required to|may not|no later than)\b",
        re.IGNORECASE,
    )
    DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|[A-Z][a-z]+\s+\d{1,2},\s+\d{4})\b")
    RECURRENCE_RE = re.compile(
        r"\b(daily|weekly|monthly|quarterly|annually|annual|each calendar year)\b",
        re.IGNORECASE,
    )

    def extract(self, contract_id: str, clauses: list[Clause]) -> list[Obligation]:
        results: list[Obligation] = []
        seen: set[tuple[str, str]] = set()
        for clause in clauses:
            text = clause.text.strip()
            if not self.ACTION_RE.search(text):
                continue
            category = self._category(text)
            key = (clause.id, category.value)
            if key in seen:
                continue
            seen.add(key)
            date_match = self.DATE_RE.search(text)
            recurrence_match = self.RECURRENCE_RE.search(text)
            results.append(
                Obligation(
                    contract_id=contract_id,
                    clause_id=clause.id,
                    category=category,
                    title=clause.title,
                    description=self._summary(text),
                    responsible_party=self._party(text),
                    trigger=self._trigger(text),
                    due_date=self._parse_date(date_match.group(1)) if date_match else None,
                    recurrence=recurrence_match.group(1) if recurrence_match else None,
                    source_page=clause.page_start,
                    source_text=text,
                    confidence=min(0.95, max(0.45, clause.confidence)),
                )
            )
        return results

    def _category(self, text: str) -> ObligationCategory:
        lowered = text.lower()
        for category, terms in self.CATEGORIES.items():
            if any(term in lowered for term in terms):
                return category
        return ObligationCategory.OTHER

    def _summary(self, text: str) -> str:
        normalized = re.sub(r"\s+", " ", text).strip()
        return normalized[:500] + ("..." if len(normalized) > 500 else "")

    def _party(self, text: str) -> str | None:
        match = re.search(r"\b(Supplier|Customer|Client|Provider|Company|Contractor)\b", text)
        return match.group(1) if match else None

    def _trigger(self, text: str) -> str | None:
        match = re.search(
            r"\b(within|before|after|upon|on receipt of|no later than)\b[^.;]{0,100}",
            text,
            re.I,
        )
        return match.group(0).strip() if match else None

    def _parse_date(self, value: str) -> datetime | None:
        try:
            parsed = datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            try:
                parsed = datetime.strptime(value, "%B %d, %Y")
            except ValueError:
                return None
        return parsed.replace(tzinfo=UTC)


class LegalDueDiligence:
    CHECKLIST = (
        ("Governing law", "governing_law", RiskLevel.MEDIUM),
        ("Limitation of liability", "limitation_of_liability", RiskLevel.HIGH),
        ("Indemnity", "indemnity", RiskLevel.HIGH),
        ("Termination rights", "termination", RiskLevel.MEDIUM),
        ("Data protection", "data_protection", RiskLevel.HIGH),
        ("Confidentiality", "confidentiality", RiskLevel.MEDIUM),
        ("Payment terms", "payment", RiskLevel.MEDIUM),
        ("Dispute resolution", "dispute_resolution", RiskLevel.MEDIUM),
        ("Renewal and expiry", "renewal", RiskLevel.MEDIUM),
    )

    def check(self, contract_id: str, clauses: list[Clause]) -> list[DueDiligenceFinding]:
        findings = []
        by_type = {clause.type.value: clause for clause in clauses}
        text = "\n".join(clause.text.lower() for clause in clauses)
        for label, clause_type, severity in self.CHECKLIST:
            clause = by_type.get(clause_type)
            if clause:
                status = DueDiligenceStatus.REVIEW
                explanation = (
                    f"A {label.lower()} provision was found and needs review "
                    "against the deal requirements."
                )
                recommendation = (
                    f"Confirm the {label.lower()} wording matches the approved "
                    "position and applicable law."
                )
            elif clause_type == "renewal" and any(
                term in text for term in ("renew", "expiry", "expiration")
            ):
                clause = next(
                    (
                        c
                        for c in clauses
                        if any(term in c.text.lower() for term in ("renew", "expiry", "expiration"))
                    ),
                    None,
                )
                status = DueDiligenceStatus.REVIEW
                explanation = (
                    "Renewal or expiry language appears in the contract but was not "
                    "classified as a dedicated clause."
                )
                recommendation = "Confirm the term, notice window, and renewal mechanics."
            else:
                status = DueDiligenceStatus.MISSING
                explanation = f"No {label.lower()} provision was detected by the clause extractor."
                recommendation = (
                    f"Verify whether a {label.lower()} provision is required; "
                    "add or mark not applicable after review."
                )
            findings.append(
                DueDiligenceFinding(
                    contract_id=contract_id,
                    checklist_item=label,
                    status=status,
                    severity=severity,
                    explanation=explanation,
                    recommendation=recommendation,
                    clause_id=clause.id if clause else None,
                    source_page=clause.page_start if clause else None,
                    evidence=clause.text[:600] if clause else None,
                )
            )
        return findings
