#!/usr/bin/env python3
"""
element_assessor.py — Single-element business description quality assessor.

Assesses one data element's business description for accuracy, completeness,
and comprehension against ISO 24495-1:2023, ISO 24495-2, and EU GDPR Art. 5 & 12.

Usage:
    python element_assessor.py --table PATIENT --column date_of_birth --datatype DATE \
        --description "The patient's date of birth."

    python element_assessor.py --table ACCOUNT --column currency_code \
        --datatype "CHAR(3)" --description "ISO 4217 CCY code" --json
"""

import argparse
import json
import sys

from pathlib import Path
from dotenv import load_dotenv

# Load .env from the same directory as this script.
# override=True ensures the file value wins even when the variable is already
# present in the environment (e.g. set to empty by a previous shell command).
load_dotenv(Path(__file__).parent / ".env", override=True)

import anthropic

# Ensure Unicode characters (─, █, ░, ✓, ✗) print correctly on Windows
# consoles that default to cp1252. Safe no-op on macOS / Linux.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MODEL = "claude-opus-4-7"
PASS_THRESHOLD = 4  # scores >= PASS_THRESHOLD are acceptable; enforced after parsing

# ---------------------------------------------------------------------------
# Lazy API client singleton — created once on first call, reused across calls
# ---------------------------------------------------------------------------

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    """Return the module-level Anthropic client, creating it on first use."""
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client

# ---------------------------------------------------------------------------
# System prompt — stable, will be cached on repeated calls
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are a data governance expert and plain-language specialist.
You assess business descriptions for individual data elements against three quality dimensions.

════════════════════════════════════════════════════════════════
SCORING RUBRIC
════════════════════════════════════════════════════════════════

1. ACCURACY (1–5)
   Does the description correctly capture what this element stores and means?

   5 = Fully accurate — every statement is correct; reflects the element's true purpose and usage
   4 = Largely accurate — core meaning correct; one minor imprecision or omission
   3 = Partially accurate — core meaning present but contains material inaccuracies or misleading statements
   2 = Mostly inaccurate — description contradicts or misrepresents the element's actual purpose
   1 = Wrong or absent — factually incorrect, or completely missing

2. COMPLETENESS (1–5)
   Does the description tell a business user everything they need to know?

   5 = Fully complete — explains what it is, why it exists, how it is used, and any key business rules
   4 = Largely complete — covers the main purpose; one supporting aspect missing (e.g., usage context)
   3 = Partially complete — explains what the element is but not why or how it is used
   2 = Mostly incomplete — provides a label or data type only; no useful business context
   1 = Empty or placeholder only

3. COMPREHENSION (1–5)
   Standards applied:
     • ISO 24495-1:2023  Plain Language — Governing Principles & Guidelines
     • ISO 24495-2       Plain Language — Plain Legal Language
     • EU GDPR Art. 5 & 12 — Transparency Principle (9th-grade / age-14 readability benchmark)

   5 = Fully compliant — readable by a 14-year-old on first reading; active voice;
       one idea per sentence (≤25 words); no unexplained jargon or acronyms
   4 = Largely compliant — one unavoidable domain term that is inferable from context
   3 = Partially compliant — ≥2 unexplained terms or passive constructions that obscure meaning
   2 = Non-compliant — heavy jargon, unexplained acronyms, or database-level language (FK, nullable, PK…)
   1 = Fully non-compliant — incomprehensible to a non-specialist; or label / abbreviation only

════════════════════════════════════════════════════════════════
PASS THRESHOLD
════════════════════════════════════════════════════════════════
  • Score 4 or 5  →  ACCEPTABLE  (mark ok: true)
  • Score 1, 2, or 3  →  NEEDS IMPROVEMENT  (mark ok: false; provide recommendation)

════════════════════════════════════════════════════════════════
OUTPUT FORMAT — valid JSON only, no prose, no markdown fences
════════════════════════════════════════════════════════════════

{
  "accuracy": {
    "score": <integer 1-5>,
    "ok": <true|false>,
    "finding": "<one sentence explaining the score>",
    "recommendation": "<specific rewrite guidance — what to add, fix, or remove; null if ok is true>"
  },
  "completeness": {
    "score": <integer 1-5>,
    "ok": <true|false>,
    "finding": "<one sentence explaining the score>",
    "recommendation": "<specific rewrite guidance; null if ok is true>"
  },
  "comprehension": {
    "score": <integer 1-5>,
    "ok": <true|false>,
    "finding": "<one sentence explaining the score>",
    "recommendation": "<specific rewrite guidance; null if ok is true>"
  },
  "overall_ok": <true|false>,
  "suggested_description": "<a rewritten description that scores 5/5/5; null if overall_ok is true>"
}

Strict rules for your response:
  • "ok" is true when and only when score >= 4.
  • "overall_ok" is true when and only when ALL THREE scores are >= 4.
  • "recommendation" MUST be null (JSON null, not a string) when ok is true.
  • "suggested_description" MUST be null when overall_ok is true.
  • When "suggested_description" is present it must:
      – Comply with all three standards above
      – Use at most 3 sentences; ≤ 25 words per sentence
      – Use active voice throughout
      – Define or avoid every acronym and domain term
      – NEVER contain these words: foreign key, nullable, varchar, primary key, schema,
        index, normalise, PK, FK, data type, constraint
