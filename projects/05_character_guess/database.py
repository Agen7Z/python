

import sqlite3
from models import Character, Guess
from dotenv import load_dotenv
import os


load_dotenv()
database_file = os.getenv("DATABASE_FILE")
secret_character_id = int(os.getenv("SECRET_CHARACTER_ID"))


def connect_to_database():
    conn = sqlite3.connect(database_file)
    cursor = conn.cursor()
    return cursor

def db_commit_and_close(cursor):
    conn = cursor.connection
    conn.commit()
    conn.close()

def get_characters():
    cursor = connect_to_database()
    cursor.execute("SELECT * FROM characters")
    rows = cursor.fetchall()
    print(rows)

    characters = []
    for row in rows:
        character = Character(
            id=row[0],
            name=row[1],
            crew=row[2],
            gender=row[3],
            bounty=row[4]
        )
        characters.append(character)

    return characters


def get_character_by_name(name: str):
    cursor = connect_to_database()
    cursor.execute("SELECT * FROM characters WHERE name = ?", (name,))
    row = cursor.fetchone()

    if row:
        character = Character(
            id=row[0],
            name=row[1],
            crew=row[2],
            gender=row[3],
            bounty=row[4]
        )
        return character

    return None

def get_characters_by_id(id: int):
    cursor = connect_to_database()
    cursor.execute("SELECT * FROM characters WHERE id = ?", (id,))
    row = cursor.fetchone()

    if row:
        character = Character(
            id=row[0],
            name=row[1],
            crew=row[2],
            gender=row[3],
            bounty=row[4]
        )
        return character

    return None

def create_character(character: Character):
    cursor = connect_to_database()
    cursor.execute(
        "INSERT INTO characters (name, crew, gender, bounty) VALUES (?, ?, ?, ?)",
        (character.name, character.crew, character.gender, character.bounty)
    )
    db_commit_and_close(cursor)
    

def update_character(character: Character):
    cursor = connect_to_database()
    cursor.execute(
        "UPDATE characters SET crew = ?, gender = ?, bounty = ? WHERE name = ?",
        (character.crew, character.gender, character.bounty, character.name)
    )
    db_commit_and_close(cursor)
    
def delete_character(name: str):
    cursor = connect_to_database()
    cursor.execute("DELETE FROM characters WHERE name = ?", (name,))
    db_commit_and_close(cursor)
    

def get_guess_character(guess: Guess):
    cursor = connect_to_database()
    cursor.execute("SELECT * FROM characters WHERE name = ?", (guess.character_name,))
    row = cursor.fetchone()

    if row:
        character = Character(
            id=row[0],
            name=row[1],
            crew=row[2],
            gender=row[3],
            bounty=row[4]
        )
        return character
    else:
        return None
def get_secret_character():
    cursor = connect_to_database()
    cursor.execute("SELECT * FROM characters WHERE id = ?", (secret_character_id,))
    row = cursor.fetchone()

    if row:
        character = Character(
            id=row[0],
            name=row[1],
            crew=row[2],
            gender=row[3],
            bounty=row[4]
        )
        return character
    else:
        return None
    

