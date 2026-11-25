import requests
import re
from bs4 import BeautifulSoup

url = "https://books.toscrape.com/"

response = requests.get(url, timeout=20)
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

print("Links found:", [link['href'] for link in links])


print("Emails found:", emails)