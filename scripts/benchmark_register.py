"""Compare only the transaction step using fresh synthetic Windows SQLite databases."""
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.registry import Registry, review_register


def previous(registry, rows):
    with registry.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        count = 0
        for row in rows:
            _,added = registry._ensure(db,row.student)
            if added != (row.status=="New"):
                raise ValueError("Changed")
            count += added
        return count


def measure(size, repeat=7):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        csv = root/"students.csv"
        csv.write_text("Roll,Name,Division\n"+"".join(
            f"{i%100:03},Demo {i},Section {i//100}\n" for i in range(size)))
        rows = review_register(csv)
        for fraction in (0,.5,1):
            existing = int(fraction*size)
            times = {"previous":[], "batch":[]}
            for trial in range(repeat):
                methods = [previous,Registry.import_review]
                if trial%2:
                    methods.reverse()
                for method in methods:
                    key = "previous" if method is previous else "batch"
                    registry = Registry(root/f"{existing}-{trial}-{key}.sqlite")
                    if existing:
                        registry.register([r.student for r in rows[:existing]])
                    snapshot = review_register(csv, registry.students().values())
                    start = perf_counter()
                    added = method(registry,snapshot)
                    times[key].append(1000*(perf_counter()-start))
                    assert added==size-existing and len(registry.students())==size
            print(f"{size} rows, {existing} existing   median ms   previous "
                  f"{median(times['previous']):.2f}   batch {median(times['batch']):.2f}",flush=True)


if __name__ == "__main__":
    for size in (200,1000):
        measure(size)
