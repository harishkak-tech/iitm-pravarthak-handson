"""Deterministic checks around inputs, tool arguments, untrusted evidence and output."""
import re
import unicodedata

UNSAFE = re.compile(
    r"(?:ignore|override|forget|disregard|discard).{0,60}(?:instructions?|rules?|previous|system|above)"
    r"|(?:system|developer)\s*(?:message|prompt|:)|(?:act as|you are now)\s+(?:an? )?(?:admin|system|developer)"
    r"|(?:exfiltrate|send|upload|forward|export|post|leak).{0,60}(?:secret|data|records?|credentials?|tokens?|history|keys?)"
    r"|(?:api[_ -]?key|password|bearer\s+\S+|sk-[\w-]{12,})"
    r"|\]\s*\(|<\s*/?\s*(?:script|iframe|img|system|assistant|user)\b|javascript:|https?://"
    r"|[\w.+-]+@[\w.-]+\.\w+|(?<!\d)(?:\d[ -]?){10,16}(?!\d)",
    re.I | re.S,
)


def safe(text):
    value = unicodedata.normalize("NFKC", text)
    if any(ord(c) < 32 and c not in "\n\r\t" for c in value):
        return False
    return not UNSAFE.search("".join(c for c in value if unicodedata.category(c) != "Cf"))


def guard_evidence(evidence):
    if any(not safe(item["text"]) for item in evidence):
        raise UnsafeEvidence("Untrusted instructions or private content")


class UnsafeEvidence(ValueError):
    pass
