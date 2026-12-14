
import sqlite3

from fastapi import APIRouter, HTTPException, Query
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


def calculate_financials(income, expenses):
    profit = income - expenses

    profit_percent = (
        round((profit / expenses) * 100, 2)
        if expenses > 0 else 0
    )

    if profit > 0:
        financial_status = "profitable"
    elif profit < 0:
        financial_status = "loss"
    else:
        financial_status = "neutral"

    return {
        "total_income": income,
        "total_expenses": expenses,
        "profit": profit,
        "profit_percent": profit_percent,
        "financial_status": financial_status,
    }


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

        row = connection.execute(
            "SELECT * FROM projects WHERE id = ?",
            (cursor.lastrowid,)
        ).fetchone()

        return dict(row)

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

            financials = calculate_financials(
                project["total_income"],
                project["total_expenses"]
            )

            project.update(financials)

            projects.append(project)

        return projects

    finally:
        connection.close()


@router.get("/{project_id}")
def get_project(
    project_id: int,
    transaction_limit: int = Query(default=20, ge=1, le=100),
    transaction_offset: int = Query(default=0, ge=0),
    transaction_type: str | None = Query(default=None)
):
    connection = get_connection()

    try:
        project_row = connection.execute(
            """
            SELECT *
            FROM projects
            WHERE id = ?
            """,
            (project_id,)
        ).fetchone()

        if project_row is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        project = dict(project_row)

        # Financial summary
        financial_row = connection.execute(
            """
            SELECT
                COALESCE(SUM(
                    CASE
                        WHEN transaction_type = 'income'
                        THEN amount ELSE 0
                    END
                ), 0) AS total_income,

                COALESCE(SUM(
                    CASE
                        WHEN transaction_type = 'expense'
                        THEN amount ELSE 0
                    END
                ), 0) AS total_expenses,

                COUNT(*) AS total_transactions

            FROM transactions
            WHERE project_id = ?
            """,
            (project_id,)
        ).fetchone()

        financials = calculate_financials(
            financial_row["total_income"],
            financial_row["total_expenses"]
        )

        project.update(financials)
        project["total_transactions"] = financial_row["total_transactions"]

        # Monthly financial chart data
        monthly_rows = connection.execute(
            """
            SELECT
                SUBSTR(transaction_date, 1, 7) AS month,

                COALESCE(SUM(
                    CASE
                        WHEN transaction_type = 'income'
                        THEN amount ELSE 0
                    END
                ), 0) AS income,

                COALESCE(SUM(
                    CASE
                        WHEN transaction_type = 'expense'
                        THEN amount ELSE 0
                    END
                ), 0) AS expenses

            FROM transactions

            WHERE project_id = ?

            GROUP BY SUBSTR(transaction_date, 1, 7)

            ORDER BY month ASC
            """,
            (project_id,)
        ).fetchall()

        monthly_statistics = []

        for row in monthly_rows:
            item = dict(row)

            item["profit"] = item["income"] - item["expenses"]

            monthly_statistics.append(item)

        # Transaction filters
        if transaction_type not in (None, "income", "expense"):
            raise HTTPException(
                status_code=400,
                detail="Invalid transaction type"
            )

        transaction_query = """
            SELECT
                id,
                project_id,
                transaction_type,
                title,
                amount,
                transaction_date,
                notes,
                created_at

            FROM transactions

            WHERE project_id = ?
        """

        transaction_params = [project_id]

        if transaction_type:
            transaction_query += " AND transaction_type = ?"
            transaction_params.append(transaction_type)

        # Total transactions after applying filters
        count_query = """
            SELECT COUNT(*)
            FROM transactions
            WHERE project_id = ?
        """

        count_params = [project_id]

        if transaction_type:
            count_query += " AND transaction_type = ?"
            count_params.append(transaction_type)

        filtered_count = connection.execute(
            count_query,
            count_params
        ).fetchone()[0]

        transaction_query += """
            ORDER BY transaction_date DESC, id DESC
            LIMIT ? OFFSET ?
        """

        transaction_params.extend([
            transaction_limit,
            transaction_offset
        ])

        transaction_rows = connection.execute(
            transaction_query,
            transaction_params
        ).fetchall()

        transactions = [
            dict(row) for row in transaction_rows
        ]

        return {
            "project": project,
            "financial_summary": financials,
            "monthly_statistics": monthly_statistics,
            "transactions": transactions,
            "transaction_pagination": {
                "total": filtered_count,
                "limit": transaction_limit,
                "offset": transaction_offset,
                "has_more": (
                    transaction_offset + len(transactions)
                    < filtered_count
                )
            }
        }

    finally:
        connection.close()


@router.patch("/{project_id}")
def update_project(project_id: int, project: ProjectUpdate):
    updates = project.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No fields provided"
        )

    allowed_fields = {"name", "description", "status"}

    if not set(updates).issubset(allowed_fields):
        raise HTTPException(
            status_code=400,
            detail="Invalid fields"
        )

    if "status" in updates and updates["status"] not in ("active", "inactive"):
        raise HTTPException(
            status_code=400,
            detail="Invalid project status"
        )

    fields = list(updates.keys())
    values = list(updates.values())

    query = ", ".join(
        f"{field} = ?" for field in fields
    )

    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT id FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()

        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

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
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        connection.execute(
            "DELETE FROM projects WHERE id = ?",
            (project_id,)
        )

        connection.commit()

        return {
            "message": "Project deleted successfully"
        }

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="This project has transactions and cannot be deleted"
        )

    finally:
        connection.close()
