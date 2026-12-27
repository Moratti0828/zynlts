"""Canonical bank fields shared by the grader and the independent corpus checks."""
import unicodedata

DIMENSIONS = ("D1", "D2", "D3", "D4", "D5")


def exact_text(value):
    # Preserve negation, order, punctuation, signs and units. No bag-of-words.
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def unique_fields(pairs):
    """Reject ambiguous JSON before a decoder silently keeps only the final value."""
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("JSON 对象含重复字段")
    return record
