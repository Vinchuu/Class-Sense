"""Selection state for a lecture roster. Pending registrations stay outside recognition."""
from collections import Counter, deque


def register_query(text):
    """Split free text, exact rolls and exact divisions across all roster screens."""
    terms = text.casefold().split()
    return (tuple(t for t in terms if not t.startswith(("=", "@"))),
            tuple(t[1:] for t in terms if t.startswith("=")),
            tuple(t[1:] for t in terms if t.startswith("@")))


review_query = register_query


def matches_register(label, roll, query, division=None):
    words, rolls, divisions = query
    if rolls and (not roll or any(t != roll.casefold() for t in rolls)):
        return False
    if divisions and (not division or any(t != division.casefold() for t in divisions)):
        return False
    return all(word in label for word in words)


def review_match(label, query):
    words, rolls, divisions = query
    label = label.casefold()
    if not all(word in label for word in words):
        return False
    if not rolls and not divisions:
        return True
    # Registered labels use "division / roll   name". Never infer an exact
    # identity from the name or from an unstructured legacy label.
    identity, gap, _ = label.partition("   ")
    division, sep, roll = identity.partition(" / ")
    return bool(gap and sep and roll and division and " / " not in roll
                and all(t == roll for t in rolls) and all(t == division for t in divisions))


def division_summary(records, selected):
    counts = Counter(records[key].division if key in records else "Legacy" for key in selected)
    groups = sorted(counts)
    parts = [f"{name} ({counts[name]})" for name in groups[:4]]
    if len(groups) > 4:
        parts.append(f"+{len(groups)-4} more divisions")
    return "   ·   ".join(parts)


class RosterSelection:
    def __init__(self, records, available, labels, saved):
        available = set(available)
        self.keys = [k for k in records if k in available] + sorted(available - records.keys())
        self.available = available
        self.undo_stack = deque(maxlen=100)
        self.redo_stack = deque(maxlen=100)
        self.original = set(saved)
        self.unavailable = self.original - available
        self.chosen = self.original & available
        self.rolls = {k: s.roll for k, s in records.items()}
        self.groups = {k: student.division for k,student in records.items()}
        self.divisions = sorted(set(self.groups.values()))
        self.pending = Counter(self.groups[k] for k in records if k not in available)
        self.labels = {k: labels.get(k,records[k].label if k in records else k.replace("_"," ")) for k in self.keys}
        self.searchable = {k: label.casefold() for k,label in self.labels.items()}

    def replace(self, keys):
        # Store only changed IDs. Toggling the same set undoes or redoes a batch.
        changed = self.chosen ^ self.available.intersection(keys)
        if changed:
            self.undo_stack.append(changed)
            self.redo_stack.clear()
            self.chosen.symmetric_difference_update(changed)
        return changed

    def undo(self, *, redo=False):
        source, target = self.undo_stack, self.redo_stack
        if redo:
            source, target = target, source
        if not source:
            return set()
        changed = source.pop()
        self.chosen.symmetric_difference_update(changed)
        target.append(changed)
        return changed

    def visible(self, query="", division=None, only_selected=False):
        terms = register_query(query)
        return [key for key in self.keys
                if (division is None or self.groups.get(key)==division)
                and (not only_selected or key in self.chosen)
                and matches_register(self.searchable[key], self.rolls.get(key), terms, self.groups.get(key))]

    def summary(self, visible, division=None):
        hidden = len(self.chosen.difference(visible))
        pending = sum(self.pending.values()) if division is None else self.pending[division]
        parts = [f"{len(visible)} shown", f"{hidden} selected outside view"]
        if pending:
            parts.append(f"{pending} awaiting photos")
        if self.unavailable:
            parts.append(f"{len(self.unavailable)} unavailable")
        return "   ·   ".join(parts)

    def changes(self):
        # Only count available removals here. Unavailable records have a separate warning.
        return len(self.chosen - self.original), len(self.original - self.unavailable - self.chosen)

    def selected(self):
        return [k for k in self.keys if k in self.chosen]
