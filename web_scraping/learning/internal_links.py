import requests

from bs4 import BeautifulSoup
from urllib.parse import urljoin,urlparse
import re


url = "https://books.toscrape.com/"
response = requests.get(url, timeout=20)
response.encoding = response.apparent_encoding
soup = BeautifulSoup(response.text, "html.parser")

main_domain = urlparse(url).netloc


links = soup.select("a[href]")

internal_links = set()

for link in links:
    href = link.get("href")
    full_url = urljoin(url, href)
    link_domain = urlparse(full_url).netloc
    if link_domain == main_domain:
        internal_links.add(full_url)

print("total Internal links found:", len(internal_links))

for link in sorted(internal_links):
    print(link)
    