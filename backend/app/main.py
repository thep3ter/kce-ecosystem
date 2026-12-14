
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .database.connection import init_db
from .routes.projects import router as projects_router
from .routes.import_excel import router as import_excel_router
from .routes.dashboard import router as dashboard_router


PROJECT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_DIR / "frontend"

print("PROJECT_DIR:", PROJECT_DIR)
print("FRONTEND_DIR:", FRONTEND_DIR)


app = FastAPI(
    title="KCE",
    description="KCE Management System",
    version="1.0.0"
)


# Initialize database
init_db()


# Register API routers
app.include_router(projects_router)
app.include_router(import_excel_router)
app.include_router(dashboard_router)


# Static files
app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR / "static"),
    name="static"
)


# Templates
templates = Jinja2Templates(
    directory=FRONTEND_DIR / "templates"
)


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


@app.get("/projects", response_class=HTMLResponse)
async def projects_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="projects.html",
        context={"title": "مدیریت پروژه‌ها"}
    )


@app.get("/projects/{project_id}", response_class=HTMLResponse)
async def project_detail_page(
    request: Request,
    project_id: int
):
    return templates.TemplateResponse(
        request=request,
        name="project_detail.html",
        context={
            "title": "جزئیات پروژه",
            "project_id": project_id
        }
    )
