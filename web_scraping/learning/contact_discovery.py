import requests
from bs4 import BeautifulSoup
import time
from urllib.parse import urljoin, urlparse



def discover_contact_links(url):
    keywords = ["contact", "about", "support", "help", "customer-service"]
    
    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"Error fetching {url}: {e}")
        return []
    
    soup = BeautifulSoup(response.text, "html.parser")
    links = soup.select("a[href]")
    main_domain = urlparse(url).netloc
    
    
    contact_links = []
    for link in links:
        text = link.get_text(" ", strip=True).lower()
        href = link.get("href")
        
        if any(keyword in text for keyword in keywords) or any(keyword in href.lower() for keyword in keywords):
            full_url = urljoin(url, href)
            parsed_url = urlparse(full_url)

            if parsed_url.netloc != main_domain:
              continue
            contact_links.append(parsed_url.geturl())
            
    return list(dict.fromkeys(contact_links))

result = discover_contact_links("https://www.python.org/")


for link in result:
    print(link)