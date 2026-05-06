# Hosting Guide

## Run locally first

```bash
pip install -r requirements.txt
cp .env.example .env
# edit .env with your ANTHROPIC_API_KEY and APP_PASSWORD
python app.py
# open http://localhost:5001
```

---

## Deploy to Railway (recommended — easiest)

Railway gives you $5/month free credit, which covers a low-traffic personal app indefinitely.

1. Push this folder to a GitHub repo (can be private)
2. Go to railway.app and sign up with GitHub
3. Click "New Project" → "Deploy from GitHub repo" → select your repo
4. Railway auto-detects Python/Flask
5. Add environment variables in the Railway dashboard:
   - `ANTHROPIC_API_KEY` = your key
   - `APP_PASSWORD` = your chosen password
6. Add a volume for persistent storage:
   - In the Railway service settings → "Volumes" → add a volume mounted at `/data`
   - Set `DB_PATH=/data/japanese_practice.db` as an env var
7. Railway generates a `.railway.app` URL — that's your app

**Procfile** (Railway needs this to know how to start):

```
web: gunicorn app:app --bind 0.0.0.0:$PORT
```

Create that file in the project root.

---

## Deploy to Render (also free)

1. Push to GitHub
2. Go to render.com → "New Web Service" → connect your repo
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app --bind 0.0.0.0:$PORT`
5. Add environment variables: `ANTHROPIC_API_KEY`, `APP_PASSWORD`
6. Note: Render free tier sleeps after 15 min inactivity (first load is slow). Upgrade to $7/month to avoid sleep.
7. For persistent DB on Render, add a "Disk" in service settings, mount at `/data`, set `DB_PATH=/data/japanese_practice.db`

---

## Auth model

- Everyone uses the **same password** (set via `APP_PASSWORD`)
- **Usernames are personal** — each username has its own progress history and settings
- Sessions last 30 days, stored in the DB
- To add more users: just log in with a new username and the shared password
