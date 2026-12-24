"""
FastAPI Server Entrypoint for LiDAR Contour Studio
Cross-Platform Desktop, Tablet, and Mobile Application Server.
"""

import os

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import __version__
from app.server import file_routes, job_routes

app = FastAPI(
    title="LiDAR Contour Studio",
    description="Cross-Platform LiDAR Point Cloud Processing, DEM Gridding, Contour Extraction, and Engineering Reporting Engine",
    version=__version__
)

# No CORS headers: the UI is served from this same origin (tablets included), and allowing
# other origins would let any website the user visits read local files through this API.

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

app.include_router(file_routes.router)
app.include_router(job_routes.router)


@app.get("/")
async def root_view(request: Request):
    """Renders the main touch-responsive application interface."""
    return templates.TemplateResponse(request=request, name="index.html")
