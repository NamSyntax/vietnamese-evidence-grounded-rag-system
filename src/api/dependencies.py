from typing import Annotated
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from src.application.qa import Application
from src.infrastructure.library import Missing


def application(request: Request) -> Application:
    return request.app.state.core


Core = Annotated[Application, Depends(application)]
bearer = HTTPBearer(auto_error=False)


def authorize(
    core: Core, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> str:
    if credentials:
        try:
            return core.library.authenticate(credentials.credentials)
        except Missing:
            pass
    raise HTTPException(
        401, "Phiên đã hết hạn. Hãy mở phiên mới.", headers={"WWW-Authenticate": "Bearer"}
    )


Owner = Annotated[str, Depends(authorize)]
