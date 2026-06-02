# Element Assessor — Business Description Quality Assessment

`element_assessor.py` is a single-element agentic workflow that evaluates the quality of a data element's business description. It calls Claude (`claude-opus-4-7`) and returns a structured verdict covering three quality dimensions, together with targeted recommendations and a compliant rewrite when the description falls short.

---

## Standards Applied

Every assessment is grounded in three international standards:

| Standard | Scope |
|---|---|
| **ISO 24495-1:2023** — Plain Language: Governing Principles & Guidelines | Sentence structure, active voice, one idea per sentence, ≤ 25 words |
| **ISO 24495-2** — Plain Language: Plain Legal Language | No unexplained abbreviations; define terms inline; avoid passive voice |
| **EU GDPR Articles 5 & 12** — Transparency Principle | Readable by a 9th-grade reader (age 14); state who, what, when, and why |

---

## Prerequisites

```powershell
pip install anthropic
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

---

## How to Run

### Minimum invocation

```powershell
python element_assessor.py `
  --table  <TABLE_NAME> `
  --column <column_name> `
  --datatype <DATA_TYPE> `
  --description "<current business description>"
```

### All arguments

| Argument | Required | Description |
|---|---|---|
| `--table` | Yes | Table or entity name — e.g. `PATIENT`, `ACCOUNT` |
| `--column` | Yes | Physical column name — e.g. `date_of_birth`, `account_id` |
| `--datatype` | Yes | Database data type — e.g. `DATE`, `INTEGER`, `"VARCHAR(100)"` |
| `--description` | Yes | Current business description. Use `""` for an empty description |
| `--json` | No | Print raw JSON instead of formatted console output |

### Examples

**Good description — expect all-pass:**
```powershell
python element_assessor.py `
  --table PATIENT `
  --column patient_id `
  --datatype INTEGER `
  --description "A unique number assigned to every patient when they are first registered. It never changes and is used across all systems to link appointments, test results, and medical records to the correct person."
```

**Jargon-heavy description — expect failures:**
```powershell
python element_assessor.py `
  --table ACCOUNT `
  --column currency_code `
  --datatype "CHAR(3)" `
  --description "ISO 4217 CCY code"
```

**Empty description — all dimensions fail:**
```powershell
python element_assessor.py `
  --table MEDICATION_ORDER `
  --column dosage_amount `
  --datatype "DECIMAL(10,3)" `
  --description ""
```

**Raw JSON output (pipe into other tools):**
```powershell
python element_assessor.py `
  --table DIAGNOSIS `
  --column icd10_code `
  --datatype "VARCHAR(10)" `
  --description "ICD-10 diag code" `
  --json
```

---

## Scoring Rubric

Each dimension is scored from **1** (worst) to **5** (best). A score of **4 or 5** is acceptable (`ok: true`). A score of **1, 2, or 3** requires improvement (`ok: false`).

### Accuracy

| Score | Meaning |
|---|---|
| 5 | Fully accurate — every statement is correct; reflects the element's true purpose and usage |
| 4 | Largely accurate — core meaning is correct; one minor imprecision or omission |
| 3 | Partially accurate — core meaning present but contains material inaccuracies or misleading statements |
| 2 | Mostly inaccurate — description contradicts or misrepresents the element's actual purpose |
| 1 | Wrong or absent — factually incorrect or completely missing |

### Completeness

| Score | Meaning |
|---|---|
| 5 | Fully complete — explains what, why, how used, and any key business rules |
| 4 | Largely complete — covers the main purpose; one supporting aspect missing |
| 3 | Partially complete — explains what the element is but not why or how it is used |
| 2 | Mostly incomplete — provides a label or data type only; no useful business context |
| 1 | Empty or placeholder only |

### Comprehension *(ISO 24495-1:2023 · ISO 24495-2 · EU GDPR Art. 5 & 12)*

| Score | Meaning |
|---|---|
| 5 | Fully compliant — readable by a 14-year-old; active voice; one idea per sentence (≤ 25 words); no unexplained jargon |
| 4 | Largely compliant — one unavoidable domain term that is inferable from context |
| 3 | Partially compliant — ≥ 2 unexplained terms or passive constructions that obscure meaning |
| 2 | Non-compliant — heavy jargon, unexplained acronyms, or database-level language |
| 1 | Fully non-compliant — incomprehensible to a non-specialist; or label / abbreviation only |

---

## Output JSON Structure

When `--json` is used, or when importing `assess_element()` programmatically, the function returns the following structure:

