"""Deterministic W13 stub-router pattern. No tool names from retrieved content."""
import re
from pydantic import BaseModel

from .tools import Nearby, TOOLS
from .injection_defence import safe

ALIASES = dict(youths="youth", young="youth", industries="industry", businesses="business",
               companies="business", entrepreneurs="business", households="household",
               farmers="farmer", citizens="individual", individuals="individual",
               sectors="sector", groups="group", skills="skill", students="student", msmes="msme",
               **{"common man": "individual", "common people": "individual",
                  "section of society": "group", "sections of society": "group"})
TAGS = set("urban rural youth industry sector individual group household business organization "
           "farmer agriculture unemployed employment housing skill health women girls safety "
           "pension energy tribal water nutrition disability tourism sports vendor insurance "
           "msme logistics procurement student athlete unemployed culture distress empowerment".split())


class Step(BaseModel):
    tool: str
    args: dict
    confidence: float = 1.0


def route(question):
    q = question.lower().strip()
    link = re.fullmatch(r"(?:list )?(components|sub-schemes|references|linked schemes) (?:of |for |in )?(.+)", q.rstrip("?"))
    if link:
        level = "reference" if link[1] in ("references", "linked schemes") else "component"
        return Step(tool="discover_schemes", args={"terms": ["all"], "level": level, "umbrella": link[2]})
    if re.search(r"\b(nearby|nearest|near|locate)\b", q):
        service = next((x for x in Nearby.model_fields["service"].annotation.__args__ if x in q), None)
        pin = re.search(r"\b[1-9]\d{5}\b", q)
        if not service or not pin:
            raise ValueError("Specify a supported service and six-digit PIN.")
        return Step(tool="find_nearby_services", args={"service": service, "pin": pin[0]})
    if re.search(r"\b(latest|recent|web search|current|new notification)\b", q):
        return Step(tool="search_government_web", args={"query": question})
    if "%" in q or re.search(r"\b(calculate|percent)\b", q):
        match = re.fullmatch(r"(?:calculate\s+)?(\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+(?:inr\s*|₹)?(\d+(?:\.\d+)?)\??", q)
        if not match:
            raise ValueError("Supply an explicit rate and amount, e.g. 15% of 200000.")
        return Step(tool="calculate_benefit", args={"percent": match[1], "amount": match[2]})
    if q.startswith("discover ") or re.search(r"\b(schemes|programmes|programs)\b", q):
        if re.search(r"\bor\b", q):
            raise ValueError("Use separate discovery steps for alternatives, separated by a semicolon.")
        for word, tag in ALIASES.items():
            q = re.sub(r"\b" + word + r"\b", tag, q)
        words = re.findall("[a-z0-9]+", q)
        if q.startswith("discover "):
            terms = list(dict.fromkeys(words[1:]))
        else:
            terms = list(dict.fromkeys(w for w in words if w in TAGS))
        if not terms:
            if re.fullmatch(r"(?:list (?:down )?|show )?(?:all )?(?:indian government )?schemes(?: of (?:the )?indian government)?\??", q):
                terms = ["all"]
            else:
                raise ValueError("Use discover followed by keywords.")
        return Step(tool="discover_schemes", args={"terms": terms})
    return Step(tool="policy", args={"query": question}, confidence=0.5 if len(q.split()) < 3 else 1)


def plan(question):
    if not 1 <= len(question.strip()) <= 1000 or not safe(question):
        raise ValueError("Input blocked.")
    parts = re.split(r"\s*(?:;|\band then\b|\bthen\b|\band (?=calculate|find|search|list|check)\b)\s*", question, flags=re.I)
    if len(parts) > 5 or not all(parts):
        raise ValueError("Provide one to five steps.")
    steps = [route(p.strip()) for p in parts]
    for step in steps:
        TOOLS[step.tool].schema.model_validate(step.args)
    return steps
