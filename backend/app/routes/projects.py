
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..database.connection import get_connection

router = APIRouter(
    prefix="/api/projects",
    tags=["Projects"]
)


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    status: str = "active"


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: str | None = None


@router.post("/", status_code=201)
def create_project(project: ProjectCreate):
    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO projects (name, description, status)
            VALUES (?, ?, ?)
            """,
            (project.name, project.description, project.status)
        )

        connection.commit()

        return dict(connection.execute(
            "SELECT * FROM projects WHERE id = ?",
            (cursor.lastrowid,)
        ).fetchone())

    finally:
        connection.close()

@router.get("/")
def get_projects():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT
                p.id,
                p.name,
                p.description,
                p.status,
                p.created_at,

                COALESCE(SUM(
                    CASE
                        WHEN t.transaction_type = 'income'
                        THEN t.amount ELSE 0
                    END
                ), 0) AS total_income,

                COALESCE(SUM(
                    CASE
                        WHEN t.transaction_type = 'expense'
                        THEN t.amount ELSE 0
                    END
                ), 0) AS total_expenses

            FROM projects p

            LEFT JOIN transactions t
                ON t.project_id = p.id

            GROUP BY p.id

            ORDER BY p.id DESC
        """).fetchall()

        projects = []

        for row in rows:
            project = dict(row)

            income = project["total_income"]
            expenses = project["total_expenses"]

            profit = income - expenses

            profit_percent = (
                (profit / expenses) * 100
                if expenses > 0 else 0
            )

            if profit > 0:
                financial_status = "profitable"
            elif profit < 0:
                financial_status = "loss"
            else:
                financial_status = "neutral"

            project["profit"] = profit
            project["profit_percent"] = round(profit_percent, 2)
            project["financial_status"] = financial_status

            projects.append(project)

        return projects

    finally:
        connection.close()



@router.get("/{project_id}")
def get_project(project_id: int):
    connection = get_connection()

    try:
        row = connection.execute(
            "SELECT * FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

        if row is None:
            raise HTTPException(404, "Project not found")

        return dict(row)

    finally:
        connection.close()


@router.patch("/{project_id}")
def update_project(project_id: int, project: ProjectUpdate):
    updates = project.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(400, "No fields provided")

    allowed_fields = {"name", "description", "status"}

    if not set(updates).issubset(allowed_fields):
        raise HTTPException(400, "Invalid fields")

    fields = list(updates.keys())
    values = list(updates.values())

    query = ", ".join(f"{field} = ?" for field in fields)

    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT id FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

        if existing is None:
            raise HTTPException(404, "Project not found")

        connection.execute(
            f"UPDATE projects SET {query} WHERE id = ?",
            (*values, project_id)
        )

        connection.commit()

        row = connection.execute(
            "SELECT * FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

        return dict(row)

    finally:
        connection.close()


@router.delete("/{project_id}")
def delete_project(project_id: int):
    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT id FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

        if existing is None:
            raise HTTPException(404, "Project not found")

        connection.execute(
            "DELETE FROM projects WHERE id = ?",
            (project_id,)
        )

        connection.commit()

        return {"message": "Project deleted successfully"}

    except sqlite3.IntegrityError:
        raise HTTPException(
            409,
            "This project has transactions and cannot be deleted"
        )

    finally:
        connection.close()
