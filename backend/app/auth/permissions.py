PERMISSIONS = {
    "view_residents": {"manager", "nurse", "caregiver"},
    "create_resident": {"manager", "nurse"},
    "upload_file": {"manager", "nurse"},
    "extract_facts": {"manager", "nurse"},
    "review_facts": {"manager", "nurse"},
}


def can(role: str, action: str) -> bool:
    return role in PERMISSIONS.get(action, set())