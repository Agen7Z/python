import time
import pandas as pd
import requests
from bs4 import BeautifulSoup

all_books = []


for page in range(1, 4):
    url = f"https://books.toscrape.com/catalogue/page-{page}.html"
    print(f"Scraping page {page}: {url}")

    response = requests.get(url, timeout=20)
    response.encoding = response.apparent_encoding

    soup = BeautifulSoup(response.text, "html.parser")
    books = soup.find_all("article", class_="product_pod")

    for book in books:
        title = book.h3.a["title"]

        raw_price = book.find("p", class_="price_color").text.strip()
        price_gbp = float(raw_price.replace("£", "").replace(",", ""))

        availability = book.find("p", class_="instock availability").text.strip()

        all_books.append({
            "Page": page,
            "Title": title,
            "Price (GBP)": price_gbp,
            "Availability": availability,
        })


    time.sleep(1)

print("Total books collected across all pages:", len(all_books))

df = pd.DataFrame(all_books)
df.to_excel("books_3_pages.xlsx", index=False)
print("Saved to books_3_pages.xlsx!")