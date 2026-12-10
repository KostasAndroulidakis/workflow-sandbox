import os

DATABASE_URL_VARIABLE = "DATABASE_URL"


def database_url() -> str:
    url = os.environ.get(DATABASE_URL_VARIABLE)
    if not url:
        raise RuntimeError(
            f"{DATABASE_URL_VARIABLE} is not set: run the command through the Makefile, which builds it from .env"
        )
    return url
