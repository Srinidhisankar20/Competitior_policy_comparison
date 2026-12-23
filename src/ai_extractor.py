
import json
import logging
import re

from pathlib import Path
from typing import Optional, List

from pydantic import BaseModel, Field, ConfigDict
from langchain_ollama import ChatOllama


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_DIR = BASE_DIR / "extracted_data"
OUTPUT_DIR = BASE_DIR / "ai_extracted_data"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MODEL_NAME = "llama-3.2-3b-it:latest"

# Keep the model response deterministic
TEMPERATURE = 0


# ============================================================
# 2. LOGGING CONFIGURATION
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)


# ============================================================
# 3. PYDANTIC DATA MODELS
# ============================================================

class VehicleDetails(BaseModel):

    year: Optional[int] = None
    make: Optional[str] = None
    model: Optional[str] = None


class CoverageDetails(BaseModel):

    coverage_name: str

    limit: Optional[str] = None

    deductible: Optional[str] = None

    base_premium: Optional[float] = None

    source_page: Optional[int] = None


class PremiumAdjustment(BaseModel):

    adjustment_name: str

    amount: Optional[float] = None

    adjustment_type: str

    source_page: Optional[int] = None


class PolicyDetails(BaseModel):

    model_config = ConfigDict(extra="forbid")

    insurer_name: Optional[str] = None

    policy_number: Optional[str] = None

    named_insured: Optional[str] = None

    policy_term: Optional[str] = None

    term_length: Optional[str] = None

    state: Optional[str] = None

    vehicle: VehicleDetails = Field(
        default_factory=VehicleDetails
    )

    coverages: List[CoverageDetails] = Field(
        default_factory=list
    )

    premium_adjustments: List[PremiumAdjustment] = Field(
        default_factory=list
    )

    declared_total: Optional[float] = None

    source_document: str

    extraction_status: str = "completed"

    review_required: bool = False

    review_reasons: List[str] = Field(
        default_factory=list
    )


# ============================================================
# 4. INITIALIZE LOCAL LLM
# ============================================================

def initialize_llm():

    logger.info(
        f"Initializing local model: {MODEL_NAME}"
    )

    llm = ChatOllama(
        model=MODEL_NAME,
        temperature=TEMPERATURE,
        format="json"
    )

    return llm


# ============================================================
# 5. READ EXTRACTED PDF JSON
# ============================================================

