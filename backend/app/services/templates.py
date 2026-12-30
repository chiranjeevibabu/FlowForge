from __future__ import annotations

from typing import Any, Dict, List

TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "tpl-webhook-http",
        "name": "Webhook to HTTP Request",
        "description": "Receive an incoming webhook payload, extract and normalize key fields, then forward it to an external REST API endpoint.",
        "category": "Integrations",
        "tags": ["webhook", "api", "automation"],
        "difficulty": "Beginner",
        "trigger_type": "webhook_trigger",
        "node_count": 4,
        "definition": {
            "nodes": [
                {
                    "id": "node_trigger",
                    "type": "flowNode",
                    "position": {"x": 80, "y": 200},
                    "data": {
                        "nodeType": "webhook_trigger",
                        "label": "Incoming Webhook",
                        "config": {"http_method": "POST", "verify_signature": False},
                    },
                },
                {
                    "id": "node_set_vars",
                    "type": "flowNode",
                    "position": {"x": 380, "y": 200},
                    "data": {
                        "nodeType": "set_variable",
                        "label": "Prepare Request",
                        "config": {
                            "variables": [
                                {"key": "source", "value": "flowforge-webhook"},
                                {"key": "event_type", "value": "{{input.event}}"},
                            ]
                        },
                    },
                },
                {
                    "id": "node_http",
                    "type": "flowNode",
                    "position": {"x": 680, "y": 200},
                    "data": {
                        "nodeType": "http_request",
                        "label": "POST to External API",
                        "config": {
                            "method": "POST",
                            "url": "https://jsonplaceholder.typicode.com/posts",
                            "headers": {"Content-Type": "application/json"},
                            "query_params": {},
                            "body": {
                                "title": "{{vars.event_type}}",
                                "source": "{{vars.source}}",
                                "payload": "{{input}}",
                            },
                            "credential_id": "",
                            "timeout_seconds": 15,
                        },
                    },
                },
                {
                    "id": "node_notify",
                    "type": "flowNode",
                    "position": {"x": 980, "y": 200},
                    "data": {
                        "nodeType": "notification",
                        "label": "Notify Workspace",
                        "config": {
                            "title": "Webhook Forwarded",
                            "message": "Forwarded event '{{vars.event_type}}' with HTTP {{prev.status_code}}.",
                            "severity": "success",
                        },
                    },
                },
            ],
            "edges": [
                {"id": "e1", "source": "node_trigger", "target": "node_set_vars", "sourceHandle": "default"},
                {"id": "e2", "source": "node_set_vars", "target": "node_http", "sourceHandle": "default"},
                {"id": "e3", "source": "node_http", "target": "node_notify", "sourceHandle": "default"},
            ],
            "viewport": {"x": 0, "y": 0, "zoom": 0.9},
        },
    },
    {
        "id": "tpl-scheduled-api",
        "name": "Scheduled API Fetch",
        "description": "Poll a public REST API every hour on a cron schedule, transform the returned fields, and record a status notification.",
        "category": "Monitoring",
        "tags": ["schedule", "cron", "http"],
        "difficulty": "Beginner",
        "trigger_type": "scheduled_trigger",
        "node_count": 4,
        "definition": {
            "nodes": [
                {
                    "id": "node_cron",
                    "type": "flowNode",
                    "position": {"x": 80, "y": 200},
                    "data": {
                        "nodeType": "scheduled_trigger",
                        "label": "Hourly Schedule",
                        "config": {"cron": "0 * * * *", "timezone": "UTC", "payload": {"run": "scheduled"}},
                    },
                },
                {
                    "id": "node_fetch",
                    "type": "flowNode",
                    "position": {"x": 380, "y": 200},
                    "data": {
                        "nodeType": "http_request",
                        "label": "Fetch Remote Data",
                        "config": {
                            "method": "GET",
                            "url": "https://jsonplaceholder.typicode.com/todos/1",
                            "headers": {},
                            "query_params": {},
                            "body": None,
                            "credential_id": "",
                            "timeout_seconds": 15,
                        },
                    },
                },
                {
                    "id": "node_transform",
                    "type": "flowNode",
                    "position": {"x": 680, "y": 200},
                    "data": {
                        "nodeType": "transform_data",
                        "label": "Normalize Response",
                        "config": {
                            "source_field": "prev.body",
                            "output_key": "item",
                            "operations": [
                                {"op": "pick", "fields": "id,title,completed"},
                                {"op": "uppercase", "field": "title"},
                            ],
                        },
                    },
                },
                {
                    "id": "node_notif",
                    "type": "flowNode",
                    "position": {"x": 980, "y": 200},
                    "data": {
                        "nodeType": "notification",
                        "label": "Log Sync Result",
                        "config": {
                            "title": "Scheduled Sync Complete",
                            "message": "Fetched and normalized record #{{prev.item.id}}: {{prev.item.title}}",
                            "severity": "info",
                        },
                    },
                },
            ],
            "edges": [
                {"id": "e1", "source": "node_cron", "target": "node_fetch", "sourceHandle": "default"},
                {"id": "e2", "source": "node_fetch", "target": "node_transform", "sourceHandle": "default"},
                {"id": "e3", "source": "node_transform", "target": "node_notif", "sourceHandle": "default"},
            ],
            "viewport": {"x": 0, "y": 0, "zoom": 0.9},
        },
    },
    {
        "id": "tpl-conditional-alert",
        "name": "Conditional Notification",
        "description": "Evaluate an incoming transaction or metric against a threshold using If/Else branching and send severity-appropriate notifications.",
        "category": "Alerting",
        "tags": ["branching", "if-else", "alerts"],
        "difficulty": "Intermediate",
        "trigger_type": "manual_trigger",
        "node_count": 5,
        "definition": {
            "nodes": [
                {
                    "id": "node_manual",
                    "type": "flowNode",
                    "position": {"x": 60, "y": 220},
                    "data": {
                        "nodeType": "manual_trigger",
                        "label": "Order Received",
                        "config": {
                            "sample_payload": {"order_id": "ORD-1042", "customer": "Acme Corp", "amount": 1250}
                        },
                    },
                },
                {
                    "id": "node_if",
                    "type": "flowNode",
                    "position": {"x": 360, "y": 220},
                    "data": {
                        "nodeType": "if_else",
                        "label": "High-Value Order?",
                        "config": {"left": "{{input.amount}}", "operator": "gte", "right": "500"},
                    },
                },
                {
                    "id": "node_high",
                    "type": "flowNode",
                    "position": {"x": 680, "y": 100},
                    "data": {
                        "nodeType": "notification",
                        "label": "Priority Alert",
                        "config": {
                            "title": "High-Value Order Alert",
                            "message": "Order {{input.order_id}} from {{input.customer}} totals ${{input.amount}}.",
                            "severity": "warning",
                        },
                    },
                },
                {
                    "id": "node_standard",
                    "type": "flowNode",
                    "position": {"x": 680, "y": 340},
                    "data": {
                        "nodeType": "notification",
                        "label": "Standard Receipt",
                        "config": {
                            "title": "Order Processed",
                            "message": "Standard order {{input.order_id}} (${{input.amount}}) recorded.",
                            "severity": "success",
                        },
                    },
                },
                {
                    "id": "node_merge",
                    "type": "flowNode",
                    "position": {"x": 1000, "y": 220},
                    "data": {
                        "nodeType": "merge",
                        "label": "Merge Outcome",
                        "config": {"mode": "first_available"},
                    },
                },
            ],
            "edges": [
                {"id": "e1", "source": "node_manual", "target": "node_if", "sourceHandle": "default"},
                {"id": "e2", "source": "node_if", "target": "node_high", "sourceHandle": "true", "label": "True"},
                {"id": "e3", "source": "node_if", "target": "node_standard", "sourceHandle": "false", "label": "False"},
                {"id": "e4", "source": "node_high", "target": "node_merge", "sourceHandle": "default"},
                {"id": "e5", "source": "node_standard", "target": "node_merge", "sourceHandle": "default"},
            ],
            "viewport": {"x": 0, "y": 0, "zoom": 0.9},
        },
    },
    {
        "id": "tpl-data-pipeline",
        "name": "Data Transformation Pipeline",
        "description": "Clean, reshape, enrich, and store structured payloads using Set Variable and Transform Data nodes without writing arbitrary code.",
        "category": "Data Ops",
        "tags": ["etl", "transform", "variables"],
        "difficulty": "Intermediate",
        "trigger_type": "manual_trigger",
        "node_count": 4,
        "definition": {
            "nodes": [
                {
                    "id": "node_start",
                    "type": "flowNode",
                    "position": {"x": 80, "y": 210},
                    "data": {
                        "nodeType": "manual_trigger",
                        "label": "Raw User Payload",
                        "config": {
                            "sample_payload": {
                                "name": "  ada lovelace  ",
                                "email": "ADA@EXAMPLE.COM",
                                "plan": "pro",
                                "internal_note": "drop_me",
                            }
                        },
                    },
                },
                {
                    "id": "node_clean",
                    "type": "flowNode",
                    "position": {"x": 380, "y": 210},
                    "data": {
                        "nodeType": "transform_data",
                        "label": "Sanitize & Normalize",
                        "config": {
                            "source_field": "input",
                            "output_key": "clean_user",
                            "operations": [
                                {"op": "omit", "fields": "internal_note"},
                                {"op": "trim", "field": "name"},
                                {"op": "lowercase", "field": "email"},
                                {"op": "uppercase", "field": "plan"},
                            ],
                        },
                    },
                },
                {
                    "id": "node_enrich",
                    "type": "flowNode",
                    "position": {"x": 680, "y": 210},
                    "data": {
                        "nodeType": "set_variable",
                        "label": "Tag Record",
                        "config": {
                            "variables": [
                                {"key": "normalized_name", "value": "{{prev.clean_user.name}}"},
                                {"key": "pipeline_stage", "value": "ready_for_crm"},
                            ]
                        },
                    },
                },
                {
                    "id": "node_done",
                    "type": "flowNode",
                    "position": {"x": 980, "y": 210},
                    "data": {
                        "nodeType": "notification",
                        "label": "Pipeline Summary",
                        "config": {
                            "title": "Data Pipeline Completed",
                            "message": "Normalized record for {{vars.normalized_name}} (stage: {{vars.pipeline_stage}}).",
                            "severity": "success",
                        },
                    },
                },
            ],
            "edges": [
                {"id": "e1", "source": "node_start", "target": "node_clean", "sourceHandle": "default"},
                {"id": "e2", "source": "node_clean", "target": "node_enrich", "sourceHandle": "default"},
                {"id": "e3", "source": "node_enrich", "target": "node_done", "sourceHandle": "default"},
            ],
            "viewport": {"x": 0, "y": 0, "zoom": 0.9},
        },
    },
    {
        "id": "tpl-switch-router",
        "name": "Multi-Branch Event Router",
        "description": "Route events dynamically across multiple branches using a Switch node based on event type.",
        "category": "Logic",
        "tags": ["switch", "routing", "events"],
        "difficulty": "Advanced",
        "trigger_type": "manual_trigger",
        "node_count": 5,
        "definition": {
            "nodes": [
                {
                    "id": "node_in",
                    "type": "flowNode",
                    "position": {"x": 60, "y": 240},
                    "data": {
                        "nodeType": "manual_trigger",
                        "label": "Event Intake",
                        "config": {"sample_payload": {"event": "failed", "service": "billing-api"}},
                    },
                },
                {
                    "id": "node_switch",
                    "type": "flowNode",
                    "position": {"x": 360, "y": 240},
                    "data": {
                        "nodeType": "switch",
                        "label": "Route by Event",
                        "config": {
                            "field": "{{input.event}}",
                            "cases": [
                                {"handle": "case_0", "label": "Created", "operator": "equals", "value": "created"},
                                {"handle": "case_1", "label": "Failed", "operator": "equals", "value": "failed"},
                            ],
                        },
                    },
                },
                {
                    "id": "node_created",
                    "type": "flowNode",
                    "position": {"x": 700, "y": 80},
                    "data": {
                        "nodeType": "notification",
                        "label": "Resource Created",
                        "config": {
                            "title": "New Resource Created",
                            "message": "Service {{input.service}} reported a 'created' event.",
                            "severity": "success",
                        },
                    },
                },
                {
                    "id": "node_failed",
                    "type": "flowNode",
                    "position": {"x": 700, "y": 240},
                    "data": {
                        "nodeType": "notification",
                        "label": "Incident Alert",
                        "config": {
                            "title": "Service Failure Detected",
                            "message": "Service {{input.service}} emitted a 'failed' event.",
                            "severity": "error",
                        },
                    },
                },
                {
                    "id": "node_default",
                    "type": "flowNode",
                    "position": {"x": 700, "y": 400},
                    "data": {
                        "nodeType": "notification",
                        "label": "General Event Log",
                        "config": {
                            "title": "Unhandled Event",
                            "message": "Received '{{input.event}}' from {{input.service}}.",
                            "severity": "info",
                        },
                    },
                },
            ],
            "edges": [
                {"id": "e1", "source": "node_in", "target": "node_switch", "sourceHandle": "default"},
                {"id": "e2", "source": "node_switch", "target": "node_created", "sourceHandle": "case_0", "label": "Created"},
                {"id": "e3", "source": "node_switch", "target": "node_failed", "sourceHandle": "case_1", "label": "Failed"},
                {"id": "e4", "source": "node_switch", "target": "node_default", "sourceHandle": "default", "label": "Default"},
            ],
            "viewport": {"x": 0, "y": 0, "zoom": 0.9},
        },
    },
]


def list_templates() -> List[Dict[str, Any]]:
    return TEMPLATES


def get_template_by_id(template_id: str) -> Dict[str, Any] | None:
    for tpl in TEMPLATES:
        if tpl["id"] == template_id:
            return tpl
    return None
