import sys, re
sys.path.insert(0, "backend")
from app.scrapers import base
from bs4 import BeautifulSoup
for U in ("https://www.mortimerscalendar.com/", "https://app.opendate.io/c/uptown-vfw-681"):
    print("CHK ==", U)
    try: html = base.fetch(U)
    except Exception as ex: print("CHK ERR", type(ex).__name__, str(ex)[:200]); continue
    print("CHK len", len(html))
    for m in re.finditer(r'<script[^>]*id="([^"]*)"[^>]*>', html): print("CHK script", m.group(1))
    i = html.find('"scheduling"'); print("CHK SCHED", html.count('"scheduling"'), html[max(0,i-500):i+900].replace("\n"," ") if i>=0 else "")
    s = BeautifulSoup(html, "html.parser")
    print("CHK ld", len(s.find_all("script", type="application/ld+json")))
    a = s.find("a", href=re.compile(r"/e/"))
    if a:
        n = a
        for _ in range(4): n = n.parent
        print("CHK card", re.sub(r"\s+", " ", str(n))[:3000])
