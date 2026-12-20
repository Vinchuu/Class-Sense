"""Selection state for a lecture roster. Pending registrations stay outside recognition."""
from collections import Counter


class RosterSelection:
    def __init__(self, records, available, labels, saved):
        available = set(available)
        self.keys = [k for k in records if k in available] + sorted(available - records.keys())
        self.original = set(saved)
        self.unavailable = self.original - available
        self.chosen = self.original & available
        self.groups = {k: student.division for k,student in records.items()}
        self.divisions = sorted(set(self.groups.values()))
        self.pending = Counter(self.groups[k] for k in records if k not in available)
        self.labels = {k: labels.get(k,records[k].label if k in records else k.replace("_"," ")) for k in self.keys}
        self.searchable = {k: label.casefold() for k,label in self.labels.items()}

    def visible(self, query="", division=None, only_selected=False):
        words = query.casefold().split()
        return [key for key in self.keys
                if (division is None or self.groups.get(key)==division)
                and (not only_selected or key in self.chosen)
                and all(word in self.searchable[key] for word in words)]

    def summary(self, visible, division=None):
        hidden = len(self.chosen.difference(visible))
        pending = sum(self.pending.values()) if division is None else self.pending[division]
        parts = [f"{len(visible)} shown", f"{hidden} selected outside view"]
        if pending:
            parts.append(f"{pending} awaiting photos")
        if self.unavailable:
            parts.append(f"{len(self.unavailable)} unavailable")
        return "   ·   ".join(parts)

    def selected(self):
        return [k for k in self.keys if k in self.chosen]
