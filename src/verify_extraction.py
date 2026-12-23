
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "rule_extracted_data"

for file_path in DATA_DIR.glob("*.json"):

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    print("\n" + "=" * 65)
    print("INSURER:", data["insurer_name"])
    print("=" * 65)

    print("\nCOVERAGE DETAILS")

    coverage_sum = 0

    for coverage in data["coverages"]:

        premium = coverage["base_premium"]

        print(
            f"{coverage['coverage_name']} | "
            f"Limit: {coverage['limit']} | "
            f"Deductible: {coverage['deductible']} | "
            f"Premium: {premium}"
        )

        if premium is not None:
            coverage_sum += premium

    print("\nCoverage premium sum:", coverage_sum)
    print("Base coverage premium:", data["base_premium"])

    print("\nPREMIUM ADJUSTMENTS")

    for adjustment in data["premium_adjustments"]:

        print(
            f"{adjustment['adjustment_name']} | "
            f"{adjustment['adjustment_type']} | "
            f"{adjustment['amount']}"
        )

    print("\nDeclared total:", data["declared_total"])
    print("Calculated total:", data.get("calculated_total"))

    coverage_check = (
        abs(coverage_sum - data["base_premium"]) < 0.01
    )

    total_check = (
        data.get("calculated_total") is not None
        and abs(
            data["calculated_total"] - data["declared_total"]
        ) < 0.01
    )

    print("\nVALIDATION")
    print("Coverage sum matches base premium:", coverage_check)
    print("Total reconciliation matches:", total_check)
