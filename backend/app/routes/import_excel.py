
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from fastapi import APIRouter, File, HTTPException, UploadFile
from openpyxl import load_workbook

from ..database.connection import get_connection


router = APIRouter(
    prefix="/api/import",
    tags=["Excel Import"]
)

REQUIRED_COLUMNS = {
    "Project Name",
    "Amount",
    "Date",
    "Description",
    "Transaction Type",
}

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_ROWS = 20000


def gregorian_to_jalali(gy, gm, gd):
    """Convert Gregorian date to Jalali date."""

    g_days_in_month = [
        0, 31, 59, 90, 120, 151,
        181, 212, 243, 273, 304, 334
    ]

    gy2 = gy + 1 if gm > 2 else gy

    days = (
        355666
        + 365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        + gd
        + g_days_in_month[gm - 1]
    )

    jy = -1595 + 33 * (days // 12053)
    days %= 12053

    jy += 4 * (days // 1461)
    days %= 1461

    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365

    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30

    return jy, jm, jd


def jalali_to_gregorian(jy, jm, jd):
    """Convert Jalali date to Gregorian date."""

    jy += 1595

    days = (
        -355668
        + 365 * jy
        + (jy // 33) * 8
        + ((jy % 33 + 3) // 4)
        + jd
    )

    if jm < 7:
        days += (jm - 1) * 31
    else:
        days += ((jm - 7) * 30) + 186

    gy = 400 * (days // 146097)
    days %= 146097

    if days > 36524:
        gy += 100 * ((days - 1) // 36524)
        days = (days - 1) % 36524

        if days >= 365:
            days += 1

    gy += 4 * (days // 1461)
    days %= 1461

    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365

    gd = days + 1

    month_days = [
        31,
        29 if (
            gy % 400 == 0 or
            (gy % 4 == 0 and gy % 100 != 0)
        ) else 28,
        31, 30, 31, 30,
        31, 31, 30, 31, 30, 31
    ]

    gm = 1

    while gm <= 12 and gd > month_days[gm - 1]:
        gd -= month_days[gm - 1]
        gm += 1

    return gy, gm, gd


def validate_jalali_date(value):
    """Validate Jalali date and return normalized YYYY/MM/DD."""

    value = str(value).strip()

    match = re.fullmatch(
        r"(\d{4})/(\d{1,2})/(\d{1,2})",
        value
    )

    if not match:
        raise ValueError("Date must use YYYY/MM/DD format")

    jy, jm, jd = map(int, match.groups())

    if not 1 <= jy <= 3177:
        raise ValueError("Invalid Jalali year")

    if not 1 <= jm <= 12:
        raise ValueError("Invalid Jalali month")

    max_day = 31 if jm <= 6 else 30

    if jd < 1 or jd > max_day:
        raise ValueError("Invalid Jalali day")

    if jm == 12 and jd == 30:
        gy, gm, gd = jalali_to_gregorian(jy, jm, jd)

        converted = gregorian_to_jalali(gy, gm, gd)

        if converted != (jy, jm, jd):
            raise ValueError("Invalid Jalali leap year date")

    return f"{jy:04d}/{jm:02d}/{jd:02d}"


def normalize_date(value):
    """Accept Jalali strings and Excel Gregorian date values."""

    if isinstance(value, datetime):
        jy, jm, jd = gregorian_to_jalali(
            value.year,
            value.month,
            value.day
        )

        return validate_jalali_date(f"{jy}/{jm}/{jd}")

    if isinstance(value, date):
        jy, jm, jd = gregorian_to_jalali(
            value.year,
            value.month,
            value.day
        )

        return validate_jalali_date(f"{jy}/{jm}/{jd}")

    if value is None:
        raise ValueError("Date is required")

    return validate_jalali_date(value)


def normalize_transaction_type(value):
    if value is None:
        return None

    value = str(value).strip().lower()

    mapping = {
        "income": "income",
        "expense": "expense",
    }

    return mapping.get(value)


def normalize_amount(value):
    if value is None or isinstance(value, bool):
        raise ValueError("Amount is required")

    try:
        amount = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Amount must be a valid number")

    if not amount.is_finite():
        raise ValueError("Amount must be a valid number")

    if amount <= 0:
        raise ValueError("Amount must be greater than zero")

    if amount != amount.to_integral_value():
        raise ValueError("Amount must be a whole number")

    return int(amount)


@router.post("/excel")
async def import_excel(file: UploadFile = File(...)):

    filename = file.filename or ""

    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(
            status_code=400,
            detail="Only .xlsx files are supported"
        )

    try:
        content = await file.read(MAX_FILE_SIZE + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty"
            )

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File size must not exceed 10 MB"
            )

        try:
            workbook = load_workbook(
                BytesIO(content),
                read_only=True,
                data_only=True
            )
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Invalid Excel file"
            )

        try:
            if "Transactions" not in workbook.sheetnames:
                raise HTTPException(
                    status_code=400,
                    detail="Sheet 'Transactions' not found"
                )

            sheet = workbook["Transactions"]

            rows = sheet.iter_rows(values_only=True)
            headers = next(rows, None)

            if not headers:
                raise HTTPException(
                    status_code=400,
                    detail="Excel file is empty"
                )

            headers = [
                str(value).strip() if value is not None else ""
                for value in headers
            ]

            if len(headers) != len(set(headers)):
                raise HTTPException(
                    status_code=400,
                    detail="Excel file contains duplicate column names"
                )

            missing = REQUIRED_COLUMNS - set(headers)

            if missing:
                raise HTTPException(
                    status_code=400,
                    detail=f"Missing columns: {', '.join(sorted(missing))}"
                )

            indexes = {
                name: headers.index(name)
                for name in REQUIRED_COLUMNS
            }

            connection = get_connection()

            created_projects = 0
            imported_transactions = 0
            skipped_transactions = 0
            errors = []

            try:
                for row_number, row in enumerate(rows, start=2):

                    if row_number > MAX_ROWS + 1:
                        errors.append({
                            "row": row_number,
                            "message": "Maximum row limit exceeded"
                        })
                        break

                    try:
                        if not row or all(
                            value is None or str(value).strip() == ""
                            for value in row
                        ):
                            continue

                        project_name = (
                            row[indexes["Project Name"]]
                            if indexes["Project Name"] < len(row)
                            else None
                        )

                        raw_amount = (
                            row[indexes["Amount"]]
                            if indexes["Amount"] < len(row)
                            else None
                        )

                        raw_date = (
                            row[indexes["Date"]]
                            if indexes["Date"] < len(row)
                            else None
                        )

                        raw_description = (
                            row[indexes["Description"]]
                            if indexes["Description"] < len(row)
                            else None
                        )

                        raw_type = (
                            row[indexes["Transaction Type"]]
                            if indexes["Transaction Type"] < len(row)
                            else None
                        )

                        if not project_name or not str(project_name).strip():
                            raise ValueError("Project Name is required")

                        project_name = str(project_name).strip()

                        if len(project_name) > 250:
                            raise ValueError("Project Name is too long")

                        amount = normalize_amount(raw_amount)

                        transaction_date = normalize_date(raw_date)

                        transaction_type = normalize_transaction_type(
                            raw_type
                        )

                        if transaction_type is None:
                            raise ValueError(
                                "Transaction Type must be Income or Expense"
                            )

                        description = (
                            str(raw_description).strip()
                            if raw_description is not None
                            else ""
                        )

                        project = connection.execute(
                            """
                            SELECT id
                            FROM projects
                            WHERE name = ? COLLATE NOCASE
                            """,
                            (project_name,)
                        ).fetchone()

                        if project is None:

                            cursor = connection.execute(
                                """
                                INSERT INTO projects (name)
                                VALUES (?)
                                """,
                                (project_name,)
                            )

                            project_id = cursor.lastrowid
                            created_projects += 1

                        else:
                            project_id = project["id"]

                        duplicate = connection.execute(
                            """
                            SELECT id
                            FROM transactions
                            WHERE project_id = ?
                            AND transaction_type = ?
                            AND amount = ?
                            AND transaction_date = ?
                            AND COALESCE(notes, '') = ?
                            """,
                            (
                                project_id,
                                transaction_type,
                                amount,
                                transaction_date,
                                description
                            )
                        ).fetchone()

                        if duplicate:
                            skipped_transactions += 1
                            continue

                        connection.execute(
                            """
                            INSERT INTO transactions (
                                project_id,
                                transaction_type,
                                title,
                                amount,
                                transaction_date,
                                notes
                            )
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                project_id,
                                transaction_type,
                                description or "تراکنش واردشده از اکسل",
                                amount,
                                transaction_date,
                                description
                            )
                        )

                        imported_transactions += 1

                    except (ValueError, TypeError, IndexError) as error:

                        errors.append({
                            "row": row_number,
                            "message": str(error)
                        })

                connection.commit()

                return {
                    "message": "Excel import completed",
                    "created_projects": created_projects,
                    "imported_transactions": imported_transactions,
                    "skipped_transactions": skipped_transactions,
                    "errors": errors,
                }

            except Exception:
                connection.rollback()

                raise HTTPException(
                    status_code=500,
                    detail="Excel import failed"
                )

            finally:
                connection.close()

        finally:
            workbook.close()

    finally:
        await file.close()
