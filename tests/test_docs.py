"""The documentation points at things that exist: every relative link in the Markdown files
leads to a file in the repository, and every link to a heading finds that heading."""
import os
import re
import unittest

from helpers import HERE

ROOT = os.path.dirname(HERE)
SKIP = {"TRANSCRIPT.md"}            # captured output, not written by hand
LINK = re.compile(r"\]\(([^)\s]+)\)|(?:src|href)=\"([^\"]+)\"")


def markdown_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "lake-packages")]
        for name in sorted(files):
            if name.endswith(".md") and name not in SKIP:
                yield os.path.join(base, name)


def anchors(text):
    """The ids GitHub gives the headings of a Markdown file."""
    found = set()
    for line in re.sub(r"```.*?```", "", text, flags=re.S).split("\n"):
        match = re.match(r"#{1,6}\s+(.*)", line)
        if match:
            title = re.sub(r"[`*_]|\[|\]\([^)]*\)", "", match.group(1)).strip().lower()
            found.add(re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", title)))
    return found


class Links(unittest.TestCase):
    def test_relative_links_and_pictures_exist(self):
        missing = []
        for path in markdown_files():
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            prose = re.sub(r"```.*?```", "", text, flags=re.S)
            for a, b in LINK.findall(prose):
                target = a or b
                if re.match(r"[a-z][a-z0-9+.-]*:", target):       # http:, https:, mailto:
                    continue
                file_part, _, anchor = target.partition("#")
                where = os.path.normpath(os.path.join(os.path.dirname(path), file_part)) if file_part else path
                if not os.path.exists(where):
                    missing.append("%s -> %s" % (os.path.relpath(path, ROOT), target))
                elif anchor and where.endswith(".md"):
                    with open(where, encoding="utf-8") as fh:
                        if anchor not in anchors(fh.read()):
                            missing.append("%s -> %s (no such heading)" % (os.path.relpath(path, ROOT), target))
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
