from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from spatial import search

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)


@app.get("/pick")
def pick():
    return search()


app.mount("/", StaticFiles(directory="hunt", html=True))
