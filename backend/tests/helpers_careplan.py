# tests/helpers_careplan.py
from app.careplan.models import SkillVersion

SKILL_TEXT = """Version: 1.0

# Medication Plan

## Objective
List current medicines.

## Information to retrieve
- Primary: MedicationPrescription, Medication (current and ended doses)
- Constraint: Allergy (context only)

## Rules
- Never recommend a new medicine.

## Source requirements
Every line shows its source.

## Flags for review
- Dose with no frequency.
"""

GENERAL_TEXT = "Version: 1.0\n\n# General instructions\n\n## Rules\n- Use only recorded facts.\n"
FORMAT_TEXT = "Version: 1.0\n\n# Care plan output format\n\n## Source rule\n- Every point has a source.\n"


def approve_careplan_skills(db, category="medication", skill_text=SKILL_TEXT, shared=True):
    db.add(SkillVersion(category=category, version_label="1.0", content=skill_text,
                        content_hash=f"h-{category}", status="approved"))
    if shared:
        db.add(SkillVersion(category="general_instructions", version_label="1.0",
                            content=GENERAL_TEXT, content_hash="h-general", status="approved"))
        db.add(SkillVersion(category="output_format", version_label="1.0",
                            content=FORMAT_TEXT, content_hash="h-format", status="approved"))
    db.commit()