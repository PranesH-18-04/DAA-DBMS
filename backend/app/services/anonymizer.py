import re
from typing import Any

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
URL_RE = re.compile(r"https?://[^\s<>()]+|www\.[^\s<>()]+", re.IGNORECASE)
LINKEDIN_HANDLE_RE = re.compile(r"(?:linkedin\.com/in/|github\.com/)[A-Za-z0-9_.-]+", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{4,5}\b")
ROLL_USN_RE = re.compile(
    r"\b(?:roll(?:\s*no\.?|\s*number)?\s*[:#-]?\s*)?\d{2}[A-Z]{2,5}\d{2,4}\b"
    r"|\b(?:roll\s*(?:no\.?|number)\s*[:#-]\s*[A-Za-z0-9-]+)\b"
    r"|\bUSN\s*[:#-]?\s*[A-Za-z0-9]+\b",
    re.IGNORECASE,
)
SELF_NAME_RE = re.compile(
    r"\b(my name is|i am|i'm|this is|signed by|name\s*:)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})",
    re.IGNORECASE,
)
HANDLE_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_.-]{3,30}\b")


def scrub_pii(text: str) -> str:
    """Scrub emails, URLs, social handles, phone numbers, roll/USN IDs, and self-identifying names."""
    if not text:
        return ""
    cleaned = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    cleaned = LINKEDIN_HANDLE_RE.sub("[REDACTED_PROFILE]", cleaned)
    cleaned = URL_RE.sub("[REDACTED_URL]", cleaned)
    cleaned = ROLL_USN_RE.sub("[REDACTED_ID]", cleaned)
    cleaned = PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    cleaned = SELF_NAME_RE.sub(r"\1 [REDACTED_NAME]", cleaned)
    cleaned = HANDLE_RE.sub("[REDACTED_HANDLE]", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def scrub_experience_fields(
    *,
    role_title: str,
    technologies: list[str],
    rounds: list[dict[str, Any]],
    topics: list[str],
    technical_questions: list[str],
    hr_questions: list[str],
    preparation_notes: str,
) -> tuple[dict[str, Any], str]:
    """
    Scrub ALL free-text fields of an interview experience and build sanitized_content
    strictly from the scrubbed fields.
    """
    scrubbed_techs = [scrub_pii(t) for t in technologies if scrub_pii(t)]
    scrubbed_topics = [scrub_pii(t) for t in topics if scrub_pii(t)]
    scrubbed_rounds = []
    for r in rounds:
        scrubbed_rounds.append(
            {
                "round_number": int(r.get("round_number", len(scrubbed_rounds) + 1)),
                "round_type": scrub_pii(str(r.get("round_type", "Technical"))),
                "summary": scrub_pii(str(r.get("summary", ""))),
            }
        )
    scrubbed_tech_qs = [scrub_pii(q) for q in technical_questions if scrub_pii(q)]
    scrubbed_hr_qs = [scrub_pii(q) for q in hr_questions if scrub_pii(q)]
    scrubbed_notes = scrub_pii(preparation_notes)

    rounds_text = " ".join(
        f"Round {r['round_number']} ({r['round_type']}): {r['summary']}" for r in scrubbed_rounds
    )
    sanitized_content = (
        f"Role: {scrub_pii(role_title)}. "
        f"Technologies: {', '.join(scrubbed_techs)}. "
        f"Topics: {', '.join(scrubbed_topics)}. "
        f"{rounds_text} "
        f"Technical Questions: {' '.join(scrubbed_tech_qs)} "
        f"HR Questions: {' '.join(scrubbed_hr_qs)} "
        f"Preparation Notes: {scrubbed_notes}"
    ).strip()

    scrubbed_payload = {
        "technologies": scrubbed_techs,
        "rounds": scrubbed_rounds,
        "topics": scrubbed_topics,
        "technical_questions": scrubbed_tech_qs,
        "hr_questions": scrubbed_hr_qs,
        "preparation_notes": scrubbed_notes,
    }
    return scrubbed_payload, sanitized_content
