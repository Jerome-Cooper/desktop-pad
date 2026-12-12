import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from desktop_pad import __version__  # noqa: E402
from desktop_pad import cli  # noqa: E402


class BannerTest(unittest.TestCase):
    def test_banner(self):
        b = cli.banner()
        self.assertTrue(b.startswith(f"desktop-pad {__version__} on "))
        self.assertIn("(Python ", b)


if __name__ == "__main__":
    unittest.main()
