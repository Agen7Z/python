import requests
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin, urlparse

def download_page(url):
    try:
        response = requests.get(url, timeout=20)
        response.encoding = response.apparent_encoding
        response.raise_for_status()
        return response.text
    except requests.exceptions.RequestException as e:
        print(f"Error fetching {url}: {e}")
        return None
    

def save_html(html, filename):
    try:
        with open(filename, "w", encoding="utf-8") as file:
            file.write(html)
            print(f"HTML saved successfully: {filename}")
    except OSError as e:
        print(f"Error saving HTML to {filename}: {e}")
    

def parse_html(html):
    soup = BeautifulSoup(html, "html.parser")
    return soup


def extract_visible_text(soup):
    source_text = soup.get_text(" ", strip=True)
    return source_text


def extract_links(soup, base_url=None):
    main_domain = urlparse(base_url).netloc if base_url else None
    links = soup.select("a[href]")
    result = []
    for link in links:
        href = link.get("href")
        text = link.get_text(" ", strip=True)
        if base_url :
            href = urljoin(base_url, href)
        parsed = urlparse(href)

        if parsed.scheme not in ["http", "https"]:
            continue
        if main_domain and parsed.netloc != main_domain:
            continue
        
    
        result.append({
        "text": text,
        "href": href
    })
    return result


def extract_emails(soup):
    email_pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
    text = soup.get_text(" ", strip=True)
    email_links = soup.select("a[href^='mailto:']")
    emails = []
    for link in email_links:
        email = link.get("href").replace("mailto:", "").split("?")[0]
        emails.append(email)
    text += " " + " ".join(emails)
    emails = re.findall(email_pattern, text)
    return list(dict.fromkeys(emails)) 

def extract_phone_numbers(soup):
    phone_pattern = r"\+?\d[\d\s\-\(\)]{7,}\d"
    text = soup.get_text(" ", strip=True)
    phone_numbers = re.findall(phone_pattern, text)

    result = []

    for phone in phone_numbers:
        if re.fullmatch(r"\d{4}[-/]\s*\d{1,2}[-/]\s*\d{1,2}", phone.strip()):
            continue

        digits = "".join(char for char in phone if char.isdigit())

        if len(set(digits)) < 4:
            continue
        
        if len(digits) < 7 or len(digits) > 15:
            continue

        result.append(phone)

    return list(dict.fromkeys(result))

def extract_contacts(soup):
    emails = extract_emails(soup)
    phones = extract_phone_numbers(soup)

    return {
        "emails": emails,
        "phones": phones
    }




url = "https://www.python.org/"


html = download_page(url)

if html:
    save_html(html, "WebIntel/output/page.html")
    soup = parse_html(html)
    visible_text = extract_visible_text(soup)
    all_links = extract_links(soup, base_url=url)
    contacts = extract_contacts(soup)
    print("Extracted Contacts:")
    for email in contacts["emails"]:
        print(f" - Email: {email}")
    for phone in contacts["phones"]:
        print(f" - Phone: {phone}")