"""Local, source-scoped extraction. A mention is not evidence of eligibility."""
import json
import re
from pathlib import Path

RULES = json.loads((Path(__file__).resolve().parents[2] / "data/scheme_rules.json").read_text())
SCHEMA = """
CREATE TABLE candidate_mentions (
    source TEXT NOT NULL REFERENCES documents(source),
    page INTEGER NOT NULL, name TEXT NOT NULL,
    PRIMARY KEY(source,page,name)
);
CREATE TABLE entities (
    name TEXT PRIMARY KEY COLLATE NOCASE
);
CREATE TABLE scheme_metadata (
    source TEXT NOT NULL REFERENCES documents(source),
    umbrella TEXT NOT NULL REFERENCES entities(name),
    parent TEXT REFERENCES entities(name),
    name TEXT NOT NULL REFERENCES entities(name),
    level TEXT NOT NULL CHECK(level IN ('primary','component','reference')),
    page INTEGER NOT NULL, evidence TEXT NOT NULL, method TEXT NOT NULL,
    tags TEXT NOT NULL, review_required INTEGER NOT NULL DEFAULT 1,
    CHECK((level='primary' AND parent IS NULL AND umbrella=name)
          OR (level!='primary' AND parent IS NOT NULL AND name!=parent)),
    PRIMARY KEY(source,umbrella,name)
);
CREATE INDEX scheme_parent ON scheme_metadata(parent,level);
CREATE INDEX scheme_name ON scheme_metadata(name);
CREATE VIEW primary_schemes AS SELECT * FROM scheme_metadata WHERE level='primary';
CREATE VIEW scheme_components AS SELECT * FROM scheme_metadata WHERE level='component';
CREATE VIEW referenced_schemes AS SELECT * FROM scheme_metadata WHERE level='reference';
"""
MENTION = re.compile(
    r"\b(?:[A-Z][a-zA-Z-]+ (?:of |for |and )?){2,7}"
    r"(?:Scheme|Yojana|Abhiyan|Mission|Programme|Initiative|Fund)\b"
)


# Scope detection to named labels and list markers, not arbitrary prose.
LABEL = re.compile(r"^(?:primary (?:scheme|programme)|umbrella scheme|scheme name|scheme|title)\s*:\s*(.+)", re.I)
SECTION = re.compile(
    r"^(?:(?:the |its )?(?:scheme |programme )?(?:has |includes |comprises )?(?:\d+ )?)?"
    r"(?P<label>sub[- ]?schemes?|components?|initiatives?|verticals?|"
    r"(?:referenced|related|linked|other) (?:schemes?|programmes?)|references?|"
    r"convergence with|linked to)\s*(?::|[-–] |include[s]? |are )\s*(.*)$", re.I)
TITLE = re.compile(r"([A-Z][\w-]*(?: (?:[A-Z][\w-]*|of|and|for)){0,10} "
                   r"(?:Scheme|Mission|Programme|Yojana|Abhiyan|Act|Initiative|Policy|Fund)"
                   r"(?: \d+(?:\.\d+)?)?)", re.I)
BULLET = re.compile(r"^(?:[-•*]|\(?\d+[.)]|\(?[a-zivx]+[.)])\s+", re.I)
HINTS = {
    "individual": r"individuals?|citizens?|persons?", "household": r"households?|families",
    "group": r"communities|groups?|tribes?", "industry": r"industry|industries|industrial",
    "sector": r"sectors?", "business": r"businesses|business|entrepreneurs?|enterprises?|msmes?",
    "youth": r"youths?|young people", "women": r"women|girls", "urban": "urban",
    "rural": "rural", "farmer": r"farmers?", "disability": "disabilities|disability",
    "housing": "housing", "employment": "employment", "skill": "skills?",
}


def normalize(text):
    return " ".join(text.split())


