---
doc_id: KB-SVC-08
title: "Investor Portal & Electronic Dealing Support Guide"
doc_type: Support Guide
domain: SI
version: "1.9"
effective_date: 2025-03-10
review_due: 2025-09-10
owner: IT Service Desk – Fund Servicing Applications
approver: Head of Fund Servicing Technology
classification: Internal
---
# Investor Portal & Electronic Dealing Support Guide

## 1. Scope

First-line guidance for portal access, electronic dealing connectivity and file delivery, and how faults are logged with IT.

## 2. Portal Registration

To register, select "Register" on the portal login page and enter the account number, date of birth and the registration code from the welcome letter. The user then sets a password and two-factor authentication (authenticator app or SMS one-time password). A replacement registration code can be posted to the registered address.

## 3. Login, Lockout and Password Reset

Accounts lock after 5 consecutive failed login attempts. Users can reset their password via "Forgot password"; the reset link is valid for 30 minutes. If the reset email is not received, the link has expired repeatedly, or login fails with an error after correct credentials and OTP, this is treated as a fault and an IT incident is logged. Staff must never ask for or accept a user's password or one-time code.

## 4. Planned Maintenance

Planned maintenance takes place every Sunday between 00:00 and 06:00 SGT, when the portal may be unavailable. Additional maintenance is announced on the portal banner at least 5 Business Days in advance. Other dealing channels are not affected.

## 5. Incident Classification and Priority

Incidents are logged in the IT service management (ITSM) tool with category, impact and urgency; priority is derived from the matrix:
- P1 Critical – service down for all users, or dealing / cut-off at risk (high impact, high urgency)
- P2 High – major function degraded for multiple users or a distributor's dealing link down
- P3 Medium – single user or function affected, workaround available
- P4 Low – cosmetic or information request
Assignment group for all fund servicing application incidents: "IT Service Desk – Fund Servicing Applications".

## 6. Electronic Order Messaging (SWIFT and Calastone)

Distributors may deal via SWIFT (ISO 15022 MT502 order, MT509 status, MT515 confirmation; or ISO 20022 setr messages) or via the Calastone network. Rejections are returned with reason codes in the status message. Unexplained rejections, or orders not acknowledged, are logged as IT incidents (normally P2, or P1 near cut-off). New connectivity is a project-style setup handled by IT with the distributor and requires testing before go-live.

## 7. SFTP File Delivery

Distributor files are delivered to each distributor's SFTP folder by 08:00 SGT on T+1. Connection failures, permission errors and missing files are logged as IT incidents; IT will investigate and re-send files once the cause is fixed.

## 8. Data and Batch Issues

Reports or portal pages showing missing or incorrect data, overnight batch delays affecting contract notes or statements, duplicate notifications, and page errors or timeouts are logged as IT incidents with screenshots and examples where available. Operations must not speculate about the cause or the data impact in client replies.

## 9. Service Status Communications

For a known outage, client replies may state the affected service, the incident reference, the current status, any workaround and the time of the next update, as recorded in the ITSM incident. Do not give an estimated fix time unless IT has recorded one.
