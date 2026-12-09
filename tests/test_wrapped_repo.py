import importlib.util
import json
import os
import re
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("build_wrapped_repo", os.path.join(ROOT, "tools", "build_wrapped_repo.py"))
BW = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(BW)


def read(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


class WrappedRepoTest(unittest.TestCase):
    def test_build_replaces_everything_but_git(self):
        with tempfile.TemporaryDirectory() as out:
            os.makedirs(os.path.join(out, ".git"))
            with open(os.path.join(out, ".git", "HEAD"), "w") as f:
                f.write("ref: refs/heads/main\n")
            os.makedirs(os.path.join(out, "skills", "old-skill"))
            with open(os.path.join(out, "stale.txt"), "w") as f:
                f.write("old")
            files = BW.build(out)

            self.assertTrue(os.path.exists(os.path.join(out, ".git", "HEAD")))
            self.assertNotIn("stale.txt", files)
            self.assertEqual(sorted(os.listdir(os.path.join(out, "skills"))), sorted(BW.SKILLS))
            for rel in ("README.md", "CONTRIBUTING.md", "LICENSE", "install.sh", ".gitignore",
                        ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
                        "skills/app-store-audit/scripts/audit.py",
                        "skills/app-store-audit/scripts/app_store_audit/motion.js"):
                self.assertIn(rel, files)
            self.assertFalse([f for f in files if "__pycache__" in f or f.endswith(".pyc") or f.endswith(".DS_Store")])
            self.assertTrue(os.access(os.path.join(out, "install.sh"), os.X_OK))

            # The skills are copies, never edited versions.
            for skill in BW.SKILLS:
                for name in ("SKILL.md",):
                    self.assertEqual(read(os.path.join(ROOT, "skills", skill, name), "rb"),
                                     read(os.path.join(out, "skills", skill, name), "rb"))

            # Every image the README shows is in the build.
            readme = read(os.path.join(out, "README.md"))
            for src in re.findall(r'src="([^"]+)"', readme):
                self.assertIn(src, files)
            self.assertIn("/plugin install app-store-wrapped --marketplace nicovlr/app-store-wrapped", readme)

    def test_manifests(self):
        found = BW.manifests(BW.version())
        plugin = found[".claude-plugin/plugin.json"]
        market = found[".claude-plugin/marketplace.json"]
        self.assertEqual(plugin["name"], "app-store-wrapped")
        self.assertEqual(plugin["version"], BW.version())
        self.assertEqual(market["plugins"][0]["name"], plugin["name"])
        self.assertEqual(market["plugins"][0]["source"], "./")
        # Its own marketplace name, so it can be added next to the pack's.
        pack = json.loads(read(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
        self.assertNotEqual(market["name"], pack["name"])


if __name__ == "__main__":
    unittest.main()
