import json
import logging
from contextlib import aclosing

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from src.api.dependencies import Core, Owner
from src.application.qa import Question
from src.infrastructure.library import Busy, Missing

router = APIRouter(tags=["Questions"])
logger = logging.getLogger(__name__)


@router.post("/ask")
async def ask(core: Core, owner: Owner, question: Question):
    core.library.snapshot(owner, question.document_ids)
    if core.inflight >= core.settings.max_queries:
        raise Busy("Hệ thống đang bận. Hãy thử lại sau.")

    async def events():
        try:
            async with aclosing(core.ask(owner, question)) as stream:
                async for event in stream:
                    yield json.dumps(event, ensure_ascii=False) + "\n"
        except (Busy, Missing):
            yield (
                json.dumps(
                    {
                        "type": "error",
                        "message": "Tài liệu đã thay đổi hoặc phiên đã hết hạn. Hãy thử lại.",
                    }
                )
                + "\n"
            )
        except Exception:
            logger.exception("Question failed")
            yield (
                json.dumps(
                    {
                        "type": "error",
                        "message": "Không thể hoàn thành truy vấn. Kiểm tra dịch vụ và cấu hình mô hình.",
                    }
                )
                + "\n"
            )

    return StreamingResponse(
        events(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )
