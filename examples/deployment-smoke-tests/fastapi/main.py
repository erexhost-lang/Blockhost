from fastapi import FastAPI

app = FastAPI(title="BlockHost FastAPI Upload Test")


@app.get("/")
def home():
    return {"status": "ok", "check": "FASTAPI_OK", "message": "FastAPI upload is live"}


@app.get("/health")
def health():
    return {"status": "healthy"}
