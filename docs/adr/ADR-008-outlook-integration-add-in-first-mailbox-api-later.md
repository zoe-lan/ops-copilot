# ADR-008: Outlook integration – add-in first, mailbox API later

**Status:** Accepted; prototype in [`outlook-addin/`](../../outlook-addin) and [`api/`](../../api) · **Deciders:** Fund Servicing Operations (product owner), Technology, Information Security, Compliance

## Context
Client enquiries arrive in a shared Outlook mailbox. In the MVP the analyst pastes each email into the Workbench and copies the approved reply back into Outlook. This is the main remaining friction, and pasting loses the email's identifiers, so follow-up emails cannot be linked to the case they belong to.

The constraints still apply: no business-system (fund servicing platform) APIs, no automated actions, a person approves and sends every reply, and client data stays inside approved systems. Mailbox access is a separate integration that needs its own security approval.

## Options considered

| Option | How email reaches the Copilot | How the reply returns | Access needed | Assessment |
|---|---|---|---|---|
| A. Copy and paste (MVP) | Analyst pastes into the Workbench | Analyst copies back | None | Zero integration risk; manual friction; no thread linking |
| **B. Outlook web add-in** | Analyst opens the email and clicks *Ops Copilot*; the add-in reads that one message | Approved text opens in Outlook's reply form; the analyst sends | `ReadItem` on the open message only | **Chosen next step.** Same data flow as pasting, minus the copying; carries message and thread IDs |
| C. Microsoft Graph on the shared mailbox | New-mail notifications; the service fetches each email and opens the case | Reply draft created in the mailbox's Drafts folder (`createReply`) | Application `Mail.Read`/`Mail.ReadWrite`, scoped to the one mailbox with Exchange RBAC for Applications; never `Mail.Send` | Later phase: pre-triaged queue and drafts waiting before the analyst opens the email; larger security review |
| D. Email-to-case in the ITSM or CRM | Email already becomes a ServiceNow or Salesforce case | Reply from the case tool | Integration with that tool | Preferred if the firm already routes enquiries there |
| E. Exchange Web Services (EWS) | – | – | – | Rejected: being retired in Exchange Online (phased disablement from 1 Oct 2026, shutdown 1 Apr 2027) |

## Decision
1. **Next phase: option B, an Outlook web add-in with the `ReadItem` permission.** It reads the subject, body, `internetMessageId` and `conversationId` of the open message, calls the Copilot service, and opens Outlook's reply form with the approved text (`displayReplyForm`). The add-in cannot read other mail, change messages or send.
2. **Later phase: option C**, once add-in adoption and acceptance rates justify wider access. The application never receives send permission: people send.
3. **Option D** replaces B and C wherever enquiries are already managed as cases in an ITSM or CRM tool.

## Design details
- **Data minimisation.** The sender address is shown in the pane but not sent to the service. The body is masked for personal data before any model call, as in the Workbench.
- **Linking.** `internetMessageId` makes analysis idempotent: the same email reopens its case instead of creating a duplicate. `conversationId` links follow-up emails to earlier cases in the thread. Both are stored on the case.
- **Controls unchanged.** Blocking compliance findings prevent approval. High-risk drafts wait for a second reviewer in the Review Queue before they can be inserted (maker-checker). Every step is written to the audit trail, including "inserted into Outlook reply".
- **Hosting.** The task pane and API share one HTTPS origin. Production: Azure App Service in an approved subscription, Microsoft Entra ID single sign-on for the analyst, central deployment of the add-in through the Microsoft 365 admin center, network restrictions to the corporate tenant.

## Consequences
- Removes copy and paste while keeping the risk profile of the MVP. Cases opened from Outlook carry the channel "Outlook add-in" and appear in the same queues and dashboards.
- The analyst still has to open each email; there is no pre-triaged queue until option C.
- With `ReadItem` only, the add-in cannot see the text that was finally sent. Capturing it for the accepted-as-is metric needs option C (Sent Items via Graph) or a compose-mode extension.
- The prototype has no user authentication and runs on `localhost` with synthetic data only.

## Rollout and measures
Proposed pilot: 5 analysts for 4 weeks, after the security review and data-protection impact assessment. Track the share of enquiries handled through the add-in, time to first draft, accepted-as-is rate and blocking findings per 100 drafts. Proceed to option C only if adoption exceeds 70% and accepted-as-is stays at or above the Workbench baseline.
