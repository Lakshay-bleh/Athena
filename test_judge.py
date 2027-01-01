"""Moved to tests/. Only .github/workflows/tests.yml still says "python -m unittest test_judge". Can go
as soon as it says tests.test_judge."""

import unittest


def load_tests(loader, tests, pattern):
    """Asked for by its name it is the real one. When all tests are looked for, that one is found
    anyway."""
    return unittest.TestSuite() if pattern else loader.loadTestsFromName("tests.test_judge")
