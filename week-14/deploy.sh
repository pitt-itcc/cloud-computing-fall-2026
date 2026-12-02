#!/usr/bin/env bash
# Build, push, and deploy the MCP server to Lambda.
#   ./deploy.sh            first deploy (tag v1)
#   ./deploy.sh v2         redeploy with a new tag after changing server.py
#   ./deploy.sh destroy    tear it all down
set -euo pipefail
cd "$(dirname "$0")"

TAG="${1:-v1}"
REGION="${AWS_REGION:-us-east-1}"

if [[ "$TAG" == "destroy" ]]; then
  terraform -chdir=terraform destroy -auto-approve
  exit 0
fi

terraform -chdir=terraform init -input=false >/dev/null

# 1. The repo has to exist before we can push to it.
terraform -chdir=terraform apply -auto-approve -target=aws_ecr_repository.mcp
ECR_URL="$(terraform -chdir=terraform output -raw ecr_url)"

# 2. Build for Lambda's CPU. --provenance=false keeps a single-image manifest Lambda accepts.
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${ECR_URL%%/*}"
docker buildx build --platform linux/amd64 --provenance=false -t "$ECR_URL:$TAG" --push server

# 3. Everything else.
terraform -chdir=terraform apply -auto-approve -var "image_tag=$TAG"
echo
echo "MCP endpoint: $(terraform -chdir=terraform output -raw mcp_url)"
