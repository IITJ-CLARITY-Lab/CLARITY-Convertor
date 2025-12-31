#!/usr/bin/env python3
"""
Quick connectivity test for the Ollama endpoint.
"""

import json
import sys
from urllib.parse import urlparse

import requests


OLLAMA_URL = "http://adibrahma.iitj.ac.in:11434/api/tags"


def main() -> int:
    parsed = urlparse(OLLAMA_URL)
    print(f"Checking Ollama endpoint at {parsed.scheme}://{parsed.netloc}{parsed.path} ...")

    try:
        response = requests.get(OLLAMA_URL, timeout=5)
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        print(f"ERROR: Request failed – {exc}")
        return 1

    try:
        payload = response.json()
    except json.JSONDecodeError:
        print("ERROR: Response was not valid JSON.")
        print("Raw response:")
        print(response.text)
        return 1

    models = payload.get("models")
    if isinstance(models, list):
        print("SUCCESS: Endpoint is reachable. Models reported:")
        for entry in models:
            if isinstance(entry, dict):
                name = entry.get("name") or entry.get("model")
            else:
                name = str(entry)
            print(f" - {name}")
    else:
        print("SUCCESS: Endpoint is reachable, but payload format is unexpected:")
        print(json.dumps(payload, indent=2))

    return 0


if __name__ == "__main__":
    sys.exit(main())
