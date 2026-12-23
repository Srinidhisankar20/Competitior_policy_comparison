
import re
import json
import logging
from pathlib import Path
from typing import Optional

import pymupdf


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

PDF_DIR = BASE_DIR / "data" / "sample input pdfs"

OUTPUT_DIR = BASE_DIR / "rule_extracted_data"
OUTPUT_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def extract_pdf_text(pdf_path: Path) -> str:
    """Extract selectable text from a PDF."""

    with pymupdf.open(pdf_path) as document:
        return "\n".join(
            page.get_text("text") for page in document
        )


def clean_lines(text: str) -> list:
    """Remove empty lines and normalize whitespace."""

    return [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]


def parse_money(value: str) -> Optional[float]:
    """Convert a monetary string into a numeric value."""

    if not value:
        return None

    value = value.strip().replace(",", "").replace("$", "")

    negative = value.startswith(("-", "−"))

    value = value.lstrip("-−").strip()

    try:
        amount = float(value)
        return amount
    except ValueError:
        return None


def find_next_value(lines: list, label: str) -> Optional[str]:
    """Find the value appearing immediately after a label."""

    for index, line in enumerate(lines):

        if line.lower() == label.lower():

            if index + 1 < len(lines):
                return lines[index + 1]

    return None


def find_money_in_line(line: str) -> Optional[float]:
    """Find a monetary amount in a line."""

    match = re.search(
        r"[−-]?\$?\s*\d[\d,]*\.\d{2}",
        line
    )

    if match:
        return parse_money(match.group())

    return None


# --------------------------------------------------
# POLICY INFORMATION
# --------------------------------------------------

def extract_policy_information(lines: list) -> dict:

    insurer_name = lines[0] if lines else None

    policy_number = find_next_value(
        lines, "Policy number"
    )

    named_insured = find_next_value(
        lines, "Named insured"
    )

    policy_term = find_next_value(
        lines, "Policy term"
    )

    state = find_next_value(
        lines, "State / jurisdiction"
    )

    term_length = find_next_value(
        lines, "Term length"
    )

    vehicle_text = find_next_value(
        lines, "Vehicle"
    )

    vehicle = {
        "year": None,
        "make": None,
        "model": None
    }

    if vehicle_text:

        match = re.match(
            r"(\d{4})\s+(\S+)\s+(.+)",
            vehicle_text
        )

        if match:
            vehicle = {
                "year": int(match.group(1)),
                "make": match.group(2),
                "model": match.group(3)
            }

    return {
        "insurer_name": insurer_name,
        "policy_number": policy_number,
        "named_insured": named_insured,
        "policy_term": policy_term,
        "term_length": term_length,
        "state": state,
        "vehicle": vehicle
    }


# --------------------------------------------------
# COVERAGE EXTRACTION
# --------------------------------------------------

def extract_coverages(lines: list) -> list:

    coverages = []

    try:
        start = lines.index("COVERAGE DETAILS") + 1
        end = lines.index("PREMIUM SUMMARY")

    except ValueError:
        logging.error("Coverage section not found.")
        return coverages

    section = lines[start:end]

    # Remove all four table headings.
    headers = {
        "coverage",
        "limit",
        "deductible",
        "6-month base premium"
    }

    section = [
        line for line in section
        if line.strip().lower() not in headers
    ]

    # Each coverage contains:
    # Coverage name, Limit, Deductible, Premium.

    if len(section) % 4 != 0:
        logging.warning(
            f"Unexpected coverage section length: {len(section)} lines"
        )

    for index in range(0, len(section) - 3, 4):

        coverage_name = section[index]
        limit = section[index + 1]
        deductible = section[index + 2]
        premium_text = section[index + 3]

        premium = find_money_in_line(premium_text)

        coverages.append({
            "coverage_name": coverage_name,
            "limit": limit,
            "deductible": deductible,
            "base_premium": premium,
            "source_page": 1
        })

    return coverages


# --------------------------------------------------
# PREMIUM ADJUSTMENT EXTRACTION
# --------------------------------------------------

def classify_adjustment(name: str) -> str:

    name_lower = name.lower()

    if "discount" in name_lower:
        return "discount"

    if "surcharge" in name_lower:
        return "surcharge"

    if "endorsement" in name_lower:
        return "endorsement"

    if "fee" in name_lower:
        return "fee"

    return "unknown"


