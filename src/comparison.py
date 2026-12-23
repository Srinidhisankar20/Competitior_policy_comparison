
import json
import logging
from pathlib import Path
from collections import defaultdict

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_DIR = BASE_DIR / "normalized_data"
OUTPUT_DIR = BASE_DIR / "comparison_results"

OUTPUT_DIR.mkdir(exist_ok=True)

logging.basicConfig(level=logging.INFO)


# --------------------------------------------------
# LOAD POLICY DATA
# --------------------------------------------------

def load_policies():

    policies = []

    for file_path in INPUT_DIR.glob("*.json"):

        with open(file_path, "r", encoding="utf-8") as file:
            policy = json.load(file)

        policies.append(policy)

    return policies


# --------------------------------------------------
# COVERAGE COMPARISON
# --------------------------------------------------

def compare_coverages(policies):

    coverage_comparison = defaultdict(dict)

    for policy in policies:

        insurer = policy["insurer_name"]

        for coverage in policy["coverages"]:

            normalized_name = coverage.get("normalized_name")

            if not normalized_name:
                continue

            coverage_comparison[normalized_name][insurer] = {
                "original_name": coverage["coverage_name"],
                "limit": coverage["limit"],
                "deductible": coverage["deductible"],
                "base_premium": coverage["base_premium"],
                "source_document": policy["source_document"],
                "source_page": coverage.get("source_page")
            }

    return dict(coverage_comparison)


# --------------------------------------------------
# PREMIUM COMPARISON
# --------------------------------------------------

def compare_total_premiums(policies):

    premium_comparison = []

    for policy in policies:

        premium_comparison.append({
            "insurer_name": policy["insurer_name"],
            "base_premium": policy["base_premium"],
            "declared_total": policy["declared_total"],
            "calculated_total": policy.get("calculated_total"),
            "review_required": policy["review_required"]
        })

    premium_comparison.sort(
        key=lambda item: (
            item["declared_total"]
            if item["declared_total"] is not None
            else float("inf")
        )
    )

    return premium_comparison


# --------------------------------------------------
# ADJUSTMENT COMPARISON
# --------------------------------------------------

def compare_adjustments(policies):

    adjustment_comparison = defaultdict(dict)

    for policy in policies:

        insurer = policy["insurer_name"]

        for adjustment in policy["premium_adjustments"]:

            adjustment_name = adjustment["adjustment_name"]

            adjustment_comparison[adjustment_name][insurer] = {
                "amount": adjustment["amount"],
                "type": adjustment["adjustment_type"],
                "source_document": policy["source_document"],
                "source_page": adjustment.get("source_page")
            }

    return dict(adjustment_comparison)


# --------------------------------------------------
# COVERAGE EQUIVALENCE CHECK
# --------------------------------------------------

def check_coverage_equivalence(policies):

    if not policies:
        return {}

    coverage_names = [
        coverage["normalized_name"]
        for coverage in policies[0]["coverages"]
        if coverage.get("normalized_name")
    ]

    results = {}

    for coverage_name in coverage_names:

        values = []

        for policy in policies:

            matching = [
                coverage
                for coverage in policy["coverages"]
                if coverage.get("normalized_name") == coverage_name
            ]

            if len(matching) != 1:
                values.append(None)
                continue

            coverage = matching[0]

            values.append({
                "limit": coverage["limit"],
                "deductible": coverage["deductible"]
            })

        comparable = (
            all(value is not None for value in values)
            and all(value == values[0] for value in values)
        )

        results[coverage_name] = {
            "equivalent": comparable,
            "details": {
                policy["insurer_name"]: value
                for policy, value in zip(policies, values)
            }
        }

    return results


# --------------------------------------------------
# PREMIUM DIFFERENCE CALCULATION
# --------------------------------------------------

def calculate_premium_differences(premium_comparison):

    if not premium_comparison:
        return {}

    available = [
        item for item in premium_comparison
        if item["declared_total"] is not None
        and not item["review_required"]
    ]

    if not available:
        return {
            "lowest_premium_insurer": None,
            "lowest_premium": None,
            "differences": []
        }

    lowest = min(
        available,
        key=lambda item: item["declared_total"]
    )

    lowest_amount = lowest["declared_total"]

    differences = []

    for item in premium_comparison:

        if item["declared_total"] is None:
            continue

        difference = round(
            item["declared_total"] - lowest_amount,
            2
        )

        percentage = (
            round(
                (difference / lowest_amount) * 100,
                2
            )
            if lowest_amount else None
        )

        differences.append({
            "insurer_name": item["insurer_name"],
            "declared_total": item["declared_total"],
            "difference_from_lowest": difference,
            "percentage_above_lowest": percentage
        })

    return {
        "lowest_premium_insurer": lowest["insurer_name"],
        "lowest_premium": lowest_amount,
        "differences": differences
    }


