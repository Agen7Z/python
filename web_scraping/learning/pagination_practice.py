import requests
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import pandas as pd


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


url = "https://books.toscrape.com/catalogue/page-1.html"
all_books = []
page = 1

while url:
    print(f"Scraping page {page}: {url}")

    try:
        response = requests.get(url, timeout=20)
        if response.status_code != 200:
            print(f"  Skipping page {page} (HTTP status {response.status_code})")
            break
    except requests.RequestException as err:
        print(f"  Network error on page {page}: {err}")
        break

    response.encoding = response.apparent_encoding
    soup = BeautifulSoup(response.text, "html.parser")
    books = soup.find_all("article", class_="product_pod")

    for book in books:
        title = book.h3.a["title"]
        raw_price = book.find("p", class_="price_color").text.strip()
        price_gbp = parse_price(raw_price)
        availability = book.find("p", class_="instock availability").text.strip()

        all_books.append({
            "Page": page,
            "Title": title,
            "Price (GBP)": price_gbp,
            "Availability": availability,
        })

    # Find the next page link
    next_link = soup.find("li", class_="next")
    if next_link and next_link.a:
        next_url = next_link.a["href"]
        url = urljoin(url, next_url)
        page += 1
    else:
        url = None

    time.sleep(1)
    

print("Total books collected across all pages:", len(all_books))

df = pd.DataFrame(all_books)
df.to_excel("books.xlsx", index=False)
df.to_csv("books.csv", index=False)

checked_df = pd.read_excel("books.xlsx")

print("total books collected across all pages:", len(df))