def extract_premium_adjustments(lines: list) -> tuple:

    adjustments = []
    base_premium = None
    declared_total = None

    try:
        start = lines.index("PREMIUM SUMMARY") + 1

    except ValueError:
        logging.error("Premium summary not found.")
        return base_premium, adjustments, declared_total

    for index in range(start, len(lines)):

        line = lines[index]

        if line.lower() == "premium component":
            continue

        if line.lower() == "amount":
            continue

        if line.lower() == "base coverage premium":

            if index + 1 < len(lines):
                base_premium = find_money_in_line(
                    lines[index + 1]
                )

            continue

        if line.lower() == "displayed total":

            if index + 1 < len(lines):
                declared_total = find_money_in_line(
                    lines[index + 1]
                )

            break

        amount = find_money_in_line(line)

        # Adjustment labels are followed by their amounts.
        if amount is None and index + 1 < len(lines):

            next_amount = find_money_in_line(
                lines[index + 1]
            )

            if next_amount is not None:

                adjustment_name = line

                adjustments.append({
                    "adjustment_name": adjustment_name,
                    "amount": next_amount,
                    "adjustment_type": classify_adjustment(
                        adjustment_name
                    ),
                    "source_page": 1
                })

    return base_premium, adjustments, declared_total


# --------------------------------------------------
# VALIDATION
# --------------------------------------------------

def validate_policy(policy: dict) -> list:

    issues = []

    if not policy["insurer_name"]:
        issues.append("Insurer name missing.")

    if not policy["policy_number"]:
        issues.append("Policy number missing.")

    if not policy["policy_term"]:
        issues.append("Policy term missing.")

    if len(policy["coverages"]) != 6:
        issues.append(
            f"Expected 6 coverages, found {len(policy['coverages'])}."
        )

    for coverage in policy["coverages"]:

        if coverage["base_premium"] is None:
            issues.append(
                f"Missing premium for {coverage['coverage_name']}."
            )

    for adjustment in policy["premium_adjustments"]:

        if adjustment["adjustment_type"] == "unknown":
            issues.append(
                "Unknown adjustment type: "
                + adjustment["adjustment_name"]
            )

    if policy["declared_total"] is None:
        issues.append("Declared total missing.")

    # Check premium arithmetic.
    if (
        policy["base_premium"] is not None
        and policy["declared_total"] is not None
    ):

        calculated_total = policy["base_premium"]

        for adjustment in policy["premium_adjustments"]:

            amount = adjustment["amount"]
            adjustment_type = adjustment["adjustment_type"]

            if adjustment_type == "discount":
                calculated_total -= amount

            else:
                calculated_total += amount

        policy["calculated_total"] = round(
            calculated_total, 2
        )

        if abs(
            calculated_total - policy["declared_total"]
        ) > 0.01:

            issues.append(
                f"Premium mismatch: calculated "
                f"{calculated_total:.2f}, declared "
                f"{policy['declared_total']:.2f}."
            )

    return issues


# --------------------------------------------------
# MAIN EXTRACTION FUNCTION
# --------------------------------------------------

def extract_policy(pdf_path: Path) -> dict:

    logging.info(f"Processing: {pdf_path.name}")

    text = extract_pdf_text(pdf_path)
    lines = clean_lines(text)

    policy = extract_policy_information(lines)

    policy["coverages"] = extract_coverages(lines)

    (
        policy["base_premium"],
        policy["premium_adjustments"],
        policy["declared_total"]
    ) = extract_premium_adjustments(lines)

    policy["source_document"] = pdf_path.name

    issues = validate_policy(policy)

    policy["review_required"] = bool(issues)
    policy["review_reasons"] = issues

    policy["extraction_status"] = (
        "completed_with_review"
        if issues
        else "completed"
    )

    return policy


# --------------------------------------------------
# PROCESS ALL PDF DOCUMENTS
# --------------------------------------------------

def main():

    pdf_files = list(PDF_DIR.glob("*.pdf"))

    if not pdf_files:
        logging.error(f"No PDFs found in {PDF_DIR}")
        return

    logging.info(f"Found {len(pdf_files)} PDF documents.")

    for pdf_path in pdf_files:

        try:

            policy = extract_policy(pdf_path)

            output_file = (
                OUTPUT_DIR /
                f"{pdf_path.stem}.json"
            )

            with open(
                output_file,
                "w",
                encoding="utf-8"
            ) as file:

                json.dump(
                    policy,
                    file,
                    indent=4,
                    ensure_ascii=False
                )

            print("\n" + "=" * 50)
            print(f"Document: {pdf_path.name}")
            print(f"Insurer: {policy['insurer_name']}")
            print(f"Coverages: {len(policy['coverages'])}")
            print(
                f"Adjustments: {len(policy['premium_adjustments'])}"
            )
            print(
                f"Declared total: {policy['declared_total']}"
            )
            print(
                f"Review required: {policy['review_required']}"
            )

            if policy["review_reasons"]:
                print("Review reasons:")
                for issue in policy["review_reasons"]:
                    print("-", issue)

            print(f"Saved: {output_file}")

        except Exception as error:

            logging.exception(
                f"Failed to process {pdf_path.name}: {error}"
            )


if __name__ == "__main__":
    main()
