"""The public website: every page is counted, has one address for Google, and fits a phone."""

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
SITE = "https://ruslanmv.com/BOT-MMORPG-AI/"
PAGES = ["index", "games", "premium", "benchmarks", "roadmap", "planned"]


def read(name):
    return (DOCS / name).read_text(encoding="utf-8")


def test_every_page_has_one_address_and_is_counted():
    sitemap = read("sitemap.xml")
    for page in PAGES:
        url = SITE + ("" if page == "index" else page + ".html")
        head = read(page + ".html").split("</head>")[0]
        assert re.findall(r'rel="canonical" href="([^"]+)"', head) == [url]
        assert re.findall(r'property="og:url" content="([^"]+)"', head) == [url]
        assert head.count('<script defer src="site.js"></script>') == 1
        assert f"<loc>{url}</loc>" in sitemap
    assert (DOCS / "images" / "brand" / "share.jpg").exists()


def test_counting_runs_only_on_the_owners_website():
    js = read("site.js")
    guard = js.index("ruslanmv\\.com$/.test(location.hostname)) return;")
    assert guard < js.index("googletagmanager.com")


def test_the_model_table_becomes_cards_on_a_phone():
    phone = read("index.html").split("@media(max-width:768px){", 1)[1]
    assert ".model-table td{display:block;width:100%}" in phone.split("</style>")[0]
    assert ".step-body{flex:1;min-width:0;max-width:100%}" in read(
        "index.html"
    )  # long commands scroll in their box
