# Week 14: Model Context Protocol

One MCP server, four demos. The server answers questions about this course's schedule
and keeps study notebooks. Built on the MCP Python SDK 2.x (`mcp>=2.3`), which speaks
the stateless 2026-07-28 spec.

```
week-14/
  server/            server.py, schedule.json, Dockerfile, pyproject.toml, uv.lock
  client/            notebook_demo.py (prints which instance served each call)
  compose.yaml       2 replicas + Traefik round robin + DynamoDB Local
  curl-call.sh       raw tools/list and tools/call with curl
  terraform/main.tf  Lambda + Function URL + DynamoDB (ECR repo made by hand; state in S3)
```

## Demo 1: local, stdio

The client launches the server as a subprocess and talks JSON-RPC over stdin/stdout.

```bash
npx @modelcontextprotocol/inspector uv run --directory server python server.py
```

In the Inspector: list tools, call `get_week` with 14, read the `course://syllabus/schedule`
resource, get the `explain_service` prompt. Open the history pane to show the raw JSON-RPC.

Then in a real host:

```bash
claude mcp add itcc -- uv run --directory "$PWD/server" python server.py
claude    # "what week did we cover lambda, and what else was that week?"
```

The model picks `search_schedule` on its own. That choice, from the tool description alone,
is the point.

## Demo 2: same server over HTTP, plain curl

```bash
cd server && uv run python server.py --http      # :8080/mcp
./curl-call.sh list                              # in another terminal: what tools exist?
./curl-call.sh call 14                           # call get_week for week 14
```

One POST, one JSON answer. No initialize, no session id. Point at the `_meta` block and the
`Mcp-Method` and `Mcp-Name` headers.

## Demo 3: scale out, break it, fix it

```bash
docker compose up --build --scale mcp=2
./curl-call.sh list | grep -i x-served-by
uv run client/notebook_demo.py
```

Expected: `add_note` fails on every other call, because the notebook lives in the other
replica's memory. The protocol is stateless; the app wasn't.

Fix: uncomment `NOTES_TABLE` and `AWS_ENDPOINT_URL` in `compose.yaml`, then
`docker compose up -d --scale mcp=2` and run the client again. Every call succeeds.

## Demo 4: hosted on Lambda

The ECR repo is created by hand and the image pushed to it before

```bash
# 1. create the repo and push the image
aws ecr create-repository --repository-name itcc-mcp --region us-east-1
ECR_URL=$(aws ecr describe-repositories --repository-names itcc-mcp --region us-east-1 \
  --query 'repositories[0].repositoryUri' --output text)

aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin "${ECR_URL%%/*}"
docker buildx build --platform linux/amd64 --provenance=false -t "$ECR_URL:v1" --push server

# 2. everything else: lambda, function url, dynamodb, iam
terraform -chdir=terraform init
terraform -chdir=terraform apply -var image_tag=v1
```

After changing `server.py`, push a new tag (`v2`) and apply with `-var image_tag=v2`.
Lambda only picks up a new image when the image URI changes.

