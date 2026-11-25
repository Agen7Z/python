import requests
from bs4 import BeautifulSoup
import time
from urllib.parse import urljoin


url = "https://books.toscrape.com"
response = requests.get(url, timeout=20)
response.encoding = response.apparent_encoding

soup = BeautifulSoup(response.text, "html.parser")

all_books = []
books = soup.select("article.product_pod")

for book in books:
    title = book.select_one("h3 a")["title"]

    raw_price = book.select_one("p.price_color").text.strip()
    price_gbp = float(raw_price.replace("£", "").replace(",", ""))

    availability = book.select_one("p.instock.availability").text.strip()
    
    relative_url = book.select_one("h3 a")["href"]
    product_url = urljoin(url, relative_url)

    all_books.append({
        "Title": title,
        "Price (GBP)": price_gbp,
        "Availability": availability,
        "Product URL": product_url,
    })
    

print("Total books collected:", len(all_books))
print(all_books[0])