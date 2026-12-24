"""Offline JSON Schema checks. Schemas contain no external references."""
import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=32)
def validator(kind):
    if kind not in {'document', 'law', 'provision', 'amendment', 'case', 'decision', 'timeline', 'claim', 'citation', 'relationship', 'term', 'court', 'sanction', 'statistic', 'qa', 'conflict'}:
        raise ValueError('unknown_schema')
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise ValueError('jsonschema_dependency_missing') from exc
    schema = json.loads((Path(__file__).parent / 'schemas' / (kind + '.json')).read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def valid(kind, record):
    return validator(kind).is_valid(record)
