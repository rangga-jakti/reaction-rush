"""Repository hygiene checks that CI can run without the game stack."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class RepoHygieneTest(unittest.TestCase):
    def test_license_is_mit(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", text)
        self.assertIn("Mirangga Jakti", text)

    def test_readme_is_clean(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("\u2014", text, "README must not contain an em dash")
        self.assertIn("Reaction Rush", text)
        self.assertIn("backend", text)
        self.assertIn("frontend", text)

    def test_env_example_is_placeholder_only(self):
        path = ROOT / ".env.example"
        if not path.exists():
            self.skipTest("no .env.example in repo")
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if re.search(r"(SECRET|PASSWORD|TOKEN|KEY)", key, re.I):
                self.assertRegex(
                    value.strip(),
                    re.compile(r"(example|change|dummy|placeholder|your|xxx|^$)", re.I),
                    f"{key} in .env.example does not look like a placeholder",
                )


if __name__ == "__main__":
    unittest.main()
