from fastapi import APIRouter, HTTPException, Request

from cockpit.config.store import Config, ConfigStore

router = APIRouter()


def get_store(request: Request) -> ConfigStore:
    return request.app.state.store


@router.get("/config")
def read_config(request: Request) -> Config:
    return get_store(request).load()


@router.put("/config")
def write_config(config: Config, request: Request) -> Config:
    if config.vault_path is not None and not config.vault_path.is_dir():
        raise HTTPException(status_code=422, detail="Vault path is not a directory")
    stored = get_store(request).load()
    config.study_calendar_id = stored.study_calendar_id
    config.read_calendars = stored.read_calendars
    get_store(request).save(config)
    request.app.state.index.refresh_watching()
    return config
