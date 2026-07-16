import sqlite3
from models import Pokemon 

def get_pokemons():
    conn = sqlite3.connect("pokemon.db")
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM pokemons")
    rows = cursor.fetchall()
    conn.close()
    result = []
    for row in rows:
        result.append(Pokemon(id=row[0], name=row[1], type=row[2], level=row[3]))
    return result

def get_pokemon(pokemon_id: int):
    conn = sqlite3.connect("pokemon.db")
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM pokemons WHERE id=?", (pokemon_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return Pokemon(id=row[0], name=row[1], type=row[2], level=row[3])
    else:
        return {"error": "Pokemon not found"}
    

def create_pokemon(pokemon: Pokemon):
    conn = sqlite3.connect("pokemon.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO pokemons (name, type, level) VALUES (?, ?, ?)",
                   (pokemon.name, pokemon.type, pokemon.level))
    conn.commit()
    conn.close()
    return {"message": "Pokemon created successfully"}


def update_pokemon(pokemon_id: int, pokemon: Pokemon):
    conn = sqlite3.connect("pokemon.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE pokemons SET name=?, type=?, level=? WHERE id=?",
                   (pokemon.name, pokemon.type, pokemon.level, pokemon_id))
    conn.commit()
    conn.close()
    return {"message": "Pokemon updated successfully"}

def delete_pokemon(pokemon_id: int):
    conn = sqlite3.connect("pokemon.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM pokemons WHERE id=?", (pokemon_id,))
    conn.commit()
    conn.close()
    return {"message": "Pokemon deleted successfully"}