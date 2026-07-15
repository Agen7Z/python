
from fastapi import FastAPI

from pydantic import BaseModel


app = FastAPI()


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

class Pokemon(BaseModel):
    name: str
    type: str
    level: int


@app.get("/pokemons")
def get_pokemons():
    return pokemons


@app.get("/pokemons/{name}")
def get_pokemon(name: str):
    for pokemon in pokemons:
        if pokemon["name"].lower() == name.lower():
            return pokemon
    return {"error": "Pokemon not found"}

@app.post("/pokemons")
def add_pokemon(pokemon: Pokemon):
    pokemons.append(pokemon.model_dump())
    return {"message": "Pokemon added successfully", "pokemon": pokemon.model_dump()}


@app.put("/pokemons/{name}")
def update_pokemon(name: str, updated_pokemon: Pokemon):
    for i, pokemon in enumerate(pokemons):
        if pokemon["name"].lower() == name.lower():
            pokemons[i] = updated_pokemon.model_dump()
            return {"message": "Pokemon updated successfully", "pokemon": updated_pokemon.model_dump()}
    return {"error": "Pokemon not found"}

@app.delete("/pokemons/{name}")
def delete_pokemon(name: str):
    for i, pokemon in enumerate(pokemons):
        if pokemon["name"].lower() == name.lower():
            deleted_pokemon = pokemons.pop(i)
            return {"message": "Pokemon deleted successfully", "pokemon": deleted_pokemon}
    return {"error": "Pokemon not found"}