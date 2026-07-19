from pydantic import BaseModel


class Character(BaseModel):
    name: str
    crew: str
    gender: str
    bounty: int
    

class Guess(BaseModel):
    character_name: str
    
