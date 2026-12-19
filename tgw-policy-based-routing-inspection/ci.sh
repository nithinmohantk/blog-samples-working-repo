#!/usr/bin/env bash
# Runs the tests and writes the comparison and the lint output to results/. No AWS account is used.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt
mkdir -p results
{ python3 --version; python3 -c "import boto3, botocore; print('boto3', boto3.__version__, 'botocore', botocore.__version__)"; } | tee results/versions.txt
python3 -m pytest -q -p no:cacheprovider | tee results/pytest.txt
python3 -m tgwpbr --json | tee results/comparison.txt
mv comparison.json results/comparison.json
