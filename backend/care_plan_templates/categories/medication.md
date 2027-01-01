Version: 1.0

# Medication Plan

## Objective
Describe the resident's current medicines and what each one is for,
using authorised records only.

## Information to retrieve
- Primary: medication (current and historical medicines)
- Constraint: allergy (show as context, never as a recommendation)
- Constraint: condition (show as context)
- Context: routine (timing of doses, for example after meals)

## Include history
Yes. Historical medicines go under a "Stopped or ended" heading.

## Generation
Mode: records only
Maximum items: 30

## Rules
- Never recommend a new medicine.
- Never change or infer a dose, frequency or duration.
- Historical records must not be described as current.
- Conflicting doses are shown as a conflict for the care team.
  The agent does not resolve the conflict.
- Every medicine line must show dose, frequency and start date,
  or be flagged for review.

## Source requirements
Every line must show the fact id, the document and its date,
and the exact source quote.

## Flags for review
- Dose with no frequency.
- Dose with no start date.
- Two different doses for the same medicine with no clear end.
- Allergy that matches a current medicine.