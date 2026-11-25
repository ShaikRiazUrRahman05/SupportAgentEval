"""Production entry point (Vercel detects `app` here): the API plus the built website from web/dist."""
import os
from pathlib import Path

from server.main import create_app

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)  # prompts, docs and the taxonomy are read relative to the repo root

app = create_app()

_dist = ROOT / "web" / "dist"
if _dist.is_dir():  # built by `npm run build` (Vercel's build command); in local dev, Vite serves the site
    app.frontend("/", directory=str(_dist), fallback="index.html")
