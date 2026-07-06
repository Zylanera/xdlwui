# X Downloader – Web UI for gallery-dl (xdlwui)

A Flask web interface for automated X/Twitter media downloads via [gallery-dl](https://codeberg.org/mikf/gallery-dl).

---

## Features

- **Download Bookmarks** – all saved/bookmarked posts including images & videos
- **Account Downloads** – media, timeline, or likes from any account
- **Single URL/Post** – download individual posts or threads
- **Auto-Loop** – 24/7 operation, periodically checks bookmarks & tracked accounts
- **Account Tracking** – track accounts, new posts automatically downloaded
- **Live Log** – real-time output via WebSocket
- **File Browser** – browse all downloads directly in the UI

---

## Requirements

- Python 3.9+
- pip
- x.com account

---

## Installation

```bash

# (Optional) Create virtual environment
python -m venv venv
source venv/bin/activate        # Linux/Mac
venv\Scripts\activate           # Windows

# Install dependencies
pip install -r requirements.txt

# Start the application
python app.py
```

Then open in browser: **http://localhost:5000**

---

## Setup: Configure Cookies/Login

X.com requires an authenticated session. You provide session cookies – **no passwords are stored**.

### Method A – Cookie-Editor Extension (recommended)

1. Install browser extension: **Cookie-Editor** ([Chrome](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm) | [Firefox](https://addons.mozilla.org/firefox/addon/cookie-editor/))
2. Go to [x.com](https://x.com) and log in (Google login works too)
3. Open Cookie-Editor → **Export → Netscape**
4. Paste the copied text in the Web UI at "Cookies / Login"

### Method B – Manual (DevTools)

1. Log in to x.com
2. Open DevTools (F12) → Application → Cookies → `https://x.com`
3. Copy values of `auth_token` and `ct0`
4. Paste into Web UI as: `auth_token=XXXXX; ct0=YYYYY`

---

## Usage

### Dashboard
Overview of downloads, active jobs, and live log output.

### Cookies / Login
Configure X.com session. Paste cookies exported from your browser.

### Download
- **Bookmarks** – download all saved posts
- **Account** – download media, timeline, or likes from a specific account
- **URL** – download a single post or thread

### Auto-Loop
Automatically check bookmarks and tracked accounts at set intervals. Each cycle downloads new media. Already-downloaded files are skipped.

**Recommended interval:** 30–60 minutes

### Tracked Accounts

Add the accounts you want to track. These accounts are automatically checked during each auto-loop cycle.

**You can automatically export all accounts you've followed using [xcfaex](https://github.com/Zylanera/xcfaex), which generates a `tracked.json` file in the correct format.**

Simply place the generated `tracked.json` file into this project's `config` folder, and you're ready to go.


### Files
Browse all downloaded media, organized by account name.

---

## Download Output

All files are saved in the `downloads/` folder, organized by account name.

---

## Terms of Service

This tool uses gallery-dl to access publicly available content. Bookmarks require an authenticated account.

Please review [X/Twitter Terms of Service](https://twitter.com/en/tos).

---

## Project Structure

```
project-root/
├── app.py
├── requirements.txt
├── templates/
│   └── index.html
├── static/
│   ├── css/style.css
│   └── js/app.js
├── config/
├── downloads/
└── logs/
```

---

## Docker

Run in Docker; you can change the standard port 3342 to any port you want:

```bash
docker run -d \
  --name x-dl \
  --restart unless-stopped \
  -p 3342:5000 \
  -v /path/to/downloads:/app/downloads \
  -w /app \
  python:3.12-slim \
  bash -c "pip install -r requirements.txt -q && python app.py"
```

---

## Troubleshooting

**"No cookies configured"**
→ Set up cookies in the Web UI under "Cookies / Login"

**Download fails silently**
→ Check the live log on the dashboard for error messages

**0 files downloaded**
→ Verify the account/URL is correct and has public media
