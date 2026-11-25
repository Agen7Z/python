
import os
import re
import requests

from bs4 import BeautifulSoup
from urllib.parse import urlparse, urljoin
from dotenv import load_dotenv


load_dotenv()


def extract_urls(search_data):
    urls = []

    for item in search_data.get("organic_results", []):
        link = item.get("link")
        organic_results = search_data.get("organic_results", [])

        print("Results found:", len(organic_results))

        for item in organic_results:
            print(item.get("position"), item.get("title"), item.get("link"))

        if not link:
            continue

        parsed_link = urlparse(link)
        hostname = (parsed_link.hostname or "").lower()

        if hostname == "google.com" or hostname.endswith(".google.com"):
            continue

        if link not in urls:
            urls.append(link)

    return urls


def extract_emails(text):
    email_pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
    emails = re.findall(email_pattern, text)

    return list(dict.fromkeys(emails))


def extract_phone_numbers(text):
    phone_pattern = r"\+?\d[\d \-\(\)]{7,}\d"
    phone_numbers = re.findall(phone_pattern, text)

    return list(dict.fromkeys(phone_numbers))


def extract_text(html):
    soup = BeautifulSoup(html, "html.parser")

    text = soup.get_text(" ", strip=True)
    title = soup.title
    description = soup.find("meta", attrs={"name": "description"})

    headings = soup.find_all("h1")
    heading_text = [
        heading.get_text(strip=True)
        for heading in headings
    ]

    link_emails_raw = soup.select('a[href^="mailto:"]')
    link_emails = [
        link.get("href").split(":", 1)[1].split("?", 1)[0]
        for link in link_emails_raw
    ]

    phone_links_raw = soup.select('a[href^="tel:"]')
    link_phones = [
        link.get("href").split(":", 1)[1].split("?", 1)[0]
        for link in phone_links_raw
    ]

    emails = list(dict.fromkeys(extract_emails(text) + link_emails))
    phones = list(dict.fromkeys(extract_phone_numbers(text) + link_phones))

    return {
        "title": title.get_text(strip=True) if title else "No Title",
        "text": text,
        "description": description.get("content", "No Description") if description else "No Description",
        "headings": heading_text,
        "emails": emails,
        "phones": phones
    }


def discover_contact_links(html, base_url):
    soup = BeautifulSoup(html, "html.parser")

    main_domain = (urlparse(base_url).hostname or "").lower().removeprefix("www.")
    contact_links = []

    links = soup.select("a[href]")
    keywords = ["contact", "about", "support", "help", "team"]

    for link in links:
        href = link.get("href")
        text = link.get_text(strip=True).lower()

        if not href:
            continue

        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue

        if not any(keyword in href.lower() or keyword in text for keyword in keywords):
            continue

        href = urljoin(base_url, href)

        parsed_url = urlparse(href)
        link_domain = (parsed_url.hostname or "").lower().removeprefix("www.")

        if parsed_url.scheme in ("http", "https") and link_domain == main_domain:
            contact_links.append(href)

    return list(dict.fromkeys(contact_links))





# ==========================================
# 1. SETUP
# ==========================================

api_key = os.getenv("SERPAPI_KEY")

if not api_key:
    raise ValueError("SERPAPI_KEY not found in .env file")

search_url = "https://serpapi.com/search"

all_results = []
companies = []

target_websites = 20
results_per_page = 10
start = 0


# ==========================================
# 2. GOOGLE SEARCH + PAGINATION
# ==========================================

while len(all_results) < target_websites:

    params = {
        "engine": "google",
        "q": "IT companies in Kathmandu",
        "api_key": api_key,
        "num": results_per_page,
        "start": start,
        "gl": "np",
        "hl": "en"
    }

    try:
        search_response = requests.get(
            search_url,
            params=params,
            timeout=10
        )

        search_response.raise_for_status()
        search_data = search_response.json()

        urls = extract_urls(search_data)

        # Add only URLs we haven't collected before
        new_urls = [
            url for url in urls
            if url not in all_results
        ]

        all_results.extend(new_urls)

        print(f"\nGoogle page starting at: {start}")
        print("Organic results:", len(search_data.get("organic_results", [])))
        print("New URLs collected:", len(new_urls))
        print("Total unique URLs:", len(all_results))

        # Stop if Google gives no new websites
        if not new_urls:
            print("No new URLs found. Stopping pagination.")
            break

    except requests.exceptions.RequestException as e:
        print(f"Google search error: {e}")
        break

    start += results_per_page


# Keep only the first 20 websites
all_results = all_results[:target_websites]

print("\nFinal websites collected:", len(all_results))


# ==========================================
# 3. VISIT EACH WEBSITE
# ==========================================

session = requests.Session()

for index, url in enumerate(all_results, start=1):

    print(f"\n[{index}/{len(all_results)}] Visiting: {url}")

    try:
        response = session.get(url, timeout=15)
        response.raise_for_status()

        response.encoding = response.apparent_encoding

        html = response.text

    except requests.exceptions.RequestException as e:
        print(f"Could not access website: {e}")
        continue

    # Extract homepage information
    website_data = extract_text(html)

    # Discover contact-related pages
    contact_links = discover_contact_links(html, url)

    all_emails = website_data["emails"].copy()
    all_phones = website_data["phones"].copy()

    visited_contact_pages = []

    # ======================================
    # 4. VISIT CONTACT PAGES
    # ======================================

    for contact_url in contact_links:

        print("  Checking contact page:", contact_url)

        try:
            contact_response = session.get(
                contact_url,
                timeout=10
            )

            contact_response.raise_for_status()

            contact_response.encoding = contact_response.apparent_encoding

            contact_data = extract_text(contact_response.text)

            all_emails.extend(contact_data["emails"])
            all_phones.extend(contact_data["phones"])

            visited_contact_pages.append(contact_url)

        except requests.exceptions.RequestException as e:
            print(f"  Could not access contact page: {e}")
            continue

    # Remove duplicates
    all_emails = list(dict.fromkeys(all_emails))
    all_phones = list(dict.fromkeys(all_phones))

    # ======================================
    # 5. STORE COMPANY INFORMATION
    # ======================================

    company = {
        "website": url,
        "title": website_data["title"],
        "description": website_data["description"],
        "headings": website_data["headings"],
        "emails": all_emails,
        "phones": all_phones,
        "contact_pages": visited_contact_pages
    }

    companies.append(company)

    print("  Title:", company["title"])
    print("  Emails:", len(all_emails))
    print("  Phones:", len(all_phones))
    print("  Contact pages:", len(visited_contact_pages))


# ==========================================
# 6. FINAL SUMMARY
# ==========================================

print("\n========== SCRAPING SUMMARY ==========")
print("Websites collected:", len(all_results))
print("Websites successfully scraped:", len(companies))

for company in companies:
    print("\nWebsite:", company["website"])
    print("Title:", company["title"])
    print("Emails:", company["emails"])
    print("Phones:", company["phones"])
