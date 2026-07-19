import requests

response = requests.get(
    "https://api.github.com/users/Agen7Z"
)

data = response.json()

print(data["login"])
print(data["followers"])