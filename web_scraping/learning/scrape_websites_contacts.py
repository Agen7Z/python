import re
import time
import pandas as pd
import requests
from bs4 import BeautifulSoup

target_urls = [
    "https://books.toscrape.com/",
    "https://www.scrapethissite.com/pages/simple/",
    "https://example.com/",
]

email_pattern = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
phone_pattern = r"(\+?\d[\d\s\-()]{6,}\d)"

results = []

for url in target_urls:
    print(f"Checking: {url}")

    # 1. Fetch the web page safely
    try:
        response = requests.get(url, timeout=20)
        if response.status_code != 200:
            print(f"  Skipped (HTTP {response.status_code})")
            results.append({
                "URL": url,
                "Page Title": "N/A",
                "Emails": "",
                "Phones": "",
                "Status": f"HTTP {response.status_code}",
            })
            continue
    except requests.RequestException as err:
        print(f"  Error: {err}")
        results.append({
            "URL": url,
            "Page Title": "N/A",
            "Emails": "",
            "Phones": "",
            "Status": "Request Failed",
        })
        continue

    # 2. Parse HTML and get clean text
    response.encoding = response.apparent_encoding
    soup = BeautifulSoup(response.text, "html.parser")

    if soup.title and soup.title.string:
        page_title = soup.title.string.strip()
    else:
        page_title = "No Title"

    page_text = soup.get_text(" ", strip=True)

    # 3. Extract unique emails
    found_emails = re.findall(email_pattern, page_text)
    unique_emails = []
    for mail in found_emails:
        mail_clean = mail.strip()
        if mail_clean not in unique_emails:
            unique_emails.append(mail_clean)

    # 4. Extract cleaned unique phones
    raw_phones = re.findall(phone_pattern, page_text)
    cleaned_phones = []
    for raw_phone in raw_phones:
        tidy = re.sub(r"[^\d+]", "", raw_phone.strip())
        if len(re.sub(r"\D", "", tidy)) >= 7 and tidy not in cleaned_phones:
            cleaned_phones.append(tidy)

    # 5. Store one row per website
    results.append({
        "URL": url,
        "Page Title": page_title,
        "Emails": ", ".join(unique_emails),
        "Phones": ", ".join(cleaned_phones),
        "Status": "Success",
    })

    time.sleep(1)

df = pd.DataFrame(results)
df.to_excel("website_contacts.xlsx", index=False)
print("Saved to website_contacts.xlsx! Rows:", len(df))