import requests
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import re


def extract_emails(url):
    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"Error fetching {url}: {e}")
        return None, []

    soup = BeautifulSoup(response.text, "html.parser")
    page_text = soup.get_text(" ", strip=True)

    emails = re.findall(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        page_text
    )

    links = soup.select("a[href^='mailto:']")
    for link in links:
        email = link["href"].replace("mailto:", "").split("?")[0]
        emails.append(email)

    emails = list(set(emails))
    return response.status_code, emails



websites = [
    "https://books.toscrape.com/",
    "https://example.com",
    "https://example.org"
]

for website in websites:
    status_code, emails = extract_emails(website)
    print(f"Website: {website}, Status Code: {status_code}, Emails found: {emails}")
    time.sleep(1)  