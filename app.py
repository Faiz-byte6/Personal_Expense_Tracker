
import csv
import io
import sqlite3

from pathlib import Path
from datetime import date, timedelta

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    send_file
)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


app = Flask(__name__)
app.secret_key = "expenseflow-development-key"

DB_PATH = Path(__file__).resolve().parent / "expenses.db"

CATEGORIES = [
    "Food", "Travel", "Shopping", "Bills",
    "Entertainment", "Healthcare", "Education", "Other"
]


# =====================================
# DATABASE CONNECTION
# =====================================

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# =====================================
# DATABASE INITIALIZATION
# =====================================

def init_db():
    conn = get_db()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                expense_date TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                month TEXT UNIQUE NOT NULL,
                amount REAL NOT NULL
            )
        """)

        conn.commit()

    finally:
        conn.close()


# =====================================
# DASHBOARD AND DATE FILTER
# =====================================

@app.route("/")
def index():

    conn = get_db()

    try:
        today = date.today()
        current_month = today.strftime("%Y-%m")

        # MONTHLY EXPENSE TOTAL

        total = conn.execute("""
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM expenses
            WHERE substr(expense_date, 1, 7) = ?
        """, (current_month,)).fetchone()["total"]

        # TOTAL TRANSACTIONS

        count = conn.execute("""
            SELECT COUNT(*) AS count
            FROM expenses
        """).fetchone()["count"]

        # MONTHLY CATEGORY ANALYTICS

        category_data = conn.execute("""
            SELECT category, SUM(amount) AS total
            FROM expenses
            WHERE substr(expense_date, 1, 7) = ?
            GROUP BY category
        """, (current_month,)).fetchall()

        # DATE FILTER

        period = request.args.get("period", "all")
        start_date = request.args.get("start_date", "")
        end_date = request.args.get("end_date", "")

        filter_sql = ""
        filter_values = []

        if period == "today":

            start_date = today.isoformat()
            end_date = today.isoformat()

        elif period == "week":

            start_date = (
                today - timedelta(days=today.weekday())
            ).isoformat()

            end_date = today.isoformat()

        elif period == "month":

            start_date = today.replace(day=1).isoformat()
            end_date = today.isoformat()

        elif period == "custom":

            try:
                start = date.fromisoformat(start_date)
                end = date.fromisoformat(end_date)

                if start > end:
                    start_date = ""
                    end_date = ""

                else:
                    start_date = start.isoformat()
                    end_date = end.isoformat()

            except ValueError:
                start_date = ""
                end_date = ""

        if start_date and end_date:

            filter_sql = """
                WHERE expense_date BETWEEN ? AND ?
            """

            filter_values = [start_date, end_date]

        else:
            period = "all"

        # MONTHLY SPENDING COMPARISON - LAST 6 MONTHS

        monthly_labels = []
        monthly_totals = []

        first_month = today.replace(day=1)

        for i in range(5, -1, -1):

            month_number = first_month.month - i
            year = first_month.year

            while month_number <= 0:
                month_number += 12
                year -= 1

            month_date = date(year, month_number, 1)
            month_key = month_date.strftime("%Y-%m")

            monthly_total = conn.execute("""
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM expenses
                WHERE substr(expense_date, 1, 7) = ?
            """, (month_key,)).fetchone()["total"]

            monthly_labels.append(month_date.strftime("%b %Y"))
            monthly_totals.append(float(monthly_total))
        # FILTERED TRANSACTIONS

        expenses = conn.execute(f"""
            SELECT *
            FROM expenses
            {filter_sql}
            ORDER BY expense_date DESC, id DESC
        """, filter_values).fetchall()

        # MONTHLY BUDGET

        budget_result = conn.execute("""
            SELECT amount
            FROM budgets
            WHERE month = ?
        """, (current_month,)).fetchone()

        budget = (
            budget_result["amount"]
            if budget_result else 0
        )

        remaining_budget = budget - total

        budget_percentage = (
            min((total / budget) * 100, 100)
            if budget > 0 else 0
        )

        return render_template(
            "index.html",
            total=total,
            count=count,
            expenses=expenses,
            categories=CATEGORIES,
            category_data=category_data,
            today=today.isoformat(),
            budget=budget,
            remaining_budget=remaining_budget,
            budget_percentage=budget_percentage,
            period=period,
            start_date=start_date,
            end_date=end_date
        )

    finally:
        conn.close()


# =====================================
# ADD EXPENSE
# =====================================

@app.route("/add", methods=["POST"])
def add_expense():

    title = request.form.get("title", "").strip()
    amount = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    expense_date = request.form.get("expense_date", "").strip()

    if not title or not amount or not category or not expense_date:

        flash("Please fill in all fields.", "error")

        return redirect(url_for("index") + "#budget")

    try:
        amount = float(amount)
        date.fromisoformat(expense_date)

        if amount <= 0 or category not in CATEGORIES:
            raise ValueError

    except ValueError:

        flash("Please enter valid expense details.", "error")

        return redirect(url_for("index") + "#budget")

    conn = get_db()

    try:
        conn.execute("""
            INSERT INTO expenses (
                title, amount, category, expense_date
            )
            VALUES (?, ?, ?, ?)
        """, (title, amount, category, expense_date))

        conn.commit()
        flash("Expense added successfully!", "success")

    finally:
        conn.close()

    flash("Expense added successfully!", "success")

    return redirect(url_for("index") + "#budget")


# =====================================
# DELETE EXPENSE
# =====================================

@app.route("/delete/<int:expense_id>", methods=["POST"])
def delete_expense(expense_id):

    conn = get_db()

    try:
        conn.execute(
            "DELETE FROM expenses WHERE id = ?",
            (expense_id,)
        )

        conn.commit()

    finally:
        conn.close()

    flash("Expense deleted successfully!", "success")

    return redirect(url_for("index"))


# =====================================
# EDIT EXPENSE
# =====================================

@app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
def edit_expense(expense_id):

    conn = get_db()

    try:
        expense = conn.execute(
            "SELECT * FROM expenses WHERE id = ?",
            (expense_id,)
        ).fetchone()

        if expense is None:

            flash("Expense not found.", "error")

            return redirect(url_for("index"))

        if request.method == "POST":

            title = request.form.get("title", "").strip()
            amount = request.form.get("amount", "").strip()
            category = request.form.get("category", "").strip()
            expense_date = request.form.get("expense_date", "").strip()

            try:
                amount = float(amount)
                date.fromisoformat(expense_date)

                if (
                    not title
                    or amount <= 0
                    or category not in CATEGORIES
                ):
                    raise ValueError

            except ValueError:

                flash("Please enter valid expense details.", "error")

                return redirect(
                    url_for("edit_expense", expense_id=expense_id)
                )

            conn.execute("""
                UPDATE expenses
                SET title = ?,
                    amount = ?,
                    category = ?,
                    expense_date = ?
                WHERE id = ?
            """, (
                title,
                amount,
                category,
                expense_date,
                expense_id
            ))

            conn.commit()

            flash("Expense updated successfully!", "success")

            return redirect(url_for("index"))

        return render_template(
            "edit.html",
            expense=expense,
            categories=CATEGORIES
        )

    finally:
        conn.close()


# =====================================
# SET MONTHLY BUDGET
# =====================================

@app.route("/set-budget", methods=["POST"])
def set_budget():

    amount = request.form.get("amount", "").strip()

    try:
        amount = float(amount)

        if amount <= 0:
            raise ValueError

    except ValueError:

        flash("Please enter a valid positive budget.", "error")

        return redirect(url_for("index"))

    current_month = date.today().strftime("%Y-%m")

    conn = get_db()

    try:
        conn.execute("""
            INSERT INTO budgets (month, amount)
            VALUES (?, ?)
            ON CONFLICT(month)
            DO UPDATE SET amount = excluded.amount
        """, (current_month, amount))

        conn.commit()

    finally:
        conn.close()

    flash("Monthly budget saved successfully!", "success")

    return redirect(url_for("index"))


# =====================================
# EXPORT CSV
# =====================================

@app.route("/export-csv")
def export_csv():

    conn = get_db()

    try:
        expenses = conn.execute("""
            SELECT title, amount, category, expense_date
            FROM expenses
            ORDER BY expense_date DESC, id DESC
        """).fetchall()

    finally:
        conn.close()

    output = io.StringIO()

    writer = csv.writer(output)

    writer.writerow([
        "Expense Name",
        "Amount",
        "Category",
        "Date"
    ])

    for expense in expenses:

        writer.writerow([
            expense["title"],
            expense["amount"],
            expense["category"],
            expense["expense_date"]
        ])

    file_data = io.BytesIO(
        output.getvalue().encode("utf-8-sig")
    )

    return send_file(
        file_data,
        mimetype="text/csv",
        as_attachment=True,
        download_name="ExpenseFlow_Expenses.csv"
    )


# =====================================
# EXPORT EXCEL
# =====================================

@app.route("/export-excel")
def export_excel():

    conn = get_db()

    try:
        expenses = conn.execute("""
            SELECT title, amount, category, expense_date
            FROM expenses
            ORDER BY expense_date DESC, id DESC
        """).fetchall()

    finally:
        conn.close()

    # CREATE WORKBOOK

    workbook = Workbook()

    sheet = workbook.active
    sheet.title = "Expenses"

    # COLUMN HEADINGS

    headers = [
        "Expense Name",
        "Amount (INR)",
        "Category",
        "Date"
    ]

    sheet.append(headers)

    # STYLE HEADINGS

    for cell in sheet[1]:

        cell.font = Font(
            bold=True,
            color="FFFFFF",
            size=12
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="1E3A8A"
        )

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )

    # ADD EXPENSE DATA

    for expense in expenses:

        try:
            expense_date_value = date.fromisoformat(
                expense["expense_date"]
            )

        except (ValueError, TypeError):
            expense_date_value = expense["expense_date"]

        sheet.append([
            expense["title"],
            expense["amount"],
            expense["category"],
            expense_date_value
        ])

    # COLUMN WIDTHS

    sheet.column_dimensions["A"].width = 30
    sheet.column_dimensions["B"].width = 20
    sheet.column_dimensions["C"].width = 22
    sheet.column_dimensions["D"].width = 22

    # DATE AND AMOUNT FORMATTING

    for row in range(2, sheet.max_row + 1):

        amount_cell = sheet.cell(row=row, column=2)
        date_cell = sheet.cell(row=row, column=4)

        amount_cell.number_format = '"₹"#,##0.00'

        date_cell.number_format = "DD-MM-YYYY"

        date_cell.alignment = Alignment(
            horizontal="center"
        )

    # TABLE FORMATTING

    sheet.freeze_panes = "A2"

    sheet.auto_filter.ref = sheet.dimensions

    sheet.row_dimensions[1].height = 25

    # CREATE EXCEL FILE IN MEMORY

    output = io.BytesIO()

    workbook.save(output)

    output.seek(0)

    return send_file(
        output,
        mimetype=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
        as_attachment=True,
        download_name="ExpenseFlow_Expenses.xlsx"
    )


# =====================================
# EXPORT PDF
# =====================================

@app.route("/export-pdf")
def export_pdf():

    conn = get_db()

    try:
        expenses = conn.execute("""
            SELECT title, amount, category, expense_date
            FROM expenses
            ORDER BY expense_date DESC, id DESC
        """).fetchall()

    finally:
        conn.close()

    # CALCULATE TOTALS
    total_amount = sum(float(row["amount"]) for row in expenses)
    transaction_count = len(expenses)

    # CREATE PDF IN MEMORY
    output = io.BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm
    )

    styles = getSampleStyleSheet()
    elements = []

    # TITLE
    elements.append(
        Paragraph("ExpenseFlow - Expense Report", styles["Title"])
    )

    elements.append(Spacer(1, 8 * mm))

    # SUMMARY
    elements.append(
        Paragraph(
            f"Total Transactions: {transaction_count}",
            styles["Normal"]
        )
    )

    elements.append(
        Paragraph(
            f"Total Expenses: INR {total_amount:,.2f}",
            styles["Normal"]
        )
    )

    elements.append(Spacer(1, 8 * mm))

    # TABLE HEADINGS
    table_data = [[
        "Expense Name",
        "Amount (INR)",
        "Category",
        "Date"
    ]]

    # TABLE ROWS
    for expense in expenses:

        table_data.append([
            str(expense["title"]),
            f'{float(expense["amount"]):,.2f}',
            str(expense["category"]),
            str(expense["expense_date"])
        ])

    # CREATE TABLE
    report_table = Table(
        table_data,
        colWidths=[95 * mm, 40 * mm, 55 * mm, 55 * mm],
        repeatRows=1
    )

    report_table.setStyle(TableStyle([

        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),

        ("ALIGN", (1, 1), (1, -1), "RIGHT"),
        ("ALIGN", (3, 1), (3, -1), "CENTER"),

        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),

        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            colors.HexColor("#EFF6FF")
        ]),

        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),

    ]))

    elements.append(report_table)

    # PAGE NUMBER
    def add_page_number(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(
            landscape(A4)[0] - 15 * mm,
            10 * mm,
            f"Page {doc.page}"
        )
        canvas.restoreState()

    document.build(
        elements,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number
    )

    output.seek(0)

    return send_file(
        output,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="ExpenseFlow_Expense_Report.pdf"
    )


# =====================================
# RUN APPLICATION
# =====================================

# Initialize database when the application starts
init_db()

if __name__ == "__main__":
    app.run(debug=True)