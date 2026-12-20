from fastapi import APIRouter, Request

from cockpit import setup_checks
from cockpit.api.routes.config import get_store
from cockpit.setup_checks import CheckResult

router = APIRouter()


@router.get("/setup/status")
def setup_status(request: Request) -> list[CheckResult]:
    config = get_store(request).load()
    vault = config.vault_path or request.app.state.settings.vault_path
    return [
        setup_checks.check_vault(vault),
        setup_checks.check_claude(),
        setup_checks.check_anki(),
        setup_checks.check_gh(),
        setup_checks.check_models(config.embedding_model),
    ]
