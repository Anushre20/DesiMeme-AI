from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response

from app.services.image_service import MAX_UPLOAD_BYTES, CutoutError, extract_subject

router = APIRouter(prefix="/api", tags=["Sticker"])


@router.post("/sticker/cutout")
def sticker_cutout(file: UploadFile = File(...)) -> Response:
    """Remove the background of an uploaded image.

    Accepts JPG/PNG/WEBP (max 10 MB) and returns an RGBA PNG of the extracted
    subject with a genuinely transparent background.
    """
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    try:
        png = extract_subject(data)
    except CutoutError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": 'inline; filename="desimeme-cutout.png"'},
    )