```json
{
  "accuracy": {
    "score": 3,
    "ok": false,
    "finding": "The description references the standard but gives no business context.",
    "recommendation": "State what the code controls and when it is assigned."
  },
  "completeness": {
    "score": 2,
    "ok": false,
    "finding": "Label only — no explanation of purpose or usage.",
    "recommendation": "Add what the code controls and when it is set."
  },
  "comprehension": {
    "score": 1,
    "ok": false,
    "finding": "ISO 4217 CCY code is an unexplained acronym string not readable by a 14-year-old.",
    "recommendation": "Replace acronyms with plain language."
  },
  "overall_ok": false,
  "suggested_description": "The three-letter code that identifies the currency used for this account, such as USD for US dollars or EUR for euros. It controls which currency the account balance and all transactions are recorded in."
}
```

### Field reference

| Field | Type | Description |
|---|---|---|
| `accuracy.score` | Integer 1–5 | Accuracy score against the rubric |
| `accuracy.ok` | Boolean | `true` when score ≥ 4 |
| `accuracy.finding` | String | One sentence explaining the score |
| `accuracy.recommendation` | String \| null | Specific rewrite guidance; `null` when `ok` is `true` |
| `completeness.score` | Integer 1–5 | Completeness score |
| `completeness.ok` | Boolean | `true` when score ≥ 4 |
| `completeness.finding` | String | One sentence explaining the score |
| `completeness.recommendation` | String \| null | Rewrite guidance; `null` when `ok` is `true` |
| `comprehension.score` | Integer 1–5 | Plain-language / standards-compliance score |
| `comprehension.ok` | Boolean | `true` when score ≥ 4 |
| `comprehension.finding` | String | One sentence explaining the score |
| `comprehension.recommendation` | String \| null | Rewrite guidance; `null` when `ok` is `true` |
| `overall_ok` | Boolean | `true` only when **all three** scores are ≥ 4 |
| `suggested_description` | String \| null | A fully compliant rewrite (5/5/5); `null` when `overall_ok` is `true` |

### Rules enforced on `suggested_description`

When present, the suggested description must:

- Use at most **3 sentences**
- Contain **≤ 25 words per sentence**
- Use **active voice** throughout
- **Define or avoid** every acronym and domain term
- Never use: `foreign key`, `nullable`, `varchar`, `primary key`, `schema`, `index`, `PK`, `FK`, `normalise`, `data type`, `constraint`

---

## Formatted Console Output

When run without `--json`, the script prints a human-readable assessment:

```
  Element : ACCOUNT.currency_code
  Overall : NEEDS IMPROVEMENT ✗
  ────────────────────────────────────────────────────────

  ACCURACY         ███░░ 3/5  [FAIL]
    Finding        : The description references ISO 4217 but gives no business context.
    Recommendation : State that this stores the three-letter currency code used to
                     denominate account balances and transactions.

  COMPLETENESS     ██░░░ 2/5  [FAIL]
    Finding        : Label only — no explanation of purpose or usage.
    Recommendation : Add what the code controls and when it is set.

  COMPREHENSION    █░░░░ 1/5  [FAIL]
    Finding        : "ISO 4217 CCY code" is an unexplained acronym string — not
                     readable by a 14-year-old.
    Recommendation : Replace acronyms with plain language.

  ────────────────────────────────────────────────────────
  SUGGESTED DESCRIPTION:
    The three-letter code that identifies the currency used for this account,
    such as USD for US dollars or EUR for euros. It controls which currency
    the account balance and all transactions are recorded in.
```

```
  Element : PATIENT.patient_id
  Overall : PASS ✓
  ────────────────────────────────────────────────────────

  ACCURACY         █████ 5/5  [OK]
    Finding        : The description correctly captures the unique identifier role
                     and its immutability.

  COMPLETENESS     █████ 5/5  [OK]
    Finding        : Explains what, why, and how the identifier is used across systems.

  COMPREHENSION    █████ 5/5  [OK]
    Finding        : Plain language; active voice; no jargon; readable by a 14-year-old.
```

---

## Programmatic Use

`assess_element()` can be imported and called directly from other Python scripts:

```python
from element_assessor import assess_element

result = assess_element(
    table_name="PATIENT",
    column_name="date_of_birth",
    data_type="DATE",
    business_description="The patient's date of birth.",
)

if result["overall_ok"]:
    print("Description is acceptable.")
else:
    for dim in ("accuracy", "completeness", "comprehension"):
        d = result[dim]
        if not d["ok"]:
            print(f"{dim}: score {d['score']} — {d['recommendation']}")
    print(f"\nSuggested: {result['suggested_description']}")
```

---

## Model and Configuration

| Setting | Value |
|---|---|
| Model | `claude-opus-4-7` |
| Thinking mode | Adaptive (`thinking: {"type": "adaptive"}`) |
| Pass threshold | Score ≥ 4 |
| Max output tokens | 1 500 |

---

## Error Handling

| Condition | Behaviour |
|---|---|
| Claude returns non-JSON | Prints error to stderr; exits with code 1 |
| API error (auth, rate limit, etc.) | Prints error to stderr; exits with code 1 |
| Empty `--description` | Treated as missing; all three dimensions will fail with scores of 1 |
