import time
import pandas as pd
import requests
from bs4 import BeautifulSoup


def safe_text(parent, tag, class_name=None, default="N/A"):
    """Safely extract cleaned text from a child tag, or return `default` if missing."""
    found = parent.find(tag, class_=class_name) if class_name else parent.find(tag)
    if found:
        text = found.get_text(strip=True)
        return text if text else default
    return default


def parse_price(raw_price):
    """Turn strings like '£51.77' or '$1,250' into a float, or None if not parseable."""
    if not raw_price or raw_price == "N/A":
        return None
    cleaned = raw_price.replace("£", "").replace("$", "").replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


all_books = []

for page in range(1, 4):
    url = f"https://books.toscrape.com/catalogue/page-{page}.html"
    print(f"Scraping page {page}: {url}")

    try:
        response = requests.get(url, timeout=20)
        if response.status_code != 200:
            print(f"  Skipping page {page} (HTTP status {response.status_code})")
            continue
    except requests.RequestException as err:
        print(f"  Network error on page {page}: {err}")
        continue

    response.encoding = response.apparent_encoding
    soup = BeautifulSoup(response.text, "html.parser")
    books = soup.find_all("article", class_="product_pod")

    for book in books:
        # Safe attribute lookup on link tag
        link_tag = book.h3.a if (book.h3 and book.h3.a) else None
        title = link_tag["title"] if (link_tag and link_tag.has_attr("title")) else "N/A"

        raw_price = safe_text(book, "p", "price_color")
        price_gbp = parse_price(raw_price)

        availability = safe_text(book, "p", "instock availability")

        all_books.append({
            "Page": page,
            "Title": title,
            "Price (GBP)": price_gbp,
            "Availability": availability,
        })

    time.sleep(1)

print("Total books collected:", len(all_books))

df = pd.DataFrame(all_books)
df.to_excel("books_safe.xlsx", index=False)
print("Saved to books_safe.xlsx!")