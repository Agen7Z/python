
import requests

url = "https://books.toscrape.com/"

response = requests.get(url, timeout=20)

# Check response
print("Status:", response.status_code)

# Check HTML length
print("HTML length:", len(response.text))

# Print first 2000 characters
print(response.text[:2000])
