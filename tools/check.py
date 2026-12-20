"""Check the bilingual records, evidence, generated files and local links offline."""

from hashlib import file_digest
from pathlib import Path
from urllib.parse import urlsplit

import markdown
from bs4 import BeautifulSoup

import workflow
from build import compare, outputs
from common import ROOT, cases, parse
from validation import check_url, require, validate
from workflow_model import schema


def check_links(path: Path):
    source = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        source = markdown.markdown(source, extensions=["tables", "fenced_code"])
    soup = BeautifulSoup(source, "html.parser")
    ids = [node["id"] for node in soup.select("[id]")]
    require(len(ids) == len(set(ids)), f"duplicate HTML ID in {path}")
    for node in soup.select("[href], [src], [poster]"):
        for attr in ("href", "src", "poster"):
            url = node.get(attr)
            if not url:
                continue
            if url.startswith("#"):
                if path.suffix == ".html":
                    require(url[1:] in ids, f"broken link {path} {url}")
                continue
            check_url(url, path.parent)
            target = urlsplit(url)
            if not target.scheme and target.path.endswith(".html") and target.fragment:
                dest = path.parent / target.path
                # The review pages expose tab IDs via their hash router.
                parsed = BeautifulSoup(dest.read_text(encoding="utf-8"), "html.parser")
                require(
                    parsed.find(id=target.fragment)
                    or parsed.find(id="tab-" + target.fragment),
                    f"missing target {url} from {path}",
                )


def main():
    pairs = cases()
    validate(pairs)
    compare(outputs(pairs))
    require(parse("schema/workflow.schema.json") == schema(), "stale workflow schema")
    for cid in pairs:
        data = parse(f"cases/{cid}/workflow.json")
        require(data["case"]["id"] == cid, "wrong workflow case")
        compare(
            {
                str(path.relative_to(ROOT)): body
                for path, body in workflow.generate(data, views=True).items()
            }
        )
    evidence = parse("evidence/stone/files.json")["files"]
    for name, expected in evidence.items():
        check_url(name)
        with (ROOT / name).open("rb") as f:
            require(
                file_digest(f, "sha256").hexdigest() == expected,
                f"Stone archive mismatch {name}",
            )
    docs = [
        *ROOT.glob("*.md"),
        *ROOT.glob("*.html"),
        *ROOT.glob("docs/*.md"),
        *ROOT.glob("cases/*/*.md"),
        *ROOT.glob("cases/*/*.html"),
        *ROOT.glob("runners/stone/*.md"),
        *ROOT.glob("evidence/stone/workflow/*.md"),
    ]
    for path in docs:
        check_links(path)
    print(
        f"OK · {len(pairs)} cases · {len(evidence)} pinned files · {len(docs)} documents"
    )


if __name__ == "__main__":
    main()
