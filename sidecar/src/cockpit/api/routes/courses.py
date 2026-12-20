from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cockpit.api.routes.config import get_store
from cockpit.vault.courses import Course, create_course, list_courses

router = APIRouter()


class NewCourse(BaseModel):
    name: str


def vault_of(request: Request) -> tuple[Path, str]:
    config = get_store(request).load()
    vault = config.vault_path or request.app.state.settings.vault_path
    if vault is None or not vault.is_dir():
        raise HTTPException(status_code=409, detail="Vault is not configured")
    return vault, config.courses_dir


@router.get("/courses")
def courses(request: Request) -> list[Course]:
    vault, courses_dir = vault_of(request)
    return list_courses(vault, courses_dir)


@router.post("/courses", status_code=201)
def new_course(body: NewCourse, request: Request) -> Course:
    vault, courses_dir = vault_of(request)
    try:
        return create_course(vault, courses_dir, body.name)
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid course name") from error
    except FileExistsError as error:
        raise HTTPException(status_code=409, detail="Course already exists") from error
