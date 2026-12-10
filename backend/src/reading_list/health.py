from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from reading_list.database import application_engine, is_database_reachable


class Health(BaseModel):
    database: Literal["reachable", "unreachable"]


router = APIRouter()


def probe_database() -> bool:
    return is_database_reachable(application_engine())


@router.get("/api/health")
def read_health(response: Response, database_reachable: Annotated[bool, Depends(probe_database)]) -> Health:
    if not database_reachable:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Health(database="unreachable")
    return Health(database="reachable")
