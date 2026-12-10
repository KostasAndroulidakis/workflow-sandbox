from fastapi import FastAPI

from reading_list import health

app = FastAPI(title="Reading list")
app.include_router(health.router)
