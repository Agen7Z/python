

from fastapi import FastAPI
from pydantic import BaseModel


app = FastAPI()

class Pokemon(BaseModel):
    name: str
    type: str
    level: int
    

pokemons = [
    {
        "name": "Pikachu",
        "type": "Electric",
        "level": 25
    },
    {
        "name": "Charmander",
        "type": "Fire",
        "level": 15
    },
    {
        "name": "Squirtle",
        "type": "Water",
        "level": 20
    }
]

@app.get("/pokemons/filter/")
def filter_pokemons(type: str | None = None):
    if type is None:
        return pokemons
    filtered =[pokemon for pokemon in pokemons if pokemon["type"].lower() == type]
    return filtered
