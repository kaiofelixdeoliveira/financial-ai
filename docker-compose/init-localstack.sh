#!/bin/sh
# LocalStack ready-hook: creates the SQS queue from the SQS_QUEUE_NAME env var.
# Mounted into /etc/localstack/init/ready.d/ — runs automatically when LocalStack is ready.
set -e

QUEUE_NAME="${SQS_QUEUE_NAME:-financial-ai-queue}"
REGION="${AWS_DEFAULT_REGION:-us-east-1}"
ENDPOINT="${LOCALSTACK_ENDPOINT_URL:-http://localhost:4566}"

echo "[init-localstack] Creating SQS queue: ${QUEUE_NAME}"

if command -v awslocal > /dev/null 2>&1; then
    awslocal sqs create-queue --queue-name "${QUEUE_NAME}"
else
    AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID:-test}" \
    AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY:-test}" \
    aws --endpoint-url="${ENDPOINT}" \
        --region "${REGION}" \
        sqs create-queue \
        --queue-name "${QUEUE_NAME}"
fi

echo "[init-localstack] Queue created: ${QUEUE_NAME}"
