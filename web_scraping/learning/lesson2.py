import pandas as pd
import requests
from bs4 import BeautifulSoup

url = "https://books.toscrape.com/"
response = requests.get(url, timeout=20)
response.encoding = response.apparent_encoding

soup = BeautifulSoup(response.text, "html.parser")
books = soup.find_all("article", class_="product_pod")

all_books = []

for book in books:
    title = book.h3.a["title"]

    raw_price = book.find("p", class_="price_color").text.strip()
    price_gbp = float(raw_price.replace("£", "").replace(",", ""))

    availability = book.find("p", class_="instock availability").text.strip()

    book_data = {
        "Title": title,
        "Price (GBP)": price_gbp,
        "Availability": availability,
    }
    all_books.append(book_data)

print("Total books collected:", len(all_books))

# Convert list of dictionaries into a spreadsheet table (DataFrame)
df = pd.DataFrame(all_books)

# Save to an Excel file in the same folder as your Python script
# index=False stops pandas from adding an extra 0, 1, 2... numbering column on the left
df.to_excel("books_page_1.xlsx", index=False)

print("Successfully saved to books_page_1.xlsx!")