# --------------------------------------------------
# ADJUSTMENT TOTALS
# --------------------------------------------------

def calculate_adjustment_summary(policies):

    summary = {}

    for policy in policies:

        totals = {
            "discount": 0.0,
            "surcharge": 0.0,
            "endorsement": 0.0,
            "fee": 0.0
        }

        for adjustment in policy["premium_adjustments"]:

            adjustment_type = adjustment["adjustment_type"]
            amount = adjustment["amount"]

            if (
                adjustment_type in totals
                and amount is not None
            ):
                totals[adjustment_type] += amount

        net_adjustment = (
            -totals["discount"]
            + totals["surcharge"]
            + totals["endorsement"]
            + totals["fee"]
        )

        summary[policy["insurer_name"]] = {
            "discounts": round(totals["discount"], 2),
            "surcharges": round(totals["surcharge"], 2),
            "endorsements": round(totals["endorsement"], 2),
            "fees": round(totals["fee"], 2),
            "net_adjustment": round(net_adjustment, 2)
        }

    return summary


# --------------------------------------------------
# GENERATE COMPARISON REPORT
# --------------------------------------------------

def generate_comparison():

    policies = load_policies()

    if len(policies) < 2:

        raise ValueError(
            "At least two policies are required for comparison."
        )

    # Do not silently compare policies requiring review.
    policies_requiring_review = [
        policy["insurer_name"]
        for policy in policies
        if policy.get("review_required", True)
    ]

    if policies_requiring_review:

        raise ValueError(
            "Resolve extraction issues before comparison: "
            + ", ".join(policies_requiring_review)
        )

    logging.info(
        f"Comparing {len(policies)} insurance policies."
    )

    coverage_data = compare_coverages(policies)

    premium_data = compare_total_premiums(policies)

    adjustment_data = compare_adjustments(policies)

    equivalence_data = check_coverage_equivalence(policies)

    premium_differences = calculate_premium_differences(
        premium_data
    )

    adjustment_summary = calculate_adjustment_summary(
        policies
    )

    report = {
        "report_name": "PolicyCompare AI - Competitive Analysis",

        "policy_count": len(policies),

        "insurers": [
            policy["insurer_name"]
            for policy in policies
        ],

        "coverage_comparison": coverage_data,

        "premium_comparison": premium_data,

        "adjustment_comparison": adjustment_data,

        "coverage_equivalence": equivalence_data,

        "premium_differences": premium_differences,

        "adjustment_summary": adjustment_summary,

        "disclaimer": (
            "Comparison is based on the extracted declaration "
            "information. It does not establish identical "
            "underwriting assumptions, policy exclusions, "
            "or overall insurance suitability."
        )
    }

    output_file = OUTPUT_DIR / "comparison_report.json"

    with open(
        output_file,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    return report


# --------------------------------------------------
# DISPLAY RESULTS
# --------------------------------------------------

def main():

    report = generate_comparison()

    print("\n" + "=" * 65)
    print("POLICYCOMPARE AI - COMPETITIVE ANALYSIS")
    print("=" * 65)

    print("\nTOTAL PREMIUM COMPARISON")

    for item in report["premium_comparison"]:

        print(
            f"{item['insurer_name']}: "
            f"${item['declared_total']:.2f}"
        )

    print("\nLOWEST LISTED PREMIUM")

    difference_data = report["premium_differences"]

    print(
        difference_data["lowest_premium_insurer"],
        f"- ${difference_data['lowest_premium']:.2f}"
    )

    print("\nPREMIUM DIFFERENCES")

    for item in difference_data["differences"]:

        print(
            f"{item['insurer_name']}: "
            f"${item['difference_from_lowest']:.2f} "
            f"above lowest "
            f"({item['percentage_above_lowest']}%)"
        )

    print("\nADJUSTMENT SUMMARY")

    for insurer, values in report["adjustment_summary"].items():

        print(f"\n{insurer}")

        for key, value in values.items():

            print(f"{key}: ${value:.2f}")

    print("\nCOVERAGE EQUIVALENCE")

    for coverage, result in report["coverage_equivalence"].items():

        print(
            f"{coverage}: "
            f"{'Equivalent' if result['equivalent'] else 'Different or incomplete'}"
        )

    print("\nComparison report saved:")
    print(
        OUTPUT_DIR / "comparison_report.json"
    )


if __name__ == "__main__":
    main()
