# Temporal Graph Exploration – Ticket 5

Goal: choose how the Knowledge Graph stores facts that change over time, and prove the chosen model with three queries on sample data.

---

## 1. Two kinds of time

Every fact needs two timestamps, because they answer different questions.

| Time | Meaning | Example |
|---|---|---|
| **Valid time** | When the fact was true in real life | Amlodipine 10 mg was prescribed from 10 Dec |
| **Transaction time** | When our system recorded it | The 10 mg dose was entered into the system on 10 Dec, 10:00 |

Why both matter: a dose written on a paper record on 3 Dec may only be entered on 12 Dec. Valid time says it applied from 3 Dec. Transaction time says we knew it on 12 Dec. A "what did we know on 5 Dec?" question needs transaction time. A "what dose applied on 5 Dec?" question needs valid time.

The Core Ontology (bitemporal strategy) uses both, so the model must too.

---

## 2. Three modelling options

### Option A: time properties on the relationship

```
(Resident)-[:TAKES_MEDICINE {dose:'5 mg', valid_from, valid_to}]->(Medication)
```

- Simple, few nodes.
- Weak point: no place to store the source document, the verification status or the extraction confidence per fact without making the relationship very heavy.
- Weak point: a second fact about the same relationship (a dose and a frequency) needs more relationships between the same two nodes.
- Relationship properties are hard to link to other facts, such as "this fact supersedes that one".

### Option B: versioned state nodes

```
(Resident)-[:HAS_STATE]->(Medication {version 1}) -[:NEXT]-> (Medication {version 2})
```

- Each change creates a new version node linked in a chain.
- Works for history, but the medicine node is mixed with its version data.
- Hard to say which value a fact came from, because the state node is the fact.

### Option C: fact nodes (chosen)

```
(Resident)-[:HAS_FACT]->(Fact {predicate, value, valid_from, valid_to,
                               recorded_at, verification, ontology_version})
(Fact)-[:ABOUT]->(Medication | HealthCondition | Allergy)
(Fact)-[:FROM]->(Document)
(NewFact)-[:SUPERSEDES]->(OldFact)
```

- Each fact is its own node, so it can hold its own source, verification and version.
- `SUPERSEDES` records the change without deleting anything.
- The medicine node stays a simple identity ("Amlodipine") and does not change.
- Works for all three ontology needs: current state, point-in-time, and history.

**Decision: Option C.**

Reasons:
1. Every fact needs provenance and verification (ticket rules), which Option A cannot hold cleanly.
2. Approval happens per fact, so each fact must be a separate object that a nurse can accept or reject.
3. Supersession must be explicit, which Option C gives directly.

---

## 3. Rules for the chosen model

- A new value creates a new Fact node. The old one gets `valid_to` set. No Fact is deleted.
- Current state: facts with `valid_to IS NULL` and `verification = 'verified'`.
- Point in time: facts with `valid_from <= date` and (`valid_to IS NULL` or `valid_to > date`), verified only.
- Unknown dates are stored as null, never invented.
- Candidate (unverified) facts are never written to Neo4j. Only approved facts are written (Ticket 8).

---

## 4. Semantica's temporal features (for comparison, not used yet)

Semantica offers bi-temporal facts, point-in-time snapshots (`state_at`), and time-aware truth maintenance.

Our Option C already covers the same questions with plain Cypher. Using Semantica's temporal layer now would mean two temporal stores (ours in Neo4j, its own inside Semantica), which can drift apart. We keep Neo4j as the only store of facts. Semantica can be tested later as a read-only check.

---

## 5. Sample data to load in Neo4j Browser

Use a **test** database. This script creates one resident, one medicine, one document, and two doses of the same medicine: 5 mg (superseded) and 10 mg (current).

First, clear any old test data (only run this on the POC test database):

```cypher
MATCH (n) DETACH DELETE n
```

Then load the sample:

```cypher
MERGE (r:Resident {id: 'res-001'})
  ON CREATE SET r.name = 'Lakshmi Devi'
MERGE (m:Medication {normalised_name: 'amlodipine'})
  ON CREATE SET m.name = 'Amlodipine'
MERGE (d:Document {id: 'doc-001'})
  ON CREATE SET d.excerpt = 'Amlodipine 5 mg started; increased to 10 mg on 10 Dec', d.page = 1

CREATE (f1:Fact {
    id: 'fact-001', predicate: 'dose', value: '5 mg',
    valid_from: datetime('2026-12-01T09:00:00Z'),
    valid_to:   datetime('2026-12-10T09:00:00Z'),
    recorded_at: datetime('2026-12-01T10:00:00Z'),
    verification: 'verified', ontology_version: '1.0.0'})

CREATE (f2:Fact {
    id: 'fact-002', predicate: 'dose', value: '10 mg',
    valid_from: datetime('2026-12-10T09:00:00Z'),
    valid_to:   null,
    recorded_at: datetime('2026-12-10T10:00:00Z'),
    verification: 'verified', ontology_version: '1.0.0'})

CREATE (r)-[:HAS_FACT]->(f1)
CREATE (r)-[:HAS_FACT]->(f2)
CREATE (f1)-[:ABOUT]->(m)
CREATE (f2)-[:ABOUT]->(m)
CREATE (f1)-[:FROM]->(d)
CREATE (f2)-[:FROM]->(d)
CREATE (f2)-[:SUPERSEDES]->(f1)
```

