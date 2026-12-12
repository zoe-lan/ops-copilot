"""Entity extraction – pre-fills the system-snapshot form from the client's message.

The analyst still verifies every value in the fund servicing platform; pre-filling only saves typing.
Runs on the ORIGINAL message locally (never sent to the LLM), so account numbers are available.
"""
from __future__ import annotations

import re

FUNDS = {
    "global equity": "Northwind Global Equity Fund",
    "asia pacific bond": "Northwind Asia Pacific Bond Fund",
    "bond fund": "Northwind Asia Pacific Bond Fund",
    "multi-asset income": "Northwind Global Multi-Asset Income Fund",
    "multi asset income": "Northwind Global Multi-Asset Income Fund",
    "income fund": "Northwind Global Multi-Asset Income Fund",
    "money market": "Northwind USD Money Market Fund",
    "sustainable asia equity": "Northwind Sustainable Asia Equity Fund",
    "asia equity": "Northwind Sustainable Asia Equity Fund",
}
CLASS_RE = re.compile(r"\b([AI])\s+(USD|SGD-H)\s+(Acc|MDis|QDis)\b", re.I)
ISIN_RE = re.compile(r"\b[A-Z]{2}[A-Z0-9]{9}\d\b")
ORDER_RE = re.compile(r"\b(?:S|R|SW)-\d{4,6}(?:-\d{3,4})?\b|\border\s+(?:no\.?|number|ref(?:erence)?)?\s*[:#]?\s*([A-Z]{1,3}-?\d{4,})\b", re.I)
PAY_RE = re.compile(r"\bPAY-\d{4,}\b", re.I)
ACCOUNT_RE = re.compile(r"\bNWA-\d{7}\b")
AMOUNT_RE = re.compile(r"\b(USD|SGD|EUR|US\$|S\$)\s?([\d,]+(?:\.\d{1,2})?)\b|\b([\d,]+(?:\.\d{1,2})?)\s?(USD|SGD|EUR)\b", re.I)
DATE_RE = re.compile(r"\b\d{1,2}\s(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s\d{4}\b|\b\d{4}-\d{2}-\d{2}\b", re.I)
CCY = {"US$": "USD", "S$": "SGD"}


def extract(text: str) -> dict:
    out: dict[str, str] = {}
    low = text.lower()
    fund = next((v for k, v in FUNDS.items() if k in low), None)
    m = CLASS_RE.search(text)
    if fund:
        out["fund_class"] = fund + (f" {m.group(1).upper()} {m.group(2).upper()} {m.group(3)}" if m else "")
    if (i := ISIN_RE.search(text)):
        out["isin"] = i.group(0)
    if (o := ORDER_RE.search(text)):
        out["order_ref"] = (o.group(1) or o.group(0)).upper()
    if (pm := PAY_RE.search(text)):
        out["payment_ref"] = pm.group(0).upper()
    if (a := ACCOUNT_RE.search(text)):
        out["account_ref"] = a.group(0)
    if (am := AMOUNT_RE.search(text)):
        ccy = (am.group(1) or am.group(4)).upper()
        ccy = CCY.get(ccy, ccy)
        val = am.group(2) or am.group(3)
        out["currency"], out["amount_value"] = ccy, val
        out["amount"] = f"{ccy} {val}"
    if (d := DATE_RE.search(text)):
        out["date"] = d.group(0)
    return out


def prefill(template_fields: list[dict], text: str) -> dict:
    """Map extracted entities onto a snapshot template's field keys."""
    ent = extract(text)
    keys = {f["key"] for f in template_fields}
    pre = {}
    for k in ("fund_class", "order_ref", "payment_ref", "account_ref", "currency"):
        if k in keys and k in ent:
            pre[k] = ent[k]
    if "amount" in keys and "amount" in ent:
        pre["amount"] = ent["amount_value"] if "currency" in keys else ent["amount"]
    if "payment_ref" in keys and "payment_ref" not in pre and "order_ref" in ent:
        pre["payment_ref"] = f"(order {ent['order_ref']})"
    if "nav_date" in keys and "date" in ent:
        pre["nav_date"] = ent["date"]
    return pre
