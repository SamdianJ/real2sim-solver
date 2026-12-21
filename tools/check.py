"""Check the bilingual records, evidence, generated files and local links offline."""

from functools import lru_cache
from hashlib import file_digest
from pathlib import Path
from urllib.parse import urlsplit

import markdown
from bs4 import BeautifulSoup

import workflow
from build import compare, outputs
from common import ROOT, REPO, cases, parse
from build_site import site_files
from supplements import EXHIBITS
from validation import check_url, require, validate
from workflow_model import schema


@lru_cache(maxsize=32)
def html_ids(path):
    return {
        node["id"]
        for node in BeautifulSoup(path.read_text("utf-8"), "html.parser").select("[id]")
    }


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
            if url.startswith(REPO + "/blob/main/"):
                check_url(url.removeprefix(REPO + "/blob/main/"))
            target = urlsplit(url)
            if not target.scheme and target.path.endswith(".html") and target.fragment:
                dest = path.parent / target.path
                # The review pages expose tab IDs via their hash router.
                parsed = html_ids(dest.resolve())
                require(
                    target.fragment in parsed or "tab-" + target.fragment in parsed,
                    f"missing target {url} from {path}",
                )


def main():
    pairs = cases()
    validate(pairs)
    compare(outputs(pairs))
    site = site_files()
    compare(site)
    for path in ROOT.glob("case-*.html"):
        require(path.name in site, f"stale Gallery page {path.name}")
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
    pinned = 0
    manifests = set(ROOT.glob("evidence/*/files.json"))
    for (cid, batch), exhibit in EXHIBITS.items():
        if cid in pairs and pairs[cid]["en"]["batch"] == batch:
            require(ROOT / exhibit.MANIFEST in manifests, f"missing archive manifest for {cid}")
    for manifest in manifests:
        for name, expected in parse(manifest)["files"].items():
            pinned += 1
            check_url(name)
            with (ROOT / name).open("rb") as f:
                require(file_digest(f, "sha256").hexdigest() == expected, f"archive mismatch {name}")
    docs = [
        *ROOT.glob("*.md"),
        *ROOT.glob("*.html"),
        *ROOT.glob("docs/*.md"),
        *ROOT.glob("cases/*/*.md"),
        *ROOT.glob("cases/*/*.html"),
        *ROOT.glob("runners/*/*.md"),
        ROOT / "tools/figures/README.md",
        *ROOT.glob("evidence/*/workflow/*.md"),
    ]
    for path in docs:
        check_links(path)
    print(
        f"OK · {len(pairs)} engineering archives · {len(parse('gallery.json')['cases'])} reviews"
        f" · {pinned} pinned files · {len(docs)} documents"
    )


if __name__ == "__main__":
    main()
