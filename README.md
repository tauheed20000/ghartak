# GharTak Cab — Har Safar Apno Ke Sath

A family cab booking web application for **GharTak** in Samastipur, Bihar, built with **Python Django 5**, **Django Templates**, **Tailwind CSS (CDN)**, **Poppins (Google Fonts)**, and **vanilla JavaScript**.

## Tech Stack
- Python 3.11+ / Django 5.1
- SQLite (`db.sqlite3`)
- Tailwind CSS via CDN
- Google Fonts (`Poppins`)
- Vanilla JavaScript

## Setup & Run Steps

1. **Create and activate a virtual environment**
   - Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   - macOS / Linux:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   Copy `.env.example` to `.env` (already provided for local dev) and set `DJANGO_SECRET_KEY`.

4. **Apply database migrations and seed initial data**
   ```bash
   python manage.py migrate
   python manage.py seed_data
   ```

5. **Run the development server**
   ```bash
   python manage.py runserver
   ```
   Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your browser.