def locate(pages, names):
    for alias in dict.fromkeys(names):
        token = re.compile(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", re.I)
        for page, text in pages:
            match = token.search(text)
            if match:
                return page, text[max(0, match.start()-65):match.end()+95]
    return None


def titles(lines):
    for line in lines[:12]:
        label = LABEL.match(line)
        if label:
            return label[1].split(". ")[0].strip(" .")
    for line in lines[:8]:
        match = TITLE.fullmatch(re.sub(r"^(?:guidelines for|operational guidelines for) ", "", line, flags=re.I))
        if match:
            return match[1]
    return None


def relationships(lines):
    section = None
    for page, line in lines:
        line = re.sub(r"^(?:this|the) (?:programme|scheme|mission) (?:includes|comprises|contains) (?:the following )?", "Components: ", line, flags=re.I)
        line = re.sub(r"^(?:this|the) (?:programme|scheme|mission) (?:is linked to|converges with|references) ", "References: ", line, flags=re.I)
        match = SECTION.match(line)
        if match:
            section = "component" if re.match("sub|component|initiative|vertical", match["label"], re.I) else "reference"
            value = match[2]
        elif section and BULLET.match(line):
            value = line
        else:
            section = None
            continue
        for item in re.split(r"[,;•]|\s+and\s+", value):
            name = BULLET.sub("", item).split(". ")[0].strip(" .:-")
            if not item.endswith("-") and 3 <= len(name) <= 95 and name[0].isupper() and "..." not in name and len(name.split()) <= 10:
                yield section, name, page, line[:350]


def extract(db, source, lines):
    """Use known aliases with a page anchor, else detect new headings and explicit lists."""
    pages = db.execute("SELECT page,body FROM pages WHERE source=? ORDER BY page", (source,)).fetchall()
    db.executemany("INSERT INTO candidate_mentions VALUES (?,?,?)",
                   ((source,page,name) for page,text in pages for name in sorted(set(MENTION.findall(text)))))
    full_text = " ".join(t for _, t in pages).casefold()

    def find(names):
        return locate(pages, [n for n in names if n.casefold() in full_text])

    prefix = source.split("_", 1)[0]
    heading = titles([line for _, line in lines[:12]])
    first_line = lines[0][1].casefold()
    if not any(first_line == alias.casefold() for name, (_, *aliases) in RULES["primary"].items()
               for alias in [name, *aliases]):
        first_line = (heading or first_line).casefold()
    roots = {}
    mentioned = {}
    for name, (ids, *aliases) in RULES["primary"].items():
        hit = find([name, *aliases])
        if hit:
            if prefix in ids.split(",") or any(
                alias.casefold() == first_line for alias in [name, *aliases]
            ):
                roots[name] = (*hit, "alias")
            elif name == "PMGSY-IV" and "pmgsy-iv" not in hit[1].lower():
                mentioned["Pradhan Mantri Gram Sadak Yojana"] = hit
            elif name != "NALSA Free Legal Services Regulations" or "regulations" in hit[1].lower():
                mentioned[name] = hit
    if not roots:
        title = heading
        if title:
            hit = locate(pages, [title])
            if hit:
                roots[title] = (*hit, "heading")
    if not roots:
        # Preserve provenance without pretending an unknown document is a scheme.
        return
    for name in RULES["references"]:
        hit = find([name])
        if hit:
            mentioned[name] = hit
    tagged = db.execute("SELECT name,tags FROM schemes WHERE source=?", (source,)).fetchall()

    def save(root, parent, name, level, page, evidence, method):
        if not name or len(name) > 160 or (parent and name.casefold() == root.casefold()):
            return
        tags = next((t for n,t in tagged if n.split(" / ")[-1].casefold() == name.casefold()
                     or n.casefold() == name.casefold()), None)
        if not tags:
            tags = " ".join(tag for tag, expr in HINTS.items()
                            if re.search(r"\b(?:" + expr + r")\b", evidence, re.I))
        db.execute("INSERT OR IGNORE INTO entities VALUES (?)", (name,))
        db.execute("""INSERT INTO scheme_metadata
            (source,umbrella,parent,name,level,page,evidence,method,tags)
            VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                   (source,root,parent,name,level,page,evidence,method,tags))

    for root, (page, evidence, method) in roots.items():
        save(root, None, root, "primary", page, evidence, method)
        queue = [root]
        visited = set()
        while queue:
            parent = queue.pop()
            if parent in visited:
                continue
            visited.add(parent)
            for child, aliases in RULES["components"].get(parent, {}).items():
                hit = find([child, *aliases])
                if hit:
                    save(root, parent, child, "component", *hit, "anchored_rule")
                    queue.append(child)

    # Do not assign ambiguous links to both parents in a joint publication.
    if len(roots) == 1:
        root = next(iter(roots))
        for level, name, page, line in relationships(lines):
            save(root, root, name, level, page, line, "explicit_list")
        for name, hit in mentioned.items():
            save(root, root, name, "reference", *hit, "mention")
