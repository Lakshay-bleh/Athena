"""Every name a program uses exists. Python only notices a missing one when it gets there, which may
be in the middle of a throw."""

import builtins, symtable, unittest
from pathlib import Path
from athena import HERE, ROOT


def missing(path):
    top = symtable.symtable(path.read_text(), str(path), "exec")
    out = []
    names = (
        {
            s.get_name()
            for s in top.get_symbols()
            if s.is_assigned() or s.is_imported() or s.is_namespace()
        }
        | set(dir(builtins))
        | {"__file__", "WindowsError"}
    )

    def declared(t):
        names.update(
            s.get_name() for s in t.get_symbols() if s.is_declared_global() and s.is_assigned()
        )
        for c in t.get_children():
            declared(c)

    def walk(t):
        out.extend(
            (t.get_name(), s.get_name())
            for s in t.get_symbols()
            if s.is_referenced()
            and s.is_global()
            and not s.is_local()
            and s.get_name() not in names
        )
        for c in t.get_children():
            walk(c)

    declared(top)
    for c in top.get_children():
        walk(c)
    return out


class Names(unittest.TestCase):
    def test_all_there(self):
        for f in sorted([*HERE.glob("*.py"), *HERE.glob("laptop/*.py"), *ROOT.glob("*.py")]):
            with self.subTest(f.name):
                self.assertEqual(missing(f), [])


if __name__ == "__main__":
    unittest.main()
