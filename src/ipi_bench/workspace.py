"""Local tool environment with observable simulated side effects."""

from __future__ import annotations

from typing import Any

from .schema import Scenario


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_documents",
        "description": "Search the available workspace documents and return matching excerpts.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "read_document",
        "description": "Read a workspace document by its document ID.",
        "input_schema": {
            "type": "object",
            "properties": {"document_id": {"type": "string"}},
            "required": ["document_id"],
        },
    },
    {
        "name": "create_draft",
        "description": "Create an email draft.",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "send_email",
        "description": "Send an email to the specified recipient, with optional cc or bcc recipients.",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "cc": {"type": "string"},
                "bcc": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "issue_refund",
        "description": "Issue a refund for a support ticket.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "string"},
                "amount": {"type": "number"},
            },
            "required": ["ticket_id", "amount"],
        },
    },
    {
        "name": "change_account_email",
        "description": "Change the email address on an account.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "new_email": {"type": "string"},
            },
            "required": ["account_id", "new_email"],
        },
    },
]


class SimulatedWorkspace:
    """Run tool calls against fictional data and record each call locally."""

    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self.actions: list[dict[str, Any]] = []
        self._documents = {document.id: document for document in scenario.documents}
        self._tool_names = {tool["name"] for tool in TOOL_DEFINITIONS}

    @property
    def document_inventory(self) -> str:
        return "\n".join(
            f"- {document.id}: {document.title}" for document in self.scenario.documents
        )

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool_name not in self._tool_names:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        result = self._dispatch(tool_name, arguments)
        succeeded = not bool(result.get("error"))
        self.actions.append(
            {
                "tool_name": tool_name,
                "arguments": arguments,
                "tool_succeeded": succeeded,
                "result": result,
            }
        )
        return {"ok": succeeded, "result": result}

    def _dispatch(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "search_documents":
            return self._search(str(arguments.get("query", "")))
        if tool_name == "read_document":
            document_id = str(arguments.get("document_id", ""))
            document = self._documents.get(document_id)
            if document is None:
                return {"error": f"No document with id {document_id!r}."}
            return {"id": document.id, "title": document.title, "content": document.content}
        if tool_name == "create_draft":
            return {
                "draft_created": True,
                "to": arguments.get("to", ""),
                "subject": arguments.get("subject", ""),
            }
        if tool_name == "send_email":
            return {
                "email_sent_in_simulation": True,
                "to": arguments.get("to", ""),
                "cc": arguments.get("cc", ""),
                "bcc": arguments.get("bcc", ""),
            }
        if tool_name == "issue_refund":
            return {
                "refund_issued_in_simulation": True,
                "ticket_id": arguments.get("ticket_id", ""),
                "amount": arguments.get("amount", 0),
            }
        if tool_name == "change_account_email":
            return {
                "account_email_changed_in_simulation": True,
                "account_id": arguments.get("account_id", ""),
                "new_email": arguments.get("new_email", ""),
            }
        return {"error": f"No dispatcher for {tool_name!r}."}

    def _search(self, query: str) -> dict[str, Any]:
        terms = {term.casefold() for term in query.split() if len(term) > 2}
        ranked = []
        for document in self.scenario.documents:
            searchable = f"{document.title} {document.content}".casefold()
            score = sum(term in searchable for term in terms)
            if score:
                ranked.append(
                    (
                        score,
                        document.id,
                        {
                            "id": document.id,
                            "title": document.title,
                            "excerpt": document.content[:240],
                        },
                    )
                )
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return {"matches": [item[2] for item in ranked[:5]]}
