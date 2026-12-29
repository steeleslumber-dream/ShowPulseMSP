import sys, re
sys.path.insert(0, "backend")
from app.scrapers import base
U = "https://skywaytheatre.com/events/"
try:
    base.fetch(U)  # robots.txt and whether the site accepts our app
except Exception as ex:
    sys.exit(print("SKY ERR", type(ex).__name__, str(ex)[:200]))
html = base.fetch(U, render=True)
from bs4 import BeautifulSoup
s = BeautifulSoup(html, "html.parser")
for a in s.find_all("a", href=re.compile("event", re.I))[:40]: print("SKY A", a["href"][:150], "|", a.get_text(" ", strip=True)[:80])
for f in s.find_all(["iframe", "script"], src=True): print("SKY S", f["src"][:200])
for t in s(["script", "style"]): t.decompose()
print("SKY T", re.sub(r"\s+", " ", s.get_text(" "))[:3000])
