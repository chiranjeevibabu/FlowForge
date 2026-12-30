from __future__ import annotations

from typing import Any, Dict, List

NODE_REGISTRY: Dict[str, Dict[str, Any]] = {
    "manual_trigger": {
        "type": "manual_trigger",
        "name": "Manual Trigger",
        "description": "Starts the workflow manually with an optional JSON payload.",
        "category": "trigger",
        "icon": "Play",
        "color": "#6366f1",
        "inputs": [],
        "outputs": ["default"],
        "default_config": {
            "sample_payload": {"event": "manual_test", "user": "developer", "amount": 150},
        },
        "config_fields": [
            {"name": "sample_payload", "label": "Default Input Payload (JSON)", "type": "json"},
        ],
    },
    "webhook_trigger": {
        "type": "webhook_trigger",
        "name": "Webhook Trigger",
        "description": "Starts the workflow when an authenticated HTTP webhook is received.",
        "category": "trigger",
        "icon": "Webhook",
        "color": "#8b5cf6",
        "inputs": [],
        "outputs": ["default"],
        "default_config": {
            "http_method": "POST",
            "verify_signature": False,
        },
        "config_fields": [
            {
                "name": "http_method",
                "label": "Allowed Method",
                "type": "select",
                "options": ["POST", "GET", "PUT"],
            },
            {"name": "verify_signature", "label": "Require HMAC Signature", "type": "boolean"},
        ],
    },
    "scheduled_trigger": {
        "type": "scheduled_trigger",
        "name": "Scheduled Trigger",
        "description": "Runs the workflow automatically on a recurring cron schedule.",
        "category": "trigger",
        "icon": "Clock",
        "color": "#0ea5e9",
        "inputs": [],
        "outputs": ["default"],
        "default_config": {
            "cron": "0 * * * *",
            "timezone": "UTC",
            "payload": {},
        },
        "config_fields": [
            {"name": "cron", "label": "Cron Expression", "type": "text", "placeholder": "*/15 * * * *", "required": True},
            {"name": "timezone", "label": "Timezone", "type": "text", "placeholder": "UTC"},
            {"name": "payload", "label": "Static Run Payload (JSON)", "type": "json"},
        ],
    },
    "if_else": {
        "type": "if_else",
        "name": "If / Else",
        "description": "Evaluates a condition and routes execution down the True or False branch.",
        "category": "logic",
        "icon": "GitBranch",
        "color": "#f59e0b",
        "inputs": ["default"],
        "outputs": ["true", "false"],
        "default_config": {
            "left": "{{input.amount}}",
            "operator": "gte",
            "right": "100",
        },
        "config_fields": [
            {"name": "left", "label": "Field / Value", "type": "text", "placeholder": "{{input.status}}", "required": True},
            {
                "name": "operator",
                "label": "Operator",
                "type": "select",
                "options": [
                    "equals",
                    "not_equals",
                    "contains",
                    "not_contains",
                    "gt",
                    "gte",
                    "lt",
                    "lte",
                    "exists",
                    "is_empty",
                    "regex_match",
                ],
            },
            {"name": "right", "label": "Compare Value", "type": "text", "placeholder": "active"},
        ],
    },
    "switch": {
        "type": "switch",
        "name": "Switch",
        "description": "Routes execution to the first matching rule branch or the default output.",
        "category": "logic",
        "icon": "Route",
        "color": "#f97316",
        "inputs": ["default"],
        "outputs": ["case_0", "case_1", "default"],
        "default_config": {
            "field": "{{input.event}}",
            "cases": [
                {"handle": "case_0", "label": "Created", "operator": "equals", "value": "created"},
                {"handle": "case_1", "label": "Failed", "operator": "equals", "value": "failed"},
            ],
        },
        "config_fields": [
            {"name": "field", "label": "Field Expression", "type": "text", "placeholder": "{{input.type}}", "required": True},
            {"name": "cases", "label": "Routing Cases", "type": "cases"},
        ],
    },
    "merge": {
        "type": "merge",
        "name": "Merge",
        "description": "Combines outputs from multiple upstream branches into a single payload.",
        "category": "logic",
        "icon": "GitMerge",
        "color": "#eab308",
        "inputs": ["default"],
        "outputs": ["default"],
        "default_config": {
            "mode": "combine_objects",
        },
        "config_fields": [
            {
                "name": "mode",
                "label": "Merge Mode",
                "type": "select",
                "options": ["combine_objects", "append", "first_available"],
            },
        ],
    },
    "http_request": {
        "type": "http_request",
        "name": "HTTP Request",
        "description": "Calls an external REST API with SSRF protection and credential injection.",
        "category": "action",
        "icon": "Globe",
        "color": "#10b981",
        "inputs": ["default"],
        "outputs": ["default"],
        "default_config": {
            "method": "GET",
            "url": "https://jsonplaceholder.typicode.com/todos/1",
            "headers": {},
            "query_params": {},
            "body": None,
            "credential_id": "",
            "timeout_seconds": 15,
        },
        "config_fields": [
            {"name": "method", "label": "Method", "type": "select", "options": ["GET", "POST", "PUT", "PATCH", "DELETE"]},
            {"name": "url", "label": "URL", "type": "text", "placeholder": "https://api.example.com/v1/resource", "required": True},
            {"name": "credential_id", "label": "Credential", "type": "credential"},
            {"name": "headers", "label": "Headers (JSON)", "type": "json"},
            {"name": "query_params", "label": "Query Params (JSON)", "type": "json"},
            {"name": "body", "label": "Request Body (JSON)", "type": "json"},
            {"name": "timeout_seconds", "label": "Timeout (seconds)", "type": "number"},
        ],
    },
    "email": {
        "type": "email",
        "name": "Email",
        "description": "Sends an email via SMTP using a workspace SMTP credential or server config.",
        "category": "action",
        "icon": "Mail",
        "color": "#06b6d4",
        "inputs": ["default"],
        "outputs": ["default"],
        "default_config": {
            "to": "",
            "subject": "FlowForge Alert",
            "body": "Workflow executed successfully.",
            "credential_id": "",
        },
        "config_fields": [
            {"name": "to", "label": "Recipient Email", "type": "text", "placeholder": "team@company.com", "required": True},
            {"name": "subject", "label": "Subject", "type": "text", "required": True},
            {"name": "body", "label": "Body", "type": "textarea", "required": True},
            {"name": "credential_id", "label": "SMTP Credential", "type": "credential"},
        ],
    },
    "notification": {
        "type": "notification",
        "name": "Notification",
        "description": "Creates a real-time in-app workspace notification persisted in PostgreSQL.",
        "category": "action",
        "icon": "Bell",
        "color": "#14b8a6",
        "inputs": ["default"],
        "outputs": ["default"],
        "default_config": {
            "title": "Workflow Notification",
            "message": "Processed event {{input.event}}.",
            "severity": "info",
        },
        "config_fields": [
            {"name": "title", "label": "Title", "type": "text", "required": True},
            {"name": "message", "label": "Message", "type": "textarea", "required": True},
            {"name": "severity", "label": "Severity", "type": "select", "options": ["info", "success", "warning", "error"]},
        ],
    },
    "delay": {
        "type": "delay",
        "name": "Delay",
        "description": "Pauses workflow execution for a controlled number of seconds (max 60s).",
        "category": "action",
        "icon": "Timer",
        "color": "#64748b",
        "inputs": ["default"],
        "outputs": ["default"],
        "default_config": {
            "seconds": 2,
        },
        "config_fields": [
            {"name": "seconds", "label": "Delay (seconds, 0-60)", "type": "number", "required": True},
        ],
    },
    "set_variable": {
        "type": "set_variable",
        "name": "Set Variable",
        "description": "Assigns one or more named variables into the execution context.",
        "category": "transform",
        "icon": "Variable",
        "color": "#ec4899",
        "inputs": ["default"],
        "outputs": ["default"],
        "default_config": {
            "variables": [
                {"key": "status_label", "value": "processed"},
            ],
        },
        "config_fields": [
            {"name": "variables", "label": "Variables", "type": "kv_list"},
        ],
    },
    "transform_data": {
        "type": "transform_data",
        "name": "Transform Data",
        "description": "Applies safe, declarative data transformations to incoming payloads.",
        "category": "transform",
        "icon": "Wand2",
        "color": "#d946ef",
        "inputs": ["default"],
        "outputs": ["default"],
        "default_config": {
            "source_field": "",
            "operations": [
                {"op": "trim", "field": ""},
                {"op": "uppercase", "field": ""},
            ],
            "output_key": "transformed",
        },
        "config_fields": [
            {"name": "source_field", "label": "Source Path (optional)", "type": "text", "placeholder": "e.g. input.user"},
            {"name": "output_key", "label": "Output Key", "type": "text", "placeholder": "transformed"},
            {"name": "operations", "label": "Operations", "type": "operations"},
        ],
    },
}

TRIGGER_NODE_TYPES = {"manual_trigger", "webhook_trigger", "scheduled_trigger"}


def get_node_metadata_list() -> List[Dict[str, Any]]:
    return list(NODE_REGISTRY.values())
