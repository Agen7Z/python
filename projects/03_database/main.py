from fastapi import FastAPI
from database import get_pokemons, get_pokemon, create_pokemon, update_pokemon, delete_pokemon
from models import Pokemon

app = FastAPI()

@app.get("/pokemons")
def read_pokemons():
    return get_pokemons()

@app.get("/pokemons/{pokemon_id}")
def read_pokemon(pokemon_id: int):
    return get_pokemon(pokemon_id)

@app.post("/pokemons")
def create_new_pokemon(pokemon: Pokemon):
    return create_pokemon(pokemon)

@app.put("/pokemons/{pokemon_id}")
def update_existing_pokemon(pokemon_id: int, pokemon: Pokemon):
    return update_pokemon(pokemon_id, pokemon)

@app.delete("/pokemons/{pokemon_id}")
def delete_existing_pokemon(pokemon_id: int):
    return delete_pokemon(pokemon_id)