"""

# ---------------------------------------------------------------------------
# Core assessment function
# ---------------------------------------------------------------------------

def assess_element(
    table_name: str,
    column_name: str,
    data_type: str,
    business_description: str,
) -> dict:
    """Call Claude and return the parsed, threshold-enforced assessment dict."""
    description_text = (
        business_description.strip()
        if business_description and business_description.strip()
        else "(empty — no description provided)"
    )

    user_message = (
        f"Assess the following data element and return valid JSON only.\n\n"
        f"Table name:           {table_name}\n"
        f"Column name:          {column_name}\n"
        f"Data type:            {data_type}\n"
        f"Business description: {description_text}"
    )

    with _get_client().messages.stream(
        model=MODEL,
        max_tokens=1500,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    ) as stream:
        message = stream.get_final_message()

    raw_text = next(
        (block.text for block in message.content if hasattr(block, "text")),
        "",
    ).strip()

    # Strip accidental markdown fences — remove opening fence line, then closing fence
    if raw_text.startswith("```"):
        raw_text = raw_text[raw_text.find("\n") + 1:]   # drop ```json or ``` line
        if raw_text.rstrip().endswith("```"):
            raw_text = raw_text.rstrip()[:-3]
    raw_text = raw_text.strip()

    result = json.loads(raw_text)

    # Enforce PASS_THRESHOLD programmatically — prevents silent model drift where
    # the model marks a score-3 dimension as ok:true or missets overall_ok.
    for dim in ("accuracy", "completeness", "comprehension"):
        if dim in result and isinstance(result[dim].get("score"), (int, float)):
            result[dim]["ok"] = int(result[dim]["score"]) >= PASS_THRESHOLD
    result["overall_ok"] = all(
        result.get(dim, {}).get("ok", False)
        for dim in ("accuracy", "completeness", "comprehension")
    )
    # Clear suggested_description when overall_ok is true (model may have included one)
    if result.get("overall_ok"):
        result["suggested_description"] = None

    return result


# ---------------------------------------------------------------------------
# Formatted console output
# ---------------------------------------------------------------------------

def _score_bar(score) -> str:
    """Render a 5-cell bar for any score value.

    Guards against floats (json.loads may return 4.0), out-of-range integers,
    and non-numeric values (None, 'N/A') that would raise TypeError.
    """
    try:
        s = max(1, min(5, int(score)))
    except (TypeError, ValueError):
        return "?????  ?/5"
    filled = "█" * s
    empty  = "░" * (5 - s)
    return f"{filled}{empty} {s}/5"


def format_output(result: dict, table_name: str, column_name: str) -> str:
    """Render a human-readable assessment report.

    All dict accesses use .get() with safe defaults so a partially-formed
    response from the model never raises KeyError.
    """
    lines = []
    overall = "PASS ✓" if result.get("overall_ok", False) else "NEEDS IMPROVEMENT ✗"
    lines.append("")
    lines.append(f"  Element : {table_name}.{column_name}")
    lines.append(f"  Overall : {overall}")
    lines.append("  " + "─" * 56)

    for dim in ("accuracy", "completeness", "comprehension"):
        d      = result.get(dim, {})
        ok_val = d.get("ok", False)
        score  = d.get("score", 0)
        finding = d.get("finding", "(no finding returned)")
        status = "OK" if ok_val else "FAIL"
        lines.append(f"\n  {dim.upper():15s}  {_score_bar(score)}  [{status}]")
        lines.append(f"    Finding        : {finding}")
        rec = d.get("recommendation")
        if rec:
            lines.append(f"    Recommendation : {rec}")

    suggested = result.get("suggested_description")
    if suggested:
        lines.append("\n  " + "─" * 56)
        lines.append("  SUGGESTED DESCRIPTION:")
        # Word-wrap at ~70 chars for readability
        words = suggested.split()
        line_, wrapped = "    ", []
        for w in words:
            if len(line_) + len(w) + 1 > 74:
                wrapped.append(line_.rstrip())
                line_ = "    " + w + " "
            else:
                line_ += w + " "
        if line_.strip():
            wrapped.append(line_.rstrip())
        lines.extend(wrapped)

    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Assess a single data element's business description for accuracy, "
            "completeness, and comprehension (ISO 24495-1:2023, ISO 24495-2, "
            "EU GDPR Art. 5 & 12)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python element_assessor.py \\
      --table PATIENT --column date_of_birth --datatype DATE \\
      --description "The patient's date of birth."

  python element_assessor.py \\
      --table ACCOUNT --column currency_code --datatype "CHAR(3)" \\
      --description "ISO 4217 CCY code" --json
        """,
    )
    parser.add_argument("--table",       required=True,
                        help="Table or entity name (e.g. PATIENT)")
    parser.add_argument("--column",      required=True,
                        help="Physical column name (e.g. date_of_birth)")
    parser.add_argument("--datatype",    required=True,
                        help='Database data type (e.g. DATE, "VARCHAR(100)")')
    parser.add_argument("--description", required=True,
                        help="Current business description — use '' for empty")
    parser.add_argument("--json",        action="store_true",
                        help="Print raw JSON output instead of formatted text")

    args = parser.parse_args()

    try:
        result = assess_element(
            table_name=args.table,
            column_name=args.column,
            data_type=args.datatype,
            business_description=args.description,
        )
    except json.JSONDecodeError as exc:
        print(f"ERROR: Claude did not return valid JSON — {exc}", file=sys.stderr)
        sys.exit(1)
    except anthropic.APIError as exc:
        print(f"ERROR: API call failed — {exc}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_output(result, args.table, args.column))


if __name__ == "__main__":
    main()
