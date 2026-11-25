
import requests
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

start_url = "https://books.toscrape.com/"

main_domain = urlparse(start_url).netloc

to_visit = [start_url]
visited = set()

max_pages = 15

while to_visit and len(visited) < max_pages:

    current_url = to_visit.pop()

    if current_url in visited:
        continue

    print(f"\nVisiting: {current_url}")

    try:
        response = requests.get(current_url, timeout=20)
        response.raise_for_status()
    except requests.exceptions.RequestException as error:
        print(f"Error: {error}")
        visited.add(current_url)
        continue

    visited.add(current_url)

    soup = BeautifulSoup(response.text, "html.parser")

    links = soup.select("a[href]")

    for link in links:
        href = link.get("href")

        full_url = urljoin(current_url, href)
        parsed_url = urlparse(full_url)

        # Only visit HTTP/HTTPS links from the same domain
        if parsed_url.scheme not in ("http", "https"):
            continue

        if parsed_url.netloc != main_domain:
            continue

        if full_url not in visited and full_url not in to_visit:
            to_visit.append(full_url)

    print("Pages visited:", len(visited))
    print("Pages waiting:", len(to_visit))

    time.sleep(1)

print("\nCrawling completed!")
print("Total pages visited:", len(visited))
