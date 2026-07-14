

import requests


def get_lat_long(city):
    response = requests.get(f"https://geocoding-api.open-meteo.com/v1/search?name={city}")
    results = response.json()
    if "results" in results and len(results["results"]) > 0:
        latitude = results["results"][0]["latitude"]
        longitude = results["results"][0]["longitude"]
        return latitude, longitude
    return None, None


def get_weather_data(latitude, longitude):
    response = requests.get(f"https://api.open-meteo.com/v1/forecast?latitude={latitude}&longitude={longitude}&current=temperature_2m,wind_speed_10m,precipitation,rain,showers,snowfall,relative_humidity_2m,apparent_temperature,is_day,weather_code,cloud_cover,pressure_msl,surface_pressure")
    return response.json()


def display_weather(city):
    latitude, longitude = get_lat_long(city)
    if latitude is None or longitude is None:
        print(f"Could not find coordinates for city: {city}")
        return

    weather_data = get_weather_data(latitude, longitude)
    current_weather = weather_data.get("current", {})
    temperature = current_weather.get("temperature_2m")
    wind_speed = current_weather.get("wind_speed_10m")
    precipitation = current_weather.get("precipitation")
    rain = current_weather.get("rain")
    showers = current_weather.get("showers")
    snowfall = current_weather.get("snowfall")
    relative_humidity = current_weather.get("relative_humidity_2m")
    apparent_temperature = current_weather.get("apparent_temperature")
    is_day = current_weather.get("is_day")
    weather_code = current_weather.get("weather_code")
    cloud_cover = current_weather.get("cloud_cover")
    pressure_msl = current_weather.get("pressure_msl")
    surface_pressure = current_weather.get("surface_pressure")

    print(f"Weather in {city}:")
    print(f"Temperature: {temperature}°C")
    print(f"Wind Speed: {wind_speed} m/s")
    print(f"Precipitation: {precipitation}")
    print(f"Rain: {rain}")
    print(f"Showers: {showers}")
    print(f"Snowfall: {snowfall}")
    print(f"Relative Humidity: {relative_humidity}%")
    print(f"Apparent Temperature: {apparent_temperature}°C")
    print(f"Is Day: {is_day}")
    print(f"Weather Code: {weather_code}")
    print(f"Cloud Cover: {cloud_cover}%")
    print(f"Pressure (MSL): {pressure_msl} hPa")
    print(f"Surface Pressure: {surface_pressure} hPa")

def main():
    city = input("Enter a city name to get the current weather: ")
    display_weather(city)
    
if __name__ == "__main__":
    main()