Expected: 3 nodes for Resident, Medication and Document, plus 2 Fact nodes, with 7 relationships created.

Check it loaded:

```cypher
MATCH (r:Resident {id: 'res-001'})-[:HAS_FACT]->(f:Fact)
RETURN f.id, f.value, f.valid_from, f.valid_to
ORDER BY f.valid_from
```

Expected: two rows, `fact-001` (5 mg) and `fact-002` (10 mg).

---

## 6. The three queries (Ticket 5 core)

### Query 1: current state (T5.4)

```cypher
MATCH (r:Resident {id: 'res-001'})-[:HAS_FACT]->(f:Fact)
WHERE f.valid_to IS NULL AND f.verification = 'verified'
RETURN f.predicate AS predicate, f.value AS value, f.valid_from AS since
```

Expected: one row, `dose`, `10 mg`.

### Query 2: point in time (T5.5)

Change the date in the first line to check different points.

```cypher
WITH datetime('2026-12-05T12:00:00Z') AS asOf
MATCH (r:Resident {id: 'res-001'})-[:HAS_FACT]->(f:Fact)
WHERE f.valid_from <= asOf
  AND (f.valid_to IS NULL OR f.valid_to > asOf)
  AND f.verification = 'verified'
RETURN f.predicate AS predicate, f.value AS value
```

Expected with 5 Dec: `5 mg`.
Change to `2026-12-15T12:00:00Z`. Expected: `10 mg`.

### Query 3: full history (T5.6)

```cypher
MATCH (r:Resident {id: 'res-001'})-[:HAS_FACT]->(f:Fact {predicate: 'dose'})
OPTIONAL MATCH (f)-[:SUPERSEDES]->(old:Fact)
RETURN f.value AS value, f.valid_from AS from, f.valid_to AS to,
       old.value AS replaced
ORDER BY f.valid_from
```

Expected: two rows. `5 mg` (to 10 Dec, replaced nothing), then `10 mg` (open, replaced `5 mg`).

---

## 7. Checks for the Ticket 5 tests

| Test | What to do | Pass when |
|---|---|---|
| T5.1 | Run `python test_neo4j.py` | Prints `Neo4j is running` (done) |
| T5.2 | Stop Neo4j, start backend | Clear connection error, no crash loop |
| T5.3 | Run sample load, then the check query | 2 facts, 1 supersession chain |
| T5.4 | Query 1 | Only `10 mg` |
| T5.5 | Query 2 with 5 Dec | `5 mg` |
| T5.6 | Query 3 | Both doses in order |
| T5.7 | Create a Fact with an existing id (`fact-001`) | Rejected by a unique constraint (add constraint first, see below) |
| T5.8 | Restart Neo4j, run Query 1 | Same result |

Add the constraints before T5.7:

```cypher
CREATE CONSTRAINT resident_id IF NOT EXISTS FOR (r:Resident) REQUIRE r.id IS UNIQUE;
CREATE CONSTRAINT document_id IF NOT EXISTS FOR (d:Document) REQUIRE d.id IS UNIQUE;
CREATE CONSTRAINT fact_id IF NOT EXISTS FOR (f:Fact) REQUIRE f.id IS UNIQUE;
```

Then T5.7 is:

```cypher
CREATE (:Fact {id: 'fact-001', predicate: 'dose', value: 'duplicate'})
```

Expected: error about a constraint violation. Nothing is created.

---

## 8. Open questions for the team

1. Should `Medication` identity be the normalised name only, or also include the strength? (For example, "Amlodipine 5 mg" and "Amlodipine 10 mg" are the same medicine with different doses.) Current proposal: identity is the medicine name; strength and dose are facts.
2. Should `valid_to` be set automatically when a new fact supersedes the old one, or only when a nurse confirms the change? Current proposal: automatically, because the new fact carries the date.
3. Are dates recorded as date only (no time) for paper-based sources? If so, `valid_from` will be stored as midnight UTC, and the note must say the time is unknown.