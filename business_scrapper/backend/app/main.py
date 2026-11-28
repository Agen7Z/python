from fastapi import FastAPI
from .routes import auth, search, logs

app = FastAPI()

app.include_router(auth.router)
app.include_router(search.router)
app.include_router(logs.router)

@app.get("/")
def read_root():
    return {"message": "Lead Intelligence System"}