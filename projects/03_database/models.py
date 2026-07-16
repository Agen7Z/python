

from pydantic import BaseModel


class Pokemon(BaseModel):
    id: int | None = None
    name: str
    type: str
    level: int
    
