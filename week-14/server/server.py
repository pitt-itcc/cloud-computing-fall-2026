"""Intro to Cloud Computing week 14 demo: one MCP server, two transports.

Block A:  python server.py                 -> stdio (the client launches us as a subprocess)
Block B:  python server.py --http          -> Streamable HTTP on :8080/mcp (what runs on Lambda)

Shows all three server features:
  tools      functions the model decides to call
  resources  read-only context the app/user attaches
  prompts    templates the user picks (often a slash command)

And the stateless lesson: notebooks are addressed by a handle the tool hands
back, and live in DynamoDB when NOTES_TABLE is set, in this process's memory
otherwise. In-memory works fine locally and breaks behind a load balancer.
"""

import json
import os
import socket
import sys
import time
import uuid
from typing import Any
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

STARTED_AT = time.time()
INSTANCE_ID = uuid.uuid4().hex[:8]  # new value per process = per Lambda execution environment
SCHEDULE = json.loads((Path(__file__).parent / "schedule.json").read_text())

mcp = MCPServer(
    name="itcc-course",
    title="Intro to Cloud Computing Course Assistant",
    instructions="Answers questions about the Intro to Cloud Computing Fall 2026 schedule and keeps study notes.",
    version="1.0.0",
)


# ---------- storage: the part that decides whether you can scale out ----------

class MemoryStore:
    """Lives in this process. Fine for stdio. Wrong behind a load balancer."""

    def __init__(self) -> None:
        self.notebooks: dict[str, list[str]] = {}

    def create(self, nid: str) -> None:
        self.notebooks[nid] = []

    def append(self, nid: str, text: str) -> list[str] | None:
        if nid not in self.notebooks:
            return None
        self.notebooks[nid].append(text)
        return self.notebooks[nid]

    def get(self, nid: str) -> list[str] | None:
        return self.notebooks.get(nid)


class DynamoStore:
    """Shared by every instance. Partition key: notebook_id (S)."""

    def __init__(self, table: str) -> None:
        import boto3  # only needed in the hosted version

        self.table = boto3.resource("dynamodb").Table(table)
        if os.environ.get("AWS_ENDPOINT_URL"):  # DynamoDB Local in compose: make the table ourselves
            self._create_local_table(boto3.client("dynamodb"), table)

    @staticmethod
    def _create_local_table(client, table: str) -> None:
        try:
            client.create_table(
                TableName=table,
                KeySchema=[{"AttributeName": "notebook_id", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": "notebook_id", "AttributeType": "S"}],
                BillingMode="PAY_PER_REQUEST",
            )
        except client.exceptions.ResourceInUseException:
            pass  # the other replica got there first

    def create(self, nid: str) -> None:
        self.table.put_item(Item={"notebook_id": nid, "notes": [], "ttl": int(time.time()) + 86400})

    def append(self, nid: str, text: str) -> list[str] | None:
        try:
            out = self.table.update_item(
                Key={"notebook_id": nid},
                UpdateExpression="SET notes = list_append(notes, :n)",
                ConditionExpression="attribute_exists(notebook_id)",
                ExpressionAttributeValues={":n": [text]},
                ReturnValues="ALL_NEW",
            )
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            return None
        return out["Attributes"]["notes"]

    def get(self, nid: str) -> list[str] | None:
        item = self.table.get_item(Key={"notebook_id": nid}).get("Item")
        return item["notes"] if item else None


STORE: MemoryStore | DynamoStore = DynamoStore(os.environ["NOTES_TABLE"]) if os.environ.get("NOTES_TABLE") else MemoryStore()


# ---------- tools: the model decides when to call these ----------

@mcp.tool()
def get_week(week: int) -> dict[str, Any]:
    """Get the date, topics, and assignments for one week (1-15) of Intro to Cloud Computing Fall 2026."""
    for w in SCHEDULE["weeks"]:
        if w["week"] == week:
            return w
    raise ToolError(f"No week {week}. The semester runs weeks 1-15.")


@mcp.tool()
def search_schedule(query: str) -> list[dict]:
    """Find which weeks cover a topic, e.g. 'lambda', 'oauth', 'kubernetes'."""
    q = query.lower()
    return [w for w in SCHEDULE["weeks"] if q in json.dumps(w).lower()]


@mcp.tool()
def create_notebook() -> dict[str, Any]:
    """Start a study notebook. Returns a notebook_id; pass it to add_note and read_notebook."""
    nid = "nb_" + uuid.uuid4().hex[:10]
    STORE.create(nid)
    return {"notebook_id": nid, "served_by": INSTANCE_ID}


@mcp.tool()
def add_note(notebook_id: str, text: str) -> dict[str, Any]:
    """Append a note to a notebook created with create_notebook."""
    notes = STORE.append(notebook_id, text)
    if notes is None:
        raise ToolError(f"Unknown notebook {notebook_id} on instance {INSTANCE_ID}.")
    return {"notebook_id": notebook_id, "count": len(notes), "served_by": INSTANCE_ID}


@mcp.tool()
def read_notebook(notebook_id: str) -> dict[str, Any]:
    """Read every note in a notebook."""
    notes = STORE.get(notebook_id)
    if notes is None:
        raise ToolError(f"Unknown notebook {notebook_id} on instance {INSTANCE_ID}.")
    return {"notebook_id": notebook_id, "notes": notes, "served_by": INSTANCE_ID}


@mcp.tool()
def whoami() -> dict[str, Any]:
    """Report which server instance handled this request (for the load-balancing demo)."""
    return {
        "instance_id": INSTANCE_ID,
        "host": socket.gethostname(),
        "lambda_log_stream": os.environ.get("AWS_LAMBDA_LOG_STREAM_NAME"),
        "uptime_seconds": round(time.time() - STARTED_AT, 1),
        "storage": type(STORE).__name__,
    }


# ---------- resources: read-only context, addressed by URI ----------

@mcp.resource("course://syllabus/schedule", mime_type="application/json")
def schedule_resource() -> str:
    """The full Fall 2026 week-by-week schedule."""
    return json.dumps(SCHEDULE, indent=2)


@mcp.resource("course://weeks/{week}", mime_type="application/json")
def week_resource(week: str) -> str:
    """One week of the schedule, as a resource template."""
    return json.dumps(get_week(int(week)), indent=2)


# ---------- prompts: templates the user picks ----------

@mcp.prompt()
def explain_service(service: str, audience: str = "a junior CS student") -> str:
    """Explain an AWS service and when you would (and wouldn't) use it."""
    return (
        f"Explain AWS {service} to {audience}. Cover what problem it solves, one concrete "
        f"example from Intro to Cloud Computing, when NOT to use it, and what it costs to leave running. "
        f"Use search_schedule to find which week covered it."
    )


def http_app():
    """ASGI app for Streamable HTTP. stateless_http: no session, any instance can answer."""
    app = mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")

    # stamp every response with this instance's id so `curl -i` shows which replica answered,
    # behind any load balancer (traefik, alb) or on lambda
    async def with_served_by(scope, receive, send):
        async def send_with_header(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), (b"x-served-by", INSTANCE_ID.encode())]
            await send(message)

        await app(scope, receive, send_with_header)

    return with_served_by


if __name__ == "__main__":
    if "--http" in sys.argv:
        import uvicorn

        uvicorn.run(http_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
    else:
        mcp.run()  # stdio
