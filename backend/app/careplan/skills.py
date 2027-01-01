# app/careplan/skills.py
"""
Reads care plan skill files from care_plan_templates/.

  shared/general_instructions.md   rules for every plan
  shared/output_format.md          the plan layout
  categories/<name>.md             one care category. Its "Information to retrieve"
                                   names the ontology types it reads.

Adding a category = adding one file. No code change.
"""
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "care_plan_templates"
SHARED_NAMES = ("general_instructions", "output_format")
CATEGORY_HEADINGS = (
    "## Objective",
    "## Information to retrieve",
    "## Rules",
    "## Source requirements",
    "## Flags for review",
)
VERSION_RE = re.compile(r"^Version:\s*(\d+\.\d+(?:\.\d+)?)\s*$", re.MULTILINE)
SOURCE_LINE_RE = re.compile(r"^-\s*(Primary|Constraint|Context)\s*:\s*(.+)$", re.IGNORECASE)
TITLE_RE = re.compile(r"^# (.+)$", re.MULTILINE)


def parse_title(content: str) -> str | None:
    m = TITLE_RE.search(content)
    return m.group(1).strip() if m else None


def parse_sources(content: str) -> list[dict]:
    """
    Reads the 'Information to retrieve' section.
    '- Primary: Allergy (recorded allergies, shown as context)' -> one source, type Allergy.
    '- Primary: MedicationPrescription, Medication (doses)'      -> two sources.
    Anything inside brackets is for the reader only and is removed first.
    """
    sources = []
    in_section = False
    for raw in content.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            in_section = line.lower() == "## information to retrieve"
            continue
        if not in_section:
            continue
        m = SOURCE_LINE_RE.match(line)
        if not m:
            continue
        role = m.group(1).lower()
        # remove every bracketed note first, so commas inside brackets do not split
        clean = re.sub(r"\([^)]*\)?", "", m.group(2))
        for token in clean.split(","):
            name = token.strip()
            if not name:
                continue
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
                continue
            sources.append({"role": role, "type": name})
    return sources


def types_for_retrieval(content: str) -> list[str]:
    seen = []
    for s in parse_sources(content):
        if s["type"] not in seen:
            seen.append(s["type"])
    return seen


def validate(content: str, kind: str = "category", known_types=None, name: str = ""):
    errors = []
    match = VERSION_RE.search(content)
    version = match.group(1) if match else None
    if version is None:
        errors.append("Missing 'Version: x.y' line at the top")
    if parse_title(content) is None:
        errors.append("Missing title (a line starting with '# ')")

    if kind == "shared":
        if name not in SHARED_NAMES:
            errors.append(f"Shared file must be named one of: {', '.join(SHARED_NAMES)}")
        return version, errors

    for heading in CATEGORY_HEADINGS:
        if heading not in content:
            errors.append(f"Missing heading: {heading}")

    sources = parse_sources(content)
    if not any(s["role"] == "primary" for s in sources):
        errors.append("'Information to retrieve' needs at least one 'Primary:' line naming an ontology type")
    if known_types is not None:
        for s in sources:
            if s["type"] not in known_types:
                errors.append(f"Unknown ontology type in 'Information to retrieve': {s['type']}")
    return version, errors


@dataclass
class SkillFile:
    category: str          # file name without .md (medication, general_instructions, ...)
    kind: str              # "category" or "shared"
    path: str
    content: str
    content_hash: str
    version_label: str | None
    title: str | None
    errors: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


def load_skill(path: Path, kind: str, known_types, directory: Path) -> SkillFile:
    content = path.read_text(encoding="utf-8")
    version, errors = validate(content, kind=kind, known_types=known_types, name=path.stem)
    return SkillFile(
        category=path.stem,
        kind=kind,
        path=str(path.relative_to(directory.parent)),
        content=content,
        content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        version_label=version,
        title=parse_title(content),
        errors=errors,
    )


def load_all(known_types=None, directory=None) -> list[SkillFile]:
    directory = Path(directory) if directory else TEMPLATE_DIR
    out = []
    shared = directory / "shared"
    if shared.exists():
        out += [load_skill(p, "shared", None, directory) for p in sorted(shared.glob("*.md"))]
    cats = directory / "categories"
    if cats.exists():
        out += [load_skill(p, "category", known_types, directory) for p in sorted(cats.glob("*.md"))]
    return out