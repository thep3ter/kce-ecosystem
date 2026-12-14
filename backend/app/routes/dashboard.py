
from fastapi import APIRouter

from ..database.connection import get_connection


router = APIRouter(
    prefix="/api/dashboard",
    tags=["Dashboard"]
)


@router.get("/summary")
def get_dashboard_summary():

    connection = get_connection()

    try:
        # آمار کلی و مالی مجموعه
        totals_row = connection.execute("""
            SELECT
                COUNT(DISTINCT p.id) AS total_projects,

                COUNT(DISTINCT CASE
                    WHEN p.status = 'active'
                    THEN p.id
                END) AS active_projects,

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
        """).fetchone()

        totals = dict(totals_row)

        total_income = totals["total_income"]
        total_expenses = totals["total_expenses"]

        total_profit = total_income - total_expenses

        profit_percent = (
            round((total_profit / total_expenses) * 100, 2)
            if total_expenses > 0 else 0
        )

        # اطلاعات مالی هر پروژه
        project_rows = connection.execute("""
            SELECT
                p.id,
                p.name,
                p.status,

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

            ORDER BY total_income DESC
        """).fetchall()

        projects = []

        for row in project_rows:

            project = dict(row)

            income = project["total_income"]
            expenses = project["total_expenses"]

            profit = income - expenses

            project_profit_percent = (
                round((profit / expenses) * 100, 2)
                if expenses > 0 else 0
            )

            if profit > 0:
                financial_status = "profitable"
            elif profit < 0:
                financial_status = "loss"
            else:
                financial_status = "neutral"

            income_share = (
                round((income / total_income) * 100, 2)
                if total_income > 0 else 0
            )

            project.update({
                "profit": profit,
                "profit_percent": project_profit_percent,
                "financial_status": financial_status,
                "income_share": income_share
            })

            projects.append(project)

        # اطلاعات نمودار مقایسه درآمد و هزینه
        project_comparison = [
            {
                "project_id": project["id"],
                "project_name": project["name"],
                "income": project["total_income"],
                "expenses": project["total_expenses"],
                "profit": project["profit"]
            }
            for project in projects
        ]

        # اطلاعات نمودار سهم درآمد
        income_shares = [
            {
                "project_id": project["id"],
                "project_name": project["name"],
                "income": project["total_income"],
                "percentage": project["income_share"]
            }
            for project in projects
            if project["total_income"] > 0
        ]

        # پروژه دارای بیشترین سهم درآمد
        top_project = (
            max(
                projects,
                key=lambda item: item["total_income"]
            )
            if projects else None
        )

        # تعداد پروژه‌های سودده و زیان‌ده
        profitable_projects = sum(
            1 for p in projects
            if p["financial_status"] == "profitable"
        )

        loss_projects = sum(
            1 for p in projects
            if p["financial_status"] == "loss"
        )

        insights = {
            "total_profit": total_profit,
            "profit_percent": profit_percent,
            "profitable_projects": profitable_projects,
            "loss_projects": loss_projects,
            "top_income_project": (
                {
                    "id": top_project["id"],
                    "name": top_project["name"],
                    "income_share": top_project["income_share"]
                }
                if top_project and top_project["total_income"] > 0
                else None
            )
        }

        return {
            "totals": {
                **totals,
                "total_profit": total_profit,
                "profit_percent": profit_percent
            },
            "project_comparison": project_comparison,
            "income_shares": income_shares,
            "project_summaries": projects,
            "insights": insights
        }

    finally:
        connection.close()
