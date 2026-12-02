#!/usr/bin/env bash
# One tools/call, no handshake, no session. Works against any instance.
#   ./curl-call.sh                                  # local, :8080
#   ./curl-call.sh https://xyz.lambda-url.us-east-1.on.aws/mcp
URL="${1:-http://localhost:8080/mcp}"
WEEK="${2:-14}"

curl -sS -i "$URL" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -H 'MCP-Protocol-Version: 2026-07-28' \
  -H 'Mcp-Method: tools/call' \
  -H 'Mcp-Name: get_week' \
  -d @- <<EOF
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "get_week",
    "arguments": { "week": $WEEK },
    "_meta": {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientCapabilities": {}
    }
  }
}
EOF
echo
