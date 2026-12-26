# Assignment #16 — PPU WhatsApp FAQ Bot

A bilingual **student demo**, not an official service of Palestine Polytechnic University.
FastAPI + SQLite + Whoosh + both WhatsApp integrations.

- 16 FAQ topics in `faqs.csv` (Arabic and English).
- On startup the FAQ rows are stored in the `faqs` SQLite table; a Whoosh index is built from that table.
- The best indexed match retrieves its answer from SQLite.
- `POST /whatsapp-webhook` accepts Twilio form fields `Body` and `From` and returns valid XML TwiML using Twilio's `MessagingResponse`.
- The same URL accepts Meta Cloud API JSON, verifies signed payloads and sends replies via Meta Graph API.
- `GET /whatsapp-webhook` responds to Meta's verification challenge.
- `GET /` opens a web chat demo using the same FAQ engine. `GET /health` checks server startup.

> **Important:** the written assignment mentions Twilio Sandbox, while the architecture diagram and demo use Meta Cloud API. Both are implemented. A Meta-only demo may not satisfy a rubric that specifically requires a Twilio Sandbox phone test.

## 1. Run locally (Windows)

Install Python 3.12. Open a terminal in the extracted project folder:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app:app --reload
```

Open http://127.0.0.1:8000 and ask a sample question.
Swagger: http://127.0.0.1:8000/docs

On Mac/Linux, use `python3 -m venv .venv` then `.venv/bin/python` in place of `.venv\Scripts\python.exe`.

## 2. Push to GitHub / رفع المشروع

Create a repository at https://github.com/new named **ppu-whatsapp-bot**.
From the extracted project folder (not its parent), with Git installed:

```bash
git init
git add .
git commit -m "Assignment 16 PPU WhatsApp FAQ bot"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/ppu-whatsapp-bot.git
git push -u origin main
```

Replace YOUR_USERNAME. Create an empty repo if using these commands. Alternatively use GitHub's web **Add file → Upload files** and ensure app.py, requirements.txt, faqs.csv, faq.py and static/ are at repository root; include .gitignore and .env.example. Never push a real .env file or API token.

## 3. Deploy to Render / النشر

Open https://dashboard.render.com/ → **New + → Web Service**. Connect GitHub and choose the repository. Use:

| Field | Value |
|---|---|
| Name | ppu-whatsapp-bot (or available unique name) |
| Runtime | Python 3 |
| Plan | Free, if available |
| Build command | pip install -r requirements.txt |
| Start command | uvicorn app:app --host 0.0.0.0 --port $PORT |
| Health check path | /health |

Set PYTHON_VERSION to 3.12.10 if you want to match the Blueprint. The included render.yaml is an optional blueprint alternative.

After the deployment is live, copy your real service URL from Render, for example `https://your-service.onrender.com` (not an actual assigned URL).
Open the URL to test the web chat. Your WhatsApp callback URL is:
`https://YOUR-RENDER-SERVICE.onrender.com/whatsapp-webhook`

The free service may sleep; wake it by opening its URL before recording the demo. SQLite and Whoosh files are generated from CSV at each startup; no persistent disk is necessary for these fixed FAQs. Editing faqs.csv and redeploying updates the FAQ table.

Official Render guide: https://render.com/docs/deploy-fastapi

## 4. Meta WhatsApp Cloud API (demo from the diagram)

1. Sign in at https://developers.facebook.com/apps/ — choose Create App.
2. Set the app name **PPU FAQ Demo**, enter your own contact email, and select the use case **Connect with customers through WhatsApp**. Choose or create a business portfolio when the dashboard requests it. Do not claim official PPU affiliation.
3. From the dashboard open WhatsApp **API Setup** / **Getting Started**. Meta provides a test phone number for eligible demo setups. Add your personal WhatsApp number to the allowed recipients and verify it as directed.
4. Generate the test access token and copy the **Phone number ID** (numeric ID, not the displayed WhatsApp telephone number). Save the WhatsApp Business Account ID separately for subscription setup if needed.
5. Go to App Settings → Basic and open the **App Secret**. Keep it private.
6. Create a private verify token (distinct from the Meta access token). You can generate it with `python -c "import secrets; print(secrets.token_urlsafe(24))"`.
7. In Render → Environment, enter the following variables; save/redeploy:

