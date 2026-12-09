"""
tools/make_clinical_template.py — build the blank clinical workbook template.

Usage (LOCAL, from the pipeline folder, with the GUI environment that has openpyxl):
    .envs/clinical_gui/bin/python tools/make_clinical_template.py
Output: resources/templates/clinical_workbook.xlsx with two tabs:
  Clinical Data          one row per subject. Required: subject_id (BIDS number, with or without sub-),
                         age, sex, race, ethnicity, years_of_education. Then one column per assessment
                         score, named EXACTLY like the assessment in "Clinical Assessments", and any other
                         variables (e.g. learner).
  Clinical Assessments   one row per assessment: assessment, min_score, max_score, domain (e.g. depression,
                         anxiety), description; severity = (score - min) / (max - min)
QC (include/exclude) is decided in the wizard's review step, not in the workbook.
The example rows are made up; replace them with your own. Documented in docs/templates.md.
"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

OUT = Path(__file__).resolve().parent.parent / "resources" / "templates" / "clinical_workbook.xlsx"
HEADER_FILL = PatternFill("solid", fgColor="DDEBF7")

SHEETS = {
    "Clinical Data": (
        ["subject_id", "age", "sex", "race", "ethnicity", "years_of_education", "HAMA", "HAMD", "learner"],
        [["101", 34, "Female", "White", "Not Hispanic or Latino", 16, 8, 6, "learner"],
         ["102", 29, "Male", "Black or African American", "Not Hispanic or Latino", 12, 22, 19, "non-learner"],
         ["sub-103", 41, "Female", "Asian", "Hispanic or Latino", 18, 15, 25, "learner"]],
    ),
    "Clinical Assessments": (
        ["assessment", "min_score", "max_score", "domain", "description"],
        [["HAMA", 0, 56, "anxiety", "Hamilton Anxiety Rating Scale (example)"],
         ["HAMD", 0, 52, "depression", "Hamilton Depression Rating Scale, 17-item (example)"]],
    ),
}


def main() -> None:
    book = Workbook()
    book.remove(book.active)
    for name, (header, rows) in SHEETS.items():
        sheet = book.create_sheet(name)
        sheet.append(header)
        for row in rows:
            sheet.append(row)
        for cell in sheet[1]:
            cell.font, cell.fill = Font(bold=True), HEADER_FILL
        sheet.freeze_panes = "A2"
        for column, title in zip(sheet.columns, header):
            sheet.column_dimensions[column[0].column_letter].width = max(12, len(title) + 4)
        # IDs as text, so Excel keeps leading zeros (e.g. 013).
        for cell in sheet["A"][1:]:
            cell.number_format = "@"
    # Drop-down choices (other values are still allowed, just not suggested).
    for sheet_name, col, choices in (("Clinical Assessments", "D", '"depression,anxiety"'),):
        dv = DataValidation(type="list", formula1=choices, allow_blank=True, showErrorMessage=False)
        book[sheet_name].add_data_validation(dv)
        dv.add(f"{col}2:{col}1000")
    book["Clinical Assessments"].column_dimensions["E"].width = 50
    for col, width in (("C", 10), ("D", 28), ("E", 26), ("F", 20)):
        book["Clinical Data"].column_dimensions[col].width = width
    OUT.parent.mkdir(parents=True, exist_ok=True)
    book.save(OUT)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
