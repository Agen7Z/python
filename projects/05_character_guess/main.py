
from models import Character,Guess
from fastapi import FastAPI
from database import get_characters, get_character_by_name, get_characters_by_id, create_character, update_character, delete_character,get_guess_character,get_secret_character


app = FastAPI()


@app.get("/characters")
def read_characters():
    characters = get_characters()
    return characters

@app.get("/characters/{name}")
def read_character_by_name(name: str):
    character = get_character_by_name(name)
    if character:
        return character
    return {"message": "Character not found"}

@app.get("/characters/id/{id}")
def read_character_by_id(id: int):
    character = get_characters_by_id(id)
    if character:
        return character
    return {"message": "Character not found"}

@app.post("/characters")
def create_new_character(character: Character):
    create_character(character)
    return {"message": "Character created successfully"}

@app.put("/characters")
def update_existing_character(character: Character):
    update_character(character)
    return {"message": "Character updated successfully"}

@app.delete("/characters/{name}")
def delete_existing_character(name: str):
    delete_character(name)
    return {"message": "Character deleted successfully"}

@app.post("/guess")
def guess_character(guess: Guess):
    guessed_character = get_guess_character(guess)
    secret_character = get_secret_character()
    if guessed_character is None:
        return {
            "error": "Character not found"
    }
    name_matched = guessed_character.name == secret_character.name
    crew_matched = guessed_character.crew == secret_character.crew
    gender_matched = guessed_character.gender == secret_character.gender
    
    if guessed_character.bounty > secret_character.bounty:
        bounty_hint = "Lower"
    elif guessed_character.bounty < secret_character.bounty:
        bounty_hint = "Higher"
    else:
        bounty_hint = "Correct"
    
    
    result = {
        "name_matched": name_matched,
        "crew_matched": crew_matched,
        "gender_matched": gender_matched,
        "bounty_hint": bounty_hint
    }
    return result