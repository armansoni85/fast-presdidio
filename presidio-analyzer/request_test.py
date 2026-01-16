import requests
import json

# API endpoint
url = "http://10.158.9.101:3000/analyze"

# Headers
headers = {
    "Content-Type": "application/json"
}

# Payload with test text - properly formatted with escaped apostrophes
payload = {
    "text": (
        "US Social Security Numbers 321-02-3456 Deficiency of Cell-Mediated Immunity Gina, Lucas DOB: 07/22/1946"
    ),
    "language": "en",
    "entities": ["HIPAA_HITECH_LOW_THRESHOLD"]
}

try:
    # Send POST request
    response = requests.post(
        url,
        headers=headers,
        data=json.dumps(payload)  # Properly formats JSON and escapes special characters
    )

    # Print results
    print(f"Status Code: {response.status_code}")
    print("Response Body:")
    print(json.dumps(response.json(), indent=2) if response.text else "Empty response")

except requests.exceptions.RequestException as e:
    print(f"Request failed: {e}")
except json.JSONDecodeError:
    print(f"Invalid JSON response: {response.text}")