| Variable | Value |
|---|---|
| META_VERIFY_TOKEN | Your private verify token from step 6 |
| META_ACCESS_TOKEN | Meta test access token |
| META_PHONE_NUMBER_ID | Test phone number ID |
| META_APP_SECRET | App secret |
| META_GRAPH_VERSION | v25.0 or the supported version shown in Meta API Setup |

8. In WhatsApp → Configuration (or the WhatsApp use case configuration), configure **Webhook Callback URL** using your deployed HTTPS URL plus `/whatsapp-webhook`, and **Verify token** using exactly the same value as META_VERIFY_TOKEN. Verify and save.
9. Under Webhook fields for the WhatsApp Business Account object, subscribe to **messages**. Ensure the app is subscribed to the correct WABA; if not already subscribed, use Graph API Explorer (or Meta's supported API client) with the appropriate authorized token and make **POST** to `/{WABA_ID}/subscribed_apps`. Expected response: `{"success":true}`. Never put your access token in a public URL or repository.
10. Use the test phone number displayed in API Setup. Send Meta's test/template message to your verified personal number if needed, open WhatsApp, then message the test number: **كيف أقدم طلب التحاق؟**. The bot should reply with the admission portal.

Temporary access tokens expire; obtain a new token and update Render if it expires. Real messaging is not tested until a verified recipient sends a message and receives a bot reply. The exact dashboard labels can vary. An app secret is required for secure incoming Meta POST requests; status events are ignored.

References:
- https://developers.facebook.com/docs/whatsapp/cloud-api/
- https://developers.facebook.com/docs/graph-api/changelog/versions
- Meta official API collection: https://www.postman.com/meta/whatsapp-business-platform/collection/wlk6lh4/whatsapp-cloud-api

## 5. Twilio Sandbox (written assignment requirement)

1. Open https://console.twilio.com/ and activate **Try out WhatsApp** (Sandbox).
2. Send the provided join code from your own WhatsApp account to the Sandbox number or scan its QR.
3. In the Sandbox inbound settings / Receive a message, select Custom webhook (or **When a message comes in**). Enter your Render URL plus `/whatsapp-webhook`, choose POST, and save.
4. Recommended: in Render Environment set TWILIO_AUTH_TOKEN to your Twilio account auth token, and TWILIO_WEBHOOK_URL to the exact full HTTPS webhook URL. If no token is set, the endpoint returns TwiML for demonstration without signature validation. Never share the auth token.
5. Send a question such as **What is the university contact number?** via your phone to the Sandbox. Verify the real WhatsApp message receives the PPU reply.

The webhook returns XML, not Meta Graph API JSON, for Twilio form-encoded requests. The two providers do not use the same phone number.

Official guide: https://help.twilio.com/articles/55716571409819-How-do-I-receive-WhatsApp-messages-while-testing

## 6. Test / اختبر المشروع

```bash
python -m pip install pytest==8.3.5
python -m pytest -q
```

Tests check SQLite table contents, Arabic and English matches, fallback, TwiML form request, Twilio signature validation, Meta challenge, signed Meta JSON events and duplicate/status handling. Meta delivery is mocked in tests: no real WhatsApp messages are sent.

Example questions:
- وين موقع الجامعة؟
- كيف أقدم طلب التحاق؟
- شو التخصصات المتوفرة؟
- كم الرسوم الجامعية؟
- هل في منح دراسية؟
- كيف أسجل المواد؟
- كيف أدخل الإيميل الجامعي؟
- شو رقم هاتف الجامعة؟
- Where is the university library?

## 7. FAQ sources and limitations

Official PPU pages included per entry in faqs.csv:
- https://www.ppu.edu/en/contact
- https://www.ppu.edu/en/contacts-list
- https://www.ppu.edu/en/portals
- https://dar.ppu.edu/en
- https://www.polytechnic.ps/p/en

Fees, admissions deadlines and individual records are not invented; students are referred to official pages. Whoosh is a keyword search, not a generative AI model. Ambiguous wording may return the nearest FAQ; the code demonstrates academic retrieval and does not provide personal student records. This is a small demo: the data is regenerated at startup, inbound deduplication is local to the running process, no student phone numbers are stored, and a production service would need more robust asynchronous delivery, monitoring, durable deduplication and scaling.
