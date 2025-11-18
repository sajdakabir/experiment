# OpenAI Status Monitor

Monitor OpenAI status and get email/call alerts for outages.

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure `.env`:
```bash
cp .env.example .env
```

3. Edit `.env` with your credentials:
```
ALERT_EMAIL=your@email.com
SMTP_EMAIL=your@gmail.com
SMTP_PASSWORD=your_app_password

CALL_TO=919883734924
CALL_FROM=912261891059
CALL_API_KEY=Superu api keu (superu.ai)
```

## Usage

Start monitoring:
```bash
python app.py
```

Test email:
```bash
python app.py --test-email
```

Test call:
```bash
python app.py --test-call
```

## Features

- RSS-based monitoring (checks every 60 seconds)
- Email alerts for critical/degraded incidents
- Outbound call alerts via Superu API
- Auto-discovers RSS feeds from status page URLs

## How It Works

The app polls the OpenAI status RSS feed every 60 seconds. When a new incident or update is detected, it:
1. Sends an email alert (if configured)
2. Makes an outbound call (if configured)

For Npw Only critical and degraded incidents trigger notifications.
