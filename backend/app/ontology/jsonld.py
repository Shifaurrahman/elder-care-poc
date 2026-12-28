import json
from pathlib import Path

CONTEXT = {
    "ec": "http://example.org/elder-care#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}


class JsonLdError(ValueError):
    pass


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _local(ref) -> str:
    """'ec:Medication' or {'@id': 'ec:Medication'} -> 'Medication'."""
    if isinstance(ref, dict):
        ref = ref.get("@id")
    if not isinstance(ref, str) or not ref:
        raise JsonLdError(f"Expected a reference such as 'ec:Name', got {ref!r}")
    return ref.split(":", 1)[1] if ":" in ref else ref


def _local_term(text) -> str:
    """'Age' or 'ec:Age' -> 'Age'."""
    if not isinstance(text, str) or not text:
        raise JsonLdError("term is missing ec:term")
    return text.split(":", 1)[1] if ":" in text else text


def read_jsonld(path: Path) -> dict:
    """Read a JSON-LD ontology and return the internal model the app uses."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise JsonLdError(f"not valid JSON: {e}")
    if not isinstance(doc, dict) or "@graph" not in doc:
        raise JsonLdError("missing '@graph' (expected a JSON-LD ontology)")

    header = next(
        (n for n in doc["@graph"] if "owl:Ontology" in _as_list(n.get("@type"))), None
    )
    if header is None:
        raise JsonLdError("missing owl:Ontology header node in @graph")

    version = header.get("owl:versionInfo")
    if not version:
        raise JsonLdError("missing owl:versionInfo")

    classes: dict[str, dict] = {}
    attributes: list[tuple[str, str, dict]] = []
    relations: list[dict] = []

    for node in doc["@graph"]:
        kinds = _as_list(node.get("@type"))

        if "owl:Class" in kinds:
            entry: dict = {"attributes": {}}
            if node.get("rdfs:comment"):
                entry["description"] = node["rdfs:comment"]
            if node.get("rdfs:subClassOf"):
                entry["extends"] = _local(node["rdfs:subClassOf"])
            if node.get("ec:temporal"):
                entry["temporal"] = True
            if node.get("ec:abstract"):
                entry["abstract"] = True
            classes[_local(node.get("@id"))] = entry

        elif "owl:DatatypeProperty" in kinds:
            label = node.get("rdfs:label")
            if not label:
                raise JsonLdError(f"Attribute {node.get('@id')} has no rdfs:label")
            rule = {
                "type": node.get("ec:valueType", "any"),
                "required": bool(node.get("ec:required")),
                "graphKey": bool(node.get("ec:graphKey")),
            }
            attributes.append((_local(node.get("rdfs:domain")), label, rule))

        elif "owl:ObjectProperty" in kinds:
            rel = {
                "name": _local(node.get("@id")),
                "source": _local(node.get("rdfs:domain")),
                "target": _local(node.get("rdfs:range")),
            }
            if node.get("ec:temporal"):
                rel["temporal"] = True
            relations.append(rel)

    required_fields: dict[str, list[str]] = {}
    for domain, name, rule in attributes:
        if domain not in classes:
            raise JsonLdError(f"Attribute '{name}' belongs to unknown class '{domain}'")
        classes[domain]["attributes"][name] = rule
        if rule["required"]:
            required_fields.setdefault(domain, []).append(name)

    type_rules = []
    for r in _as_list(header.get("ec:typeRule")):
        if not isinstance(r, dict):
            raise JsonLdError("type rule must be an object")
        mode = r.get("ec:mode")
        if mode not in ("blocked", "override"):
            raise JsonLdError(f"type rule for '{r.get('ec:term')}' has invalid mode {mode!r}")
        type_rules.append({
            "term": _local_term(r.get("ec:term")),
            "mode": mode,
            "reason": r.get("rdfs:comment", ""),
        })

    vocabulary = []
    for v in _as_list(header.get("ec:valueVocabulary")):
        if not isinstance(v, dict):
            raise JsonLdError("value vocabulary entry must be an object")
        vocabulary.append({
            "term": _local_term(v.get("ec:term")),
            "reason": v.get("rdfs:comment", ""),
        })

    return {
        "ontology": {
            "id": header.get("@id", ""),
            "name": header.get("rdfs:label", "Unnamed ontology"),
            "version": version,
            "status": header.get("ec:status", "unknown"),
            "description": header.get("rdfs:comment", ""),
        },
        "entityTypes": classes,
        "relationshipTypes": relations,
        "requiredFields": required_fields,
        "typeRules": type_rules,
        "valueVocabulary": vocabulary,
    }


def to_jsonld(onto: dict) -> dict:
    """Write the internal model back out as JSON-LD."""
    meta = onto["ontology"]
    required = onto.get("requiredFields", {})
    graph: list[dict] = []

    header = {
        "@id": "ec:ontology",
        "@type": "owl:Ontology",
        "rdfs:label": meta.get("name", ""),
        "owl:versionInfo": meta["version"],
        "ec:status": meta.get("status", "draft"),
    }
    if meta.get("description"):
        header["rdfs:comment"] = meta["description"]
    if onto.get("typeRules"):
        header["ec:typeRule"] = [
            {"ec:term": r["term"], "ec:mode": r["mode"], "rdfs:comment": r.get("reason", "")}
            for r in onto["typeRules"]
        ]
    if onto.get("valueVocabulary"):
        header["ec:valueVocabulary"] = [
            {"ec:term": v["term"], "rdfs:comment": v.get("reason", "")}
            for v in onto["valueVocabulary"]
        ]
    graph.append(header)

    for name, spec in onto["entityTypes"].items():
        node = {"@id": f"ec:{name}", "@type": "owl:Class", "rdfs:label": name}
        if spec.get("description"):
            node["rdfs:comment"] = spec["description"]
        if spec.get("extends"):
            node["rdfs:subClassOf"] = {"@id": f"ec:{spec['extends']}"}
        if spec.get("temporal"):
            node["ec:temporal"] = True
        if spec.get("abstract"):
            node["ec:abstract"] = True
        graph.append(node)

    for name, spec in onto["entityTypes"].items():
        for attr, rule in spec.get("attributes", {}).items():
            if isinstance(rule, str):
                value_type, is_required, is_key = rule, False, False
            else:
                value_type = rule.get("type", "any")
                is_required = bool(rule.get("required"))
                is_key = bool(rule.get("graphKey"))
            is_required = is_required or attr in required.get(name, [])
            node = {
                "@id": f"ec:{name}.{attr}",
                "@type": "owl:DatatypeProperty",
                "rdfs:label": attr,
                "rdfs:domain": {"@id": f"ec:{name}"},
                "ec:valueType": value_type,
            }
            if is_required:
                node["ec:required"] = True
            if is_key:
                node["ec:graphKey"] = True
            graph.append(node)

    for rel in onto["relationshipTypes"]:
        node = {
            "@id": f"ec:{rel['name']}",
            "@type": "owl:ObjectProperty",
            "rdfs:label": rel["name"],
            "rdfs:domain": {"@id": f"ec:{rel['source']}"},
            "rdfs:range": {"@id": f"ec:{rel['target']}"},
        }
        if rel.get("temporal"):
            node["ec:temporal"] = True
        graph.append(node)

    return {"@context": CONTEXT, "@graph": graph}