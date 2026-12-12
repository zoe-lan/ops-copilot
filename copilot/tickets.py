"""IT incident payloads in ServiceNow 'incident' table format.

The demo stores the payload locally; in production the same JSON is POSTed to the
ServiceNow Table API (POST /api/now/table/incident) by an integration user, or created via
Jira Service Management if that is the firm's ITSM tool. Personal data is minimised: the
ticket references the Copilot case number rather than copying account details (KB-OPS-02 §5).
"""
from __future__ import annotations

from datetime import datetime

# ITIL priority matrix: impact (1 high – 3 low) x urgency (1 high – 3 low)
PRIORITY = {(1, 1): "P1", (1, 2): "P2", (2, 1): "P2", (1, 3): "P3", (2, 2): "P3", (3, 1): "P3",
            (2, 3): "P4", (3, 2): "P4", (3, 3): "P4"}

SUBCATEGORY = {"SI1": "Investor portal", "SI2": "Electronic dealing / file transfer",
               "SI3": "Data & batch", "SI4": "Service status"}
CI = {"SI-01": "Investor Portal – Authentication", "SI-02": "Investor Portal – Authentication",
      "SI-03": "Investor Portal – Web", "SI-05": "SWIFT / Calastone Gateway",
      "SI-06": "Distributor SFTP", "SI-07": "Distributor SFTP", "SI-09": "Reporting Engine",
      "SI-10": "Overnight Batch", "SI-11": "Notification Service"}
URGENT_WORDS = ("urgent", "cut-off", "cutoff", "all our", "all orders", "everyone", "cannot place",
                "can't place", "down")


def assess(l3: str, requester: str, message: str) -> tuple[int, int]:
    """Impact/urgency heuristics, editable by IT. Distributor dealing links = high impact."""
    msg = message.lower()
    impact = 1 if l3 in ("SI-05", "SI-06", "SI-07") or ("all" in msg and requester == "DIST") else (
        2 if requester == "DIST" or l3 in ("SI-09", "SI-10") else 3)
    urgency = 1 if any(w in msg for w in URGENT_WORDS) else (2 if impact <= 2 else 3)
    return impact, urgency


def build_incident(case_id: int, l2: str, l3: str, l3_name: str, requester_label: str, channel: str,
                   masked_message: str, requester: str, seq: int) -> dict:
    impact, urgency = assess(l3, requester, masked_message)
    return {
        "number": f"INC{seq:07d}",
        "opened_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "short_description": f"[Ops Copilot] {l3_name}",
        "description": (f"Source: Operations Copilot case #{case_id}\nRequester type: {requester_label}\n"
                        f"Channel: {channel}\nScenario: {l3} – {l3_name}\n\n"
                        f"Client message (PII masked):\n{masked_message}"),
        "category": "Software",
        "subcategory": SUBCATEGORY.get(l2, "Fund servicing application"),
        "cmdb_ci": CI.get(l3, "Fund Servicing Platform"),
        "impact": impact,
        "urgency": urgency,
        "priority": PRIORITY[(impact, urgency)],
        "assignment_group": "IT Service Desk – Fund Servicing Applications",
        "contact_type": "Integration",
        "u_source_case": case_id,
        "state": "New",
    }


def build_security_incident(case_id: int, intent_label: str, requester_label: str, channel: str,
                            masked_message: str, seq: int) -> dict:
    """Fraud / unauthorised-transaction / privacy reports: always P1 to the security desk."""
    return {
        "number": f"INC{seq:07d}",
        "opened_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "short_description": f"[Ops Copilot] SECURITY – {intent_label} reported by client",
        "description": (f"Source: Operations Copilot case #{case_id}\nRequester type: {requester_label}\n"
                        f"Channel: {channel}\n\nClient message (PII masked):\n{masked_message}\n\n"
                        "Normal processing stopped. Consider account restriction per fraud runbook."),
        "category": "Security",
        "subcategory": "Fraud / privacy incident",
        "cmdb_ci": "Investor Account Security",
        "impact": 1,
        "urgency": 1,
        "priority": "P1",
        "assignment_group": "Information Security – Fraud & Data Protection",
        "contact_type": "Integration",
        "u_source_case": case_id,
        "state": "New",
    }
