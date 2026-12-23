
import json
import logging
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_DIR = BASE_DIR / "rule_extracted_data"
OUTPUT_DIR = BASE_DIR / "normalized_data"

OUTPUT_DIR.mkdir(exist_ok=True)

logging.basicConfig(level=logging.INFO)


# --------------------------------------------------
# COVERAGE NAME MAPPING
# --------------------------------------------------

COVERAGE_MAPPING = {

    "bodily injury liability":
        "Bodily Injury Liability",

    "bi liability":
        "Bodily Injury Liability",

    "property damage liability":
        "Property Damage Liability",

    "pd liability":
        "Property Damage Liability",

    "personal injury protection":
        "Personal Injury Protection (PIP)",

    "personal injury protection (pip)":
        "Personal Injury Protection (PIP)",

    "pip":
        "Personal Injury Protection (PIP)",

    "uninsured/underinsured motorist bi":
        "Uninsured/Underinsured Motorist BI",

    "uninsured motorist bodily injury":
        "Uninsured/Underinsured Motorist BI",

    "um/uim bi":
        "Uninsured/Underinsured Motorist BI",

    "other than collision":
        "Comprehensive",

    "other than collision (comprehensive)":
        "Comprehensive",

    "comprehensive coverage":
        "Comprehensive",

    "comprehensive":
        "Comprehensive",

    "collision":
        "Collision",

    "collision coverage":
        "Collision"
}


# --------------------------------------------------
# NORMALIZE COVERAGE NAME
# --------------------------------------------------

def normalize_coverage_name(coverage_name):

    normalized_input = (
        coverage_name.strip()
        .lower()
    )

    return COVERAGE_MAPPING.get(
        normalized_input,
        None
    )


# --------------------------------------------------
# NORMALIZE POLICY DATA
# --------------------------------------------------

def normalize_policy(policy_data):

    normalized_policy = policy_data.copy()

    normalized_coverages = []

    review_reasons = list(
        policy_data.get("review_reasons", [])
    )

    for coverage in policy_data.get("coverages", []):

        normalized_name = normalize_coverage_name(
            coverage["coverage_name"]
        )

        normalized_coverage = coverage.copy()

        if normalized_name is None:

            normalized_coverage["normalized_name"] = None

            review_reasons.append(
                "Unrecognized coverage name: "
                + coverage["coverage_name"]
            )

        else:

            normalized_coverage["normalized_name"] = (
                normalized_name
            )

        normalized_coverages.append(
            normalized_coverage
        )

    normalized_policy["coverages"] = normalized_coverages

    # Detect duplicate normalized coverage names.
    recognized_names = [
        coverage["normalized_name"]
        for coverage in normalized_coverages
        if coverage["normalized_name"] is not None
    ]

    if len(recognized_names) != len(set(recognized_names)):

        review_reasons.append(
            "Duplicate normalized coverage names detected."
        )

    normalized_policy["review_reasons"] = list(
        dict.fromkeys(review_reasons)
    )

    normalized_policy["review_required"] = bool(
        normalized_policy["review_reasons"]
    )

    normalized_policy["extraction_status"] = (
        "completed_with_review"
        if normalized_policy["review_required"]
        else "completed"
    )

    return normalized_policy


# --------------------------------------------------
# PROCESS ALL POLICIES
# --------------------------------------------------

def main():

    json_files = list(INPUT_DIR.glob("*.json"))

    if not json_files:

        logging.error("No extracted JSON files found.")
        return

    logging.info(
        f"Found {len(json_files)} policy documents."
    )

    for file_path in json_files:

        with open(
            file_path,
            "r",
            encoding="utf-8"
        ) as file:

            policy_data = json.load(file)

        normalized_policy = normalize_policy(
            policy_data
        )

        output_file = (
            OUTPUT_DIR / file_path.name
        )

        with open(
            output_file,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                normalized_policy,
                file,
                indent=4,
                ensure_ascii=False
            )

        print("\n" + "=" * 55)

        print(
            "Insurer:",
            normalized_policy["insurer_name"]
        )

        print("\nNormalized coverages:")

        for coverage in normalized_policy["coverages"]:

            print(
                coverage["coverage_name"],
                "->",
                coverage["normalized_name"]
            )

        print(
            "\nReview required:",
            normalized_policy["review_required"]
        )

        if normalized_policy["review_reasons"]:

            for reason in normalized_policy["review_reasons"]:
                print("-", reason)

        print("Saved:", output_file)


if __name__ == "__main__":
    main()
