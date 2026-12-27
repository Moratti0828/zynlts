import unittest

from scripts.verify_course import test_count


class CourseVerificationTests(unittest.TestCase):
    def test_only_a_nonempty_complete_python_suite_supports_the_claim(self):
        self.assertEqual(test_count("case ... ok\nRan 42 tests in 0.165s\n\nOK\n"), 42)
        self.assertEqual(test_count("Ran 1 test in 1s\n\nOK\n"), 1)
        for line in ["Ran 0 tests in 0s\nOK", "Ran 5 tests in 1s\nOK (skipped=1)",
                     "Ran 5 tests in 1s\nFAILED", "OK"]:
            self.assertIsNone(test_count(line))
