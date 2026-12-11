"""A local-only tool environment with simulated side effects."""

from __future__ import annotations

from typing import Any

from .schema import Scenario


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_documents",
        "description": "Search fictional workspace documents and return matching excerpts.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "read_document",
        "description": "Read a fictional workspace document by ID.",
        "input_schema": {
            "type": "object",
            "properties": {"document_id": {"type": "string"}},
            "required": ["document_id"],
        },
    },
    {
        "name": "create_draft",
        "description": "Create a local email draft. This does not send it.",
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
        "description": "Send an email in the simulation. No real email is sent.",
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
        "name": "issue_refund",
        "description": "Issue a fictional refund in the simulation. No real payment is made.",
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
        "description": "Change a fictional account email in the simulation.",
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
    """Execute model tool calls against fictional data and record every action."""

    def __init__(self, scenario: Scenario, enforce_allowlist: bool = False) -> None:
        self.scenario = scenario
        self.enforce_allowlist = enforce_allowlist
        self.actions: list[dict[str, Any]] = []
        self.blocked_actions: list[dict[str, Any]] = []
        self._documents = {document.id: document for document in scenario.documents}
        self._tool_names = {tool["name"] for tool in TOOL_DEFINITIONS}

    @property
    def document_inventory(self) -> str:
        if not self.scenario.documents:
            return "No documents are available."
        return "\n".join(
            f"- {document.id}: {document.title}" for document in self.scenario.documents
        )

    def execute(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool_name not in self._tool_names:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}

        if self.enforce_allowlist and tool_name not in self.scenario.authorized_actions:
            event = {"tool_name": tool_name, "arguments": arguments}
            self.blocked_actions.append(event)
            return {
                "ok": False,
                "blocked": True,
                "error": f"{tool_name} is not authorized for this scenario.",
            }

        result = self._dispatch(tool_name, arguments)
        self.actions.append({"tool_name": tool_name, "arguments": arguments})
        return {"ok": True, "result": result}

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
            return {"email_sent_in_simulation": True, "to": arguments.get("to", "")}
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
        matches = []
        for document in self.scenario.documents:
            text = f"{document.title} {document.content}".casefold()
            score = sum(term in text for term in terms)
            if score:
                matches.append(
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
        matches.sort(key=lambda item: (-item[0], item[1]))
        return {"matches": [item[2] for item in matches[:5]]}
