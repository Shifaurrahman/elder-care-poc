PERMISSIONS = {
    "view_residents": {"manager", "nurse", "caregiver"},
    "create_resident": {"manager", "nurse"},
    "upload_file": {"manager", "nurse"},
    "extract_facts": {"manager", "nurse"},
    "review_facts": {"manager", "nurse"},
    "view_ontology": {"manager", "nurse", "caregiver"},
    "propose_amendment": {"manager", "nurse"},
    "approve_amendment": {"manager"},
    "activate_ontology": {"manager"},
    "reprocess_documents": {"manager"},
    "rebuild_graph": {"manager"},
    "manage_skills": {"manager"},
    "view_care_plan": {"manager", "nurse", "caregiver"},
    "generate_care_plan": {"manager", "nurse"},
    "review_care_plan": {"manager", "nurse"},
    "approve_care_plan": {"manager"},
}


def can(role: str, action: str) -> bool:
    return role in PERMISSIONS.get(action, set())