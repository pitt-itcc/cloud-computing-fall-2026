# Week 14: Model Context Protocol

One MCP server, four demos. The server answers questions about this course's schedule
and keeps study notebooks. Built on the MCP Python SDK 2.x (`mcp>=2.3`), which speaks
the stateless 2026-07-28 spec.

```
week-14/
  server/            server.py, schedule.json, Dockerfile, pyproject.toml, uv.lock
  client/            notebook_demo.py (prints which instance served each call)
  compose.yaml       2 replicas + Traefik round robin + DynamoDB Local
  curl-call.sh       a raw tools/call with curl
  deploy.sh          ECR + Lambda + Function URL + DynamoDB via Terraform
  terraform/main.tf
```

## Before class

```bash
cd server && uv sync && cd ..
docker compose pull && docker compose build      # don't depend on the room's Wi-Fi
npx -y @modelcontextprotocol/inspector --help    # caches the Inspector
./deploy.sh                                      # deploy to Lambda ahead of time, note the URL
```

Do a full dry run of `deploy.sh` once. It hasn't been run against a real account yet.

## Demo 1: local, stdio (Block A)

The client launches the server as a subprocess and talks JSON-RPC over stdin/stdout.

```bash
npx @modelcontextprotocol/inspector uv run --directory server python server.py
```

In the Inspector: list tools, call `get_week` with 14, read the `course://syllabus/schedule`
resource, get the `explain_service` prompt. Open the history pane to show the raw JSON-RPC.

Then in a real host:

```bash
claude mcp add cs1660 -- uv run --directory "$PWD/server" python server.py
claude    # "what week did we cover lambda, and what else was that week?"
```

The model picks `search_schedule` on its own. That choice, from the tool description alone,
is the point.

## Demo 2: same server over HTTP, plain curl

```bash
cd server && uv run python server.py --http      # :8080/mcp
./curl-call.sh                                   # in another terminal
```

One POST, one JSON answer. No initialize, no session id. Point at the `_meta` block and the
`Mcp-Method` and `Mcp-Name` headers.

## Demo 3: scale out, break it, fix it

```bash
docker compose up --build --scale mcp=2
./curl-call.sh | grep -i x-served-by; ./curl-call.sh | grep -i x-served-by   # two different replicas
uv run --with "mcp>=2.3,<3" client/notebook_demo.py
```

Expected: `add_note` fails on every other call, because the notebook lives in the other
replica's memory. The protocol is stateless; the app wasn't.

Fix: uncomment `NOTES_TABLE` and `AWS_ENDPOINT_URL` in `compose.yaml`, then
`docker compose up -d --scale mcp=2` and run the client again. Every call succeeds.

## Demo 4: hosted on Lambda

```bash
./deploy.sh
URL=$(terraform -chdir=terraform output -raw mcp_url)
./curl-call.sh "$URL"
uv run --with "mcp>=2.3,<3" client/notebook_demo.py "$URL"
claude mcp add --transport http cs1660-remote "$URL"
```

`whoami` shows the Lambda log stream; call it in a burst from two terminals to get a
second execution environment. Same image as Demo 3; the Lambda Web Adapter extension turns
each invoke into an HTTP request to :8080.

**After class:** `./deploy.sh destroy`. The Function URL is public (auth NONE).

## Gotchas

- `mcp.server.fastmcp` is gone in SDK 2.x; it's `from mcp.server.mcpserver import MCPServer`.
  Most tutorials online still use the 1.x import. Pin `mcp<2` if you need old code to run.
- Binding to `127.0.0.1` turns on DNS-rebinding protection (only localhost Host headers).
  The server binds `0.0.0.0` so Traefik and Lambda can reach it.
- Lambda needs a single-arch image: `--platform linux/amd64 --provenance=false`.
- New public Function URLs need both `lambda:InvokeFunctionUrl` and `lambda:InvokeFunction`
  (October 2025 change). `main.tf` has both.
