#!/usr/bin/env python3
"""Live check: ask a Bedrock model a drive-time question, with the tool wired in.

NOT part of the automated tests. It needs real credentials and costs a little:
  - AWS credentials with permission to call bedrock-runtime Converse on the chosen model
  - A Google Maps Platform key with the Routes API enabled, in GOOGLE_MAPS_API_KEY
    (or in AWS Secrets Manager: set DRIVE_TIMES_SECRET_ID)
  - pip install boto3

Usage:  python3 examples/live_bedrock.py "How long to drive from 500 Market St, San Francisco to 1 Infinite Loop, Cupertino?"
Set BEDROCK_MODEL_ID to a model that supports tool use through Converse.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from drive_times import DriveTimesTool  # noqa: E402
from drive_times import keys  # noqa: E402
from drive_times.adapters import bedrock  # noqa: E402


def main():
    model_id = os.environ.get("BEDROCK_MODEL_ID")
    secret_id = os.environ.get("DRIVE_TIMES_SECRET_ID")
    if not model_id or not (secret_id or os.environ.get(keys.KEY_ENV)):
        print("Skipped: set BEDROCK_MODEL_ID and either GOOGLE_MAPS_API_KEY or DRIVE_TIMES_SECRET_ID.")
        return 0
    import boto3  # imported here so the file can be read and skipped without the SDK

    api_key = keys.from_secrets_manager(secret_id) if secret_id else keys.from_env()
    client = boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "us-east-1"))
    question = " ".join(sys.argv[1:]) or "How long is the drive from 500 Market St, San Francisco, CA to 1 Infinite Loop, Cupertino, CA?"
    print(bedrock.run(DriveTimesTool(api_key=api_key), client, model_id, question))
    return 0


if __name__ == "__main__":
    sys.exit(main())
