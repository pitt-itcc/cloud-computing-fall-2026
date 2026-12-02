"""Create a notebook, add five notes, read it back. Prints which instance served each call.

    uv run client/notebook_demo.py http://localhost:8080/mcp

Behind a round-robin balancer with in-memory storage, some add_note calls fail:
the notebook lives on the other replica. With DynamoDB, every call succeeds.
"""

import asyncio
import sys

from mcp import Client


async def main(url: str) -> None:
    async with Client(url) as c:
        # what a real host does first: ask the server what it can do
        listed = await c.list_tools()
        print("tools/list:")
        for t in listed.tools:
            print(f"  - {t.name}: {t.description}")
        print()

        made = await c.call_tool("create_notebook", {})
        nid = made.structured_content["notebook_id"]
        print(f"create_notebook   -> {nid}  served_by={made.structured_content['served_by']}")

        for i in range(1, 6):
            r = await c.call_tool("add_note", {"notebook_id": nid, "text": f"note {i}"})
            if r.is_error:
                print(f"add_note {i}        -> FAILED  {r.content[0].text}")
            else:
                print(f"add_note {i}        -> ok      served_by={r.structured_content['served_by']}")

        r = await c.call_tool("read_notebook", {"notebook_id": nid})
        print("read_notebook     ->", r.content[0].text if r.is_error else r.structured_content["notes"])

        # await the call first, then read the result (await binds looser than attribute access)
        w = await c.call_tool("whoami", {})
        print("whoami            ->", w.structured_content)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080/mcp"))
