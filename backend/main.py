from fastapi import FastAPI

app = FastAPI(
    title="Cogniflow AI",
    description="Enterprise GenAI and intelligent workflow automation.",
    version="0.1.0"
)


@app.get("/")
def root():
    return {
        "application": "Cogniflow AI",
        "version": "0.1.0"
    }


@app.get("/health")
def health_check():
    return {
        "status": "ok"
    }