import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark
from bs4 import BeautifulSoup
html = '<html><head><meta name="twitter:description" content="[envira-gallery-dynamic id=&quot;5&quot;]"><title>x</title></head><body><p>[envira-gallery-dynamic id="5"]</p></body></html>'
soup = BeautifulSoup(html, "html.parser")
for tg in soup.find_all(True):
    for k_, v_ in list(tg.attrs.items()):
        if isinstance(v_, str) and "[envira-gallery" in v_:
            tg.attrs[k_] = siteark.GAL_RX.sub("", v_).strip()
assert "[envira" not in soup.find("meta")["content"]
assert "[envira" in str(soup.body)
print("ok")
