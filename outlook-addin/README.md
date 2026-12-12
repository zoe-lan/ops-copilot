# Outlook add-in prototype

An Outlook web add-in that brings the Copilot into the analyst's inbox. Open a client email, click
**Ops Copilot**, and the task pane classifies the email, asks for the system facts it needs, drafts a
cited reply, runs the compliance checks and, after approval, opens Outlook's reply window with the text.
The analyst reads it and presses Send. Nothing is sent automatically.

![Outlook add-in prototype](../docs/img/addin.png)

Design and options: [ADR-008](../docs/adr/ADR-008-outlook-integration-add-in-first-mailbox-api-later.md).

## How it works

| Piece | File | Role |
|---|---|---|
| Manifest | `manifest.xml` | Registers the *Ops Copilot* button on read messages. Permission: `ReadItem` (the open message only) |
| Task pane | `web/taskpane.html`, `.js`, `.css` | Reads subject, body, `internetMessageId` and `conversationId` with Office.js; calls the API; opens the reply form |
| API | `../api/server.py` | FastAPI on the same HTTPS origin. Reuses `CopilotService`, so cases appear in the Workbench queues |
| Launcher | `../scripts/run_outlook_addin.py` | Serves pane and API on `https://localhost:3000` with a trusted development certificate |

| Endpoint | Purpose |
|---|---|
| `POST /api/analyse` | Open a case for the email (or reopen it, keyed on `internetMessageId`); link it to the thread |
| `POST /api/cases/{id}/draft` | Generate the draft or holding reply from the snapshot fields |
| `POST /api/cases/{id}/check` | Re-run the compliance checks on edited text |
| `POST /api/cases/{id}/approve` | Approve; high-risk cases wait for a second reviewer |
| `POST /api/cases/{id}/inserted` | Audit event: the reply was placed in Outlook |
| `GET /api/samples` | Synthetic emails for preview mode |

## Try it on your own computer (about 30 minutes)

Use a **personal Outlook.com account and the synthetic emails in [sample-emails.md](sample-emails.md)**.
The prototype has no authentication and must never be used with real client data or a work mailbox.

### Prerequisites
- The repository installed: `pip install -r requirements.txt` (Python 3.10–3.13).
- [Node.js LTS](https://nodejs.org) – only for Microsoft's certificate tool.
- A personal Outlook.com account and Chrome or Edge.

### 1. Create a trusted localhost certificate (once)
```bash
npx office-addin-dev-certs install --days 365
```
Accept the prompt and enter your computer password: the tool trusts a development certificate authority
and writes `localhost.crt` and `localhost.key` to `~/.office-addin-dev-certs`.

### 2. Start the add-in server
```bash
python scripts/run_outlook_addin.py
```
Open <https://localhost:3000/taskpane.html>. The page must load **without a certificate warning** and show
*Preview mode*. Pick a sample email and run the whole flow in the browser first.

### 3. Sideload the add-in in Outlook on the web
1. Go to <https://aka.ms/olksideload> and sign in with your Outlook.com account. The *Add-Ins for Outlook*
   dialog opens after a few seconds.
2. Select **My add-ins** → **Custom Addins** → **Add a custom add-in** → **Add from File**.
3. Choose `outlook-addin/manifest.xml` and accept the prompts.

### 4. Use it
1. Send yourself one of the [sample emails](sample-emails.md), then open it in Outlook on the web.
2. In the message toolbar select **Apps** (or **…** → **Apps**) → **Ops Copilot**.
3. Choose the requester type and select **Analyse email**.
4. For status questions, fill the system facts (or **Fill demo values**) and tick the identity check.
5. Select **Generate draft**, review the citations and compliance result, edit if needed.
6. Select **Approve and insert into reply**. Outlook's reply window opens with the text: read it and send it
   to yourself, or discard it.

Optional: run `streamlit run streamlit_app.py` at the same time. Cases from Outlook appear in the Review
Queue and Insights with the channel *Outlook add-in*. For the complaint sample (high risk), approve it as
*Priya Nair · Team Lead* in the Review Queue, then select **Check approval** in the pane.

### 5. Remove it
In <https://aka.ms/olksideload> → **My add-ins** → **Custom Addins**, remove *Ops Copilot*. Stop the server
with Ctrl+C. To remove the certificate: `npx office-addin-dev-certs uninstall`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| The pane is blank or shows an add-in error | The server is not running, or the certificate is not trusted. Open `https://localhost:3000/taskpane.html` in the same browser: it must load without a warning |
| "No development certificate found" | Run step 1 again |
| "Cannot reach the Copilot API" | The server stopped; start it again |
| The button is not visible | Reload Outlook; look under **…** → **Apps** on an open message (it appears on received messages, not on drafts) |
| Optional: check the manifest | `npx office-addin-manifest validate outlook-addin/manifest.xml` (uses Microsoft's online validation service) |

## Production path
Host the pane and API in an approved Azure subscription, add Microsoft Entra ID single sign-on, restrict
network access, and deploy the add-in centrally through the Microsoft 365 admin center after a security
review and a data-protection impact assessment. See ADR-008.
