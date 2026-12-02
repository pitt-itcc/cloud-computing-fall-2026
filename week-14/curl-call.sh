#!/usr/bin/env bash
# raw mcp over http with curl. no handshake, no session: every request stands alone,
# so it works against any instance (local, behind traefik, on lambda).
#
#   ./curl-call.sh list [url]           # tools/list: what can this server do?
#   ./curl-call.sh call [week] [url]    # tools/call get_week (default week 14)
#
#   ./curl-call.sh list
#   ./curl-call.sh call 5
#   ./curl-call.sh call 5 https://xyz.lambda-url.us-east-1.on.aws/mcp

usage() {
  sed -n '5,6p' "$0" | sed 's/^# *//'
  exit 1
}

# post one json-rpc message. $1 = method, $2 = tool name (or empty), $3 = params json
mcp_post() {
  local method="$1" name="$2" params="$3"
  local headers=(
    -H 'Content-Type: application/json'
    -H 'Accept: application/json, text/event-stream'
    -H 'MCP-Protocol-Version: 2026-07-28'
    -H "Mcp-Method: $method"
  )
  # mcp-name only applies to calls that target a named tool/prompt/resource
  [[ -n "$name" ]] && headers+=(-H "Mcp-Name: $name")

  curl -sS -i --max-time 10 "$URL" "${headers[@]}" -d @- <<EOF
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "$method",
  "params": {
    $params
    "_meta": {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientCapabilities": {}
    }
  }
}
EOF
  echo
}

case "${1:-}" in
  list)
    URL="${2:-http://localhost:8080/mcp}"
    mcp_post "tools/list" "" ""
    ;;
  call)
    WEEK="${2:-14}"
    URL="${3:-http://localhost:8080/mcp}"
    [[ "$WEEK" =~ ^[0-9]+$ ]] || { echo "week must be a number, got '$WEEK'"; usage; }
    mcp_post "tools/call" "get_week" "\"name\": \"get_week\", \"arguments\": { \"week\": $WEEK },"
    ;;
  *)
    usage
    ;;
esac
