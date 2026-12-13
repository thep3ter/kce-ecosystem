
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BASE_DIR.parent
FRONTEND_DIR = PROJECT_DIR / "frontend"

print("PROJECT_DIR:", PROJECT_DIR)
print("FRONTEND_DIR:", FRONTEND_DIR)

app = FastAPI(
    title="KCE",
    description="KCE Management System",
    version="1.0.0"
)

app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR / "static"),
    name="static"
)

templates = Jinja2Templates(directory=FRONTEND_DIR / "templates")


@app.get("/")
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"title": "KCE Dashboard"}
    )


@app.get("/health")
def health_check():
    return {"status": "healthy"}
