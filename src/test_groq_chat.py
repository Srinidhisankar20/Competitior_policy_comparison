
import requests
import getpass

# Enter your NEW Groq API key when prompted
GROQ_API_KEY = getpass.getpass("Enter Groq API key: ").strip()

MODEL = "openai/gpt-oss-120b"

url = "https://api.groq.com/openai/v1/chat/completions"

headers = {
    "Authorization": f"Bearer {GROQ_API_KEY}",
    "Content-Type": "application/json"
}

payload = {
    "model": MODEL,
    "messages": [
        {"role": "user", "content": "Reply only with OK"}
    ],
    "max_tokens": 100
}

try:
    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=60
    )

    print("\nHTTP STATUS:", response.status_code)
    print("RESPONSE:", response.text[:2000])

    if response.status_code == 200:
        print("\nSUCCESS! Groq API is working.")
    else:
        print("\nAPI request failed.")

except requests.exceptions.RequestException as error:
    print("Connection error:", error)
