---
doc_id: KB-OPS-02
title: "Escalation & Routing Matrix"
doc_type: Standard
domain: ALL
version: "1.4"
effective_date: 2025-05-05
review_due: 2026-05-05
owner: Fund Servicing Operations – Quality & Training
approver: Head of Fund Servicing Operations
classification: Internal
---
# Escalation & Routing Matrix

## 1. Purpose

Defines which requests the Operations Copilot may draft, which must be routed to a human team, and the service levels that apply.

## 2. Capability Boundary Categories

- AI_KB – general policy or process question answerable from approved knowledge. AI drafts; the owning team reviews.
- AI_SNAPSHOT – case-specific status question. The analyst back-fills facts from the fund servicing platform; AI drafts using only those facts and approved knowledge; the owning team reviews.
- HUMAN_OPS – requires an action in the fund servicing platform (amend, cancel, allocate, re-issue, set up). Routed to the operations queue; AI drafts only a holding response.
- HUMAN_SPECIALIST – compliance-sensitive, advisory, commercial or approval-based matters (AML case specifics, tax advice, price corrections, in-specie, fee negotiations). Routed to the specialist team; no AI substantive draft.
- IT_INCIDENT – system fault. An ITSM incident is created and assigned to IT; AI drafts an acknowledgement quoting the incident number.

## 3. Routing Matrix by Team

| Team | Typical requests routed |
|---|---|
| Dealing Team | cancellations, amendments, duplicate orders, as-of trades, in-specie |
| Investor Services – Account Maintenance | bank detail changes, signatories, powers of attorney, estates |
| Onboarding & KYC Team | application processing exceptions |
| Compliance – AML/CFT | holds, rejections, screening results, sanctions matches, high-risk jurisdictions, DDQs |
| Cash Management Team | unallocated payments, returned payments |
| Reconciliation Team | position breaks, register mismatches |
| Distribution & Reporting Team | distribution option changes, duplicate statements, delivery preferences, custom reports |
| Fund Accounting – Pricing | suspected NAV errors |
| Tax Specialist Desk | tax residence and tax treatment questions |
| Relationship Management | trailer fee and rebate terms, commission disputes |
| Fund Setup & Static Data Team | dealing permissions, static data corrections |
| IT Service Desk – Fund Servicing Applications | portal, SWIFT/Calastone, SFTP, data and batch faults; new connectivity |

## 4. Service Levels

Acknowledge every request within 1 Business Day. Standard targets to resolution: Dealing and Cash Management 1 Business Day; Onboarding 2; Reconciliation and Fund Accounting 2; Investor Services and Distribution & Reporting 3; Fund Setup 3; Compliance, Tax and Relationship Management 5. High-risk cases (risk rating High) always require second-level review before sending.

## 5. IT Incident Ticket Standards

Each incident records: short description, detailed description (requester type, channel, what failed, when, any error text), category and subcategory, impact, urgency, derived priority (P1–P4, see KB-SVC-08 §5), assignment group "IT Service Desk – Fund Servicing Applications", the source case number, and the affected service (configuration item). Client personal data is minimised in the ticket – reference the case number instead of copying account details.
