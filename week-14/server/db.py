"""Notebook storage: the part that decides whether you can scale out.

MemoryStore lives in one process. DynamoStore is shared by every instance.
make_store() picks one from the environment: NOTES_TABLE set -> DynamoDB.
"""

import os
import time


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
        if os.environ.get("AWS_ENDPOINT_URL"):  # dynamodb local in compose: make the table ourselves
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


Store = MemoryStore | DynamoStore


def make_store() -> Store:
    """DynamoDB when NOTES_TABLE is set (compose with dynamodb local, lambda), memory otherwise."""
    table = os.environ.get("NOTES_TABLE")
    return DynamoStore(table) if table else MemoryStore()
