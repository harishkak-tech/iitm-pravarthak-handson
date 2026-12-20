"""Document-scoped evidence recovery. Always return text copied from an indexed page."""
from collections import defaultdict
import re

from .scheme_metadata import normalize


_PRINT = str.maketrans({
    **{c: "-" for c in "‐‑‒–—"},
    **{c: "'" for c in "‘’"},
    **{c: '"' for c in "“”"},
})


def key(text):
    return normalize(text).translate(_PRINT).casefold()


def mentions(text, name):
    return bool(re.search(r"(?<!\w)" + re.escape(key(name)) + r"(?!\w)", key(text)))


class DocumentEvidence:
    def __init__(self, pages, names, roots):
        self.pages = dict(pages)
        # One-to-one substitutions preserve offsets in the original page.
        self.printed = {n: text.translate(_PRINT) for n, text in pages}
        self.names = {}
        for name in names:
            self.names.setdefault(key(name), name)
        self.aliases = defaultdict(dict)
        definitions = defaultdict(dict)
        # Require a printed long form followed immediately by its acronym.
        # A model-provided alias alone cannot establish a link.
        for number, text in self.printed.items():
            for match in re.finditer(r"\(([A-Z][A-Z0-9-]{1,19})\)", text):
                alias = match[1]
                offset = max(0, match.start()-162)
                prefix = text[offset:match.start()].rstrip()
                letters = alias.replace("-", "")
                words = list(re.finditer(r"\w+", prefix))[-len(letters):]
                if len(letters) < 2 or "".join(w[0][0].upper() for w in words) != letters:
                    continue
                start = offset + words[0].start()
                phrase = key(prefix[words[0].start():])
                # Count competing expansions even when the model omitted one.
                quote = self.pages[number][start:match.end()]
                definitions[key(alias)].setdefault(phrase, (alias, number, quote))
        self.ambiguous = set()
        for short, options in definitions.items():
            if len(options) != 1:
                self.ambiguous.add(short)
                continue
            phrase, = options
            name = self.names.get(phrase)
            if not name:
                continue
            if short in roots:
                # Some anchored rules already use the abbreviation as primary ID.
                canonical = roots[short]
                _, number, quote = options[phrase]
                self.names[key(name)] = canonical
                self.aliases[canonical][key(name)] = (name, number, quote)
                continue
            self.aliases[name][short] = options[phrase]
            self.names[short] = name

    def resolve(self, name):
        return self.names.get(key(name), name)

    def recover(self, item, *, pinned=False):
        name = self.resolve(item.name)
        if key(item.name) in self.ambiguous:
            return None
        quote = normalize(item.evidence).translate(_PRINT)
        if pinned:
            # Keep each ID on its original page.
            if item.evidence in self.pages.get(item.page, "") and self.identifies(item.evidence, name):
                return item
            return None
        # Do not accept a partial word, an edited amount, or a paraphrase.
        pattern = re.compile((r"(?<!\w)" if quote[0].isalnum() else "") +
                             re.escape(quote) + (r"(?!\w)" if quote[-1].isalnum() else ""), re.I)
        match = pattern.search(self.printed.get(item.page, ""))
        if match:
            number = item.page
        else:
            # Only relocate a substantial quote with a single possible page.
            if len(quote) < 24:
                return None
            hits = [(n, m) for n, text in self.printed.items() if (m := pattern.search(text))]
            if len(hits) != 1:
                return None
            (number, match), = hits
        evidence = self.pages[number][match.start():match.end()]
        if self.identifies(evidence, name):
            return item.model_copy(update={"page": number, "evidence": evidence})
        return None

    def identifies(self, evidence, name):
        for term in [name, *(a for a, _, _ in self.aliases.get(name, {}).values())]:
            if term.isupper() and " " not in term:
                # Short acronyms like IT must not match an ordinary word.
                found = re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", evidence)
            else:
                found = mentions(evidence, term)
            if found:
                return True
        return False
