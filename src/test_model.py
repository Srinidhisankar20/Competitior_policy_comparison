
import os
import requests

key = os.environ.get("GROQ_API_KEY", "").strip()

response = requests.get(
    "https://api.groq.com/openai/v1/models",
    headers={"Authorization": f"Bearer {key}"},
    timeout=30
)

print("Status:", response.status_code)

if response.status_code == 200:
    models = response.json().get("data", [])

    print("\nAvailable text-generation models:")

    for model in models:
        if "text" in model.get("input_modalities", []):
            if "text" in model.get("output_modalities", []):
                print(model["id"])
else:
    print(response.text)
