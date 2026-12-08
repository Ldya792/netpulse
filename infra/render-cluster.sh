#!/bin/bash
# Fills cluster.yaml.template with the real subnet IDs and role ARN from CloudFormation exports.
set -euo pipefail
cd "$(dirname "$0")"

get() { aws cloudformation list-exports --query "Exports[?Name=='$1'].Value" --output text; }

sed -e "s|__PRIVATE_SUBNET_1__|$(get netpulse-private-subnet-1)|" \
    -e "s|__PRIVATE_SUBNET_2__|$(get netpulse-private-subnet-2)|" \
    -e "s|__PUBLIC_SUBNET_1__|$(get netpulse-public-subnet-1)|" \
    -e "s|__PUBLIC_SUBNET_2__|$(get netpulse-public-subnet-2)|" \
    -e "s|__PROBE_ROLE_ARN__|$(get netpulse-probe-role-arn)|" \
    -e "s|__CODEBUILD_ROLE_ARN__|$(get netpulse-codebuild-role-arn)|" \
    cluster.yaml.template > cluster.yaml

if grep -q "__" cluster.yaml || grep -qE "id: *}|roleARN: *$|principalARN: *$" cluster.yaml; then
  echo "ERROR: some values are missing. Are netpulse-network, netpulse-probe-role and netpulse-cicd deployed?" >&2
  exit 1
fi
echo "Wrote infra/cluster.yaml"