def read_extracted_json(json_path: Path) -> dict:

    with open(
        json_path,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def prepare_document_text(extracted_data: dict) -> str:

    document_text = []

    for page in extracted_data.get("pages", []):

        page_number = page.get("page_number")

        page_text = page.get("text", "")

        document_text.append(
            f"\n--- PAGE {page_number} ---\n"
            f"{page_text}"
        )

    return "\n".join(document_text)


# ============================================================
# 6. AI EXTRACTION PROMPT
# ============================================================


def create_extraction_prompt(
    document_text: str,
    document_name: str
) -> str:

    return f"""
You are an expert insurance declaration document extraction assistant.

Extract structured information ONLY from the supplied document.

DOCUMENT NAME:
{document_name}

DOCUMENT CONTENT:
{document_text}


EXTRACTION REQUIREMENTS

1. POLICY INFORMATION

Extract:
- insurer_name
- policy_number
- named_insured
- policy_term
- term_length
- state


2. VEHICLE INFORMATION

Extract:
- year
- make
- model


3. COVERAGE DETAILS

Extract every coverage from the COVERAGE DETAILS table.

The table has these four columns:

Coverage
Limit
Deductible
6-month base premium

For EVERY coverage, extract:

- coverage_name
- limit
- deductible
- base_premium
- source_page

IMPORTANT TABLE EXTRACTION RULES:

- Each coverage is represented by a table row.
- The base_premium MUST come from the fourth column.
- Do not return the column heading as a field value.
- Do not confuse the coverage limit with the base premium.
- Extract the actual monetary amount associated with that coverage.
- Preserve the original coverage name.
- Preserve the original limit and deductible.
- Return base_premium as a JSON number.

Example:

If the document contains:

Bodily Injury Liability
$30,000 per person / $60,000 per accident
N/A
$180.00

Return:

{{
    "coverage_name": "Bodily Injury Liability",
    "limit": "$30,000 per person / $60,000 per accident",
    "deductible": "N/A",
    "base_premium": 180.00,
    "source_page": 1
}}

Repeat this for every coverage.

If the actual premium cannot be identified, return null.
Never guess a premium.


4. PREMIUM ADJUSTMENTS

Extract ALL entries from the PREMIUM SUMMARY section.

Include:
- Discounts
- Surcharges
- Endorsements
- Fees

For each adjustment extract:

- adjustment_name
- amount
- adjustment_type
- source_page

Allowed adjustment types:

discount
surcharge
endorsement
fee

IMPORTANT:

- Return amounts as positive JSON numbers.
- Remove currency symbols and commas.
- Discounts must also be positive numbers.
- The adjustment_type identifies whether the amount is added or subtracted.
- Do not omit any adjustment.
- Do not include the base coverage premium as an adjustment.
- Do not include the displayed total as an adjustment.


5. DECLARED TOTAL

Extract the exact displayed final six-month premium.

Return it as a JSON number.

Do not calculate or modify this value.


6. GENERAL RULES

- Only use information explicitly present in the document.
- Never invent missing information.
- Use null for unavailable values.
- Do not calculate premiums.
- Do not change coverage limits or deductibles.
- Extract all coverage records.
- Extract all premium adjustments.
- Use the correct page number.
- Return valid JSON only.
- Do not include Markdown code fences.
- Numeric fields must contain JSON numbers, not strings.


RETURN EXACTLY THIS JSON STRUCTURE:

{{
    "insurer_name": null,
    "policy_number": null,
    "named_insured": null,
    "policy_term": null,
    "term_length": null,
    "state": null,

    "vehicle": {{
        "year": null,
        "make": null,
        "model": null
    }},

    "coverages": [
        {{
            "coverage_name": "",
            "limit": null,
            "deductible": null,
            "base_premium": null,
            "source_page": 1
        }}
    ],

    "premium_adjustments": [
        {{
            "adjustment_name": "",
            "amount": null,
            "adjustment_type": "",
            "source_page": 1
        }}
    ],

    "declared_total": null
}}
"""

# ============================================================
# 7. PARSE AND VALIDATE LLM RESPONSE
# ============================================================


def clean_money(value):
    """
    Convert currency values into positive numeric values.

    Examples:
        "$180.00"  -> 180.00
        "-$35.00"  -> 35.00
        "$1,200.00" -> 1200.00

    Invalid text such as "6-month base premium"
    is rejected rather than converted into a guessed value.
    """

    if value is None:
        return None

    if isinstance(value, (int, float)):
        return abs(float(value))

    if isinstance(value, str):

        cleaned = value.strip()

        # Remove currency symbols, commas and spaces
        cleaned = re.sub(r"[$,\s]", "", cleaned)

        # Remove negative sign because adjustment type
        # determines whether an amount is added or subtracted
        cleaned = cleaned.replace("-", "")

        # Accept only numeric values
        if not re.fullmatch(r"\d+(?:\.\d{1,2})?", cleaned):
            return None

        return float(cleaned)

    return None



def parse_llm_response(
    response_text: str,
    document_name: str
) -> PolicyDetails:

    try:

        # Remove optional Markdown code fences
        cleaned_response = response_text.strip()

        cleaned_response = re.sub(
            r"^```(?:json)?\s*",
            "",
            cleaned_response,
            flags=re.IGNORECASE
        )

        cleaned_response = re.sub(
            r"\s*```$",
            "",
            cleaned_response
        )

        extracted_json = json.loads(cleaned_response)

        # Clean coverage premiums
        for coverage in extracted_json.get("coverages", []):

            coverage["base_premium"] = clean_money(
                coverage.get("base_premium")
            )

        # Clean adjustment amounts
        for adjustment in extracted_json.get(
            "premium_adjustments", []
        ):

            adjustment["amount"] = clean_money(
                adjustment.get("amount")
            )

        # Clean declared total
        extracted_json["declared_total"] = clean_money(
            extracted_json.get("declared_total")
        )

        # Add source document
        extracted_json["source_document"] = document_name

        # Validate using Pydantic
        policy_data = PolicyDetails.model_validate(
            extracted_json
        )

        return policy_data

    except Exception as e:

        logger.error(
            f"Response validation failed for "
            f"{document_name}: {e}"
        )

        raise


# ============================================================
# 8. REVIEW CHECKS
# ============================================================

def check_extraction_quality(
    policy_data: PolicyDetails
) -> PolicyDetails:

    review_reasons = []

    if not policy_data.insurer_name:
        review_reasons.append(
            "Insurer name is missing."
        )

    if not policy_data.policy_term:
        review_reasons.append(
            "Policy term is missing."
        )

    if len(policy_data.coverages) != 6:
        review_reasons.append(
            f"Expected 6 coverages, "
            f"but extracted {len(policy_data.coverages)}."
        )

    for coverage in policy_data.coverages:

        if coverage.base_premium is None:
            review_reasons.append(
                f"Missing base premium for "
                f"{coverage.coverage_name}."
            )

        if not coverage.coverage_name:
            review_reasons.append(
                "Coverage name is missing."
            )

        if coverage.source_page is None:
            review_reasons.append(
                f"Missing source page for "
                f"{coverage.coverage_name}."
            )

    if policy_data.declared_total is None:
        review_reasons.append(
            "Declared total premium is missing."
        )

    for adjustment in policy_data.premium_adjustments:

        if adjustment.amount is None:
            review_reasons.append(
                f"Missing amount for adjustment: "
                f"{adjustment.adjustment_name}."
            )

        if adjustment.adjustment_type not in {
            "discount",
            "surcharge",
            "endorsement",
            "fee"
        }:
            review_reasons.append(
                f"Invalid adjustment type: "
                f"{adjustment.adjustment_type}."
            )
            # Expected seven premium adjustments
    if len(policy_data.premium_adjustments) != 7:

        review_reasons.append(
            f"Expected 7 premium adjustments, "
            f"but extracted {len(policy_data.premium_adjustments)}."
        )

    policy_data.review_reasons = review_reasons

    policy_data.review_required = bool(
        review_reasons
    )

    if policy_data.review_required:
        policy_data.extraction_status = "review_required"

    return policy_data


# ============================================================
# 9. PROCESS A SINGLE DOCUMENT
# ============================================================

def extract_policy_information(
    llm,
    json_path: Path
) -> Optional[PolicyDetails]:

    logger.info(
        f"Starting AI extraction: {json_path.name}"
    )

    try:

        # Read extracted PDF text
        extracted_data = read_extracted_json(
            json_path
        )

        document_text = prepare_document_text(
            extracted_data
        )

        if not document_text.strip():

            raise ValueError(
                "No text available for AI extraction."
            )

        # Build prompt
        prompt = create_extraction_prompt(
            document_text,
            extracted_data["document_name"]
        )

        # Invoke local LLM
        response = llm.invoke(prompt)

        # Parse response
        policy_data = parse_llm_response(
            response.content,
            extracted_data["document_name"]
        )

        # Perform extraction quality checks
        policy_data = check_extraction_quality(
            policy_data
        )

        logger.info(
            f"AI extraction completed: {json_path.name}"
        )

        return policy_data

    except Exception as e:

        logger.exception(
            f"AI extraction failed for {json_path.name}"
        )

        return None


# ============================================================
# 10. SAVE STRUCTURED JSON
# ============================================================

def save_policy_data(
    policy_data: PolicyDetails
) -> Path:

    filename = Path(
        policy_data.source_document
    ).stem

    output_path = (
        OUTPUT_DIR / f"{filename}_structured.json"
    )

    with open(
        output_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            policy_data.model_dump(),
            file,
            indent=4,
            ensure_ascii=False
        )

    logger.info(
        f"Structured JSON saved: {output_path.name}"
    )

    return output_path


# ============================================================
# 11. PROCESS ALL DOCUMENTS
# ============================================================

def process_all_documents():

    json_files = sorted(
        INPUT_DIR.glob("*.json")
    )

    if not json_files:

        logger.warning(
            f"No extracted JSON files found in {INPUT_DIR}"
        )

        return

    logger.info(
        f"Found {len(json_files)} extracted documents."
    )

    llm = initialize_llm()

    successful = 0
    failed = 0

    for json_path in json_files:

        policy_data = extract_policy_information(
            llm,
            json_path
        )

        if policy_data is None:

            failed += 1
            continue

        output_path = save_policy_data(
            policy_data
        )

        successful += 1

        print("\n" + "=" * 60)

        print(
            f"Document: {policy_data.source_document}"
        )

        print(
            f"Insurer: {policy_data.insurer_name}"
        )

        print(
            f"Coverages extracted: "
            f"{len(policy_data.coverages)}"
        )

        print(
            f"Declared total: "
            f"{policy_data.declared_total}"
        )

        print(
            f"Review required: "
            f"{policy_data.review_required}"
        )

        if policy_data.review_reasons:

            print("Review reasons:")

            for reason in policy_data.review_reasons:
                print(f" - {reason}")

        print(
            f"Output: {output_path}"
        )

        print("=" * 60)

    print("\n========== AI EXTRACTION SUMMARY ==========")

    print(f"Total documents : {len(json_files)}")
    print(f"Successful      : {successful}")
    print(f"Failed          : {failed}")

    print(f"\nOutput directory: {OUTPUT_DIR}")


# ============================================================
# 12. MAIN
# ============================================================

if __name__ == "__main__":

    process_all_documents()
