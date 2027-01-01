Version: 1.0

# Diet Plan

## Objective
Describe the resident's recorded food preferences and dietary requirements,
and what care staff should know at mealtimes. Use records only.

## Information to retrieve
- Primary: Allergy (recorded allergies, shown as context)

## Include history
No

## Generation
Mode: records only
Maximum items: 8

## Rules
- Do not recommend calorie, nutrient or supplement targets.
- Do not invent food allergies or dietary restrictions.
- Show each recorded allergy as context only. It is not a dietary instruction.
- If a food preference conflicts with a recorded allergy or restriction,
  show both as a conflict for the care team. Do not resolve it.

## Source requirements
Every line must show the fact id, the document and its date,
and the exact source quote.

## Flags for review
- No dietary requirement is recorded.
- No food preference is recorded.
- The dietary type is not yet in the active ontology. Dietary facts stay
  in review until it is approved.