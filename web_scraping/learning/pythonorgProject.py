import requests
import re
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse



url = "https://www.python.org/"
response = requests.get(url, timeout=20)
response.encoding = response.apparent_encoding
soup = BeautifulSoup(response.text, "html.parser")

page_text = soup.get_text(" ", strip=True)

email_links = soup.select("a[href^='mailto:']")

for link in email_links:
    email = link["href"].replace("mailto:", "").split("?")[0]
    page_text += " " + email

emails = re.findall(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    page_text
)

print("Emails found:", emails)