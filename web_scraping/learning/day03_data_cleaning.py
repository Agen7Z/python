import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment

products = [
    {"Name": "Laptop", "Price": 900, "Stock": "In stock"},
    {"Name": "Mouse", "Price": 25, "Stock": "In stock"},
    {"Name": "Keyboard", "Price": 50, "Stock": "Out of stock"},
]

df = pd.DataFrame(products)

file_name = "professional_report.xlsx"

df.to_excel(file_name, index=False)

# Open the Excel workbook
wb = load_workbook(file_name)
ws = wb.active

# Format headings
for cell in ws[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill(
        start_color="2563EB",
        end_color="2563EB",
        fill_type="solid"
    )
    cell.alignment = Alignment(horizontal="center")

# Set column widths
ws.column_dimensions["A"].width = 20
ws.column_dimensions["B"].width = 15
ws.column_dimensions["C"].width = 20

# Add filters
ws.auto_filter.ref = ws.dimensions

# Keep headings visible while scrolling
ws.freeze_panes = "A2"

wb.save(file_name)

print("Professional Excel report created!")