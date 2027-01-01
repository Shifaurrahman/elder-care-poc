Version: 1.0

# Medication Plan

## Objective
Describe the resident's current medicines and what each one is for,
using authorised records only.

## Information to retrieve
- Primary: MedicationPrescription (current and ended doses)
- Primary: Medication (the medicine names)
- Constraint: Allergy (shown as context only)

## Include history
Yes. Ended medicines go under a "Stopped or ended" heading.

## Generation
Mode: records only
Maximum items: 30

## Rules
- Never recommend a new medicine.
- Never change or infer a dose, frequency or duration.
- A dose marked as ended is never described as current.
- If two current doses conflict, show both as a conflict. Do not resolve it.
- A dose with no frequency is written as "frequency not recorded" and flagged for review.
- Allergies are context, not instructions. Never say a medicine is safe or unsafe.

## Source requirements
Every medicine line shows its source: the file name, the page if known, and the date
(effective date first, then document date). Every point cites its fact id.

## Flags for review
- Dose with no frequency.
- Dose with no start date.
- Two different current doses for the same medicine.
- An allergy that matches a current medicine.