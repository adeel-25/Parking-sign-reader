import os
import sys
import time
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from paddleocr import PaddleOCR
from ultralytics import YOLO
from backend.campus_directory import search_campus_directory

from backend.sign_time import get_sign_status, parse_current_time

# The /docs test pages are turned off so the public cannot browse the API
app = FastAPI(
    title="ParkScan API",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Allow the web version of the app (a different website) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
OCR_FOLDER = PROJECT_ROOT / "ocr-testing"
API_FOLDER = PROJECT_ROOT / "api-testing"

# Load existing Gemini API key
load_dotenv(API_FOLDER / ".env")

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing from api-testing/.env")

# Initialize models once when the server starts
client = genai.Client(api_key=API_KEY)

# Updated YOLO26 v9 model
model = YOLO(str(OCR_FOLDER / "parking_sign_v9_best.pt"))

ocr = PaddleOCR(
    lang="en",
    # MKLDNN crashes on Windows, but it is safe and much faster on Linux (AWS).
    enable_mkldnn=(sys.platform != "win32"),
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
)

# Warm-up: the first run of each model is slow, so we do it at startup
# instead of on the user's first scan.
warmup_start = time.time()
try:
    warmup_image = np.full((240, 640, 3), 255, dtype=np.uint8)
    cv2.putText(
        warmup_image,
        "NO PARKING 8AM-6PM",
        (20, 140),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.5,
        (0, 0, 0),
        3,
    )
    model.predict(warmup_image, verbose=False)
    ocr.predict(warmup_image)
except Exception as e:
    print("Warm-up failed:", e)
elapsed = time.time() - warmup_start
print(f"Warm-up done in {elapsed:.2f}s")

ARROW_CLASSES = ["arrow_left", "arrow_right", "arrow_both"]

# ---------------------------------------------------------------
# Abuse protection
# ---------------------------------------------------------------
MAX_UPLOAD_BYTES = 10 * 1024 * 1024   # 10 MB per photo
SCANS_PER_MINUTE = 30                 # per IP address (people on the same Wi-Fi share one IP)
SCANS_PER_DAY = 300                   # total for this server per day

GEMINI_MODEL = "gemini-3.1-flash-lite"
GEMINI_ATTEMPTS = 3                   # retries when Gemini is busy

recent_scans = defaultdict(deque)
daily_scans = {"date": None, "count": 0}

MESSAGES = {
    "en": {
        "too_many": "Too many scans. Please wait a minute and try again.",
        "daily_limit": "The daily scan limit has been reached. Please try again tomorrow.",
        "too_large": "This photo is too large. Please use a photo under 10 MB.",
        "not_image": "Please upload an image.",
        "empty": "The image is empty. Please choose another photo.",
        "invalid": "This file could not be read as an image. Please choose another photo.",
        "no_signs": (
            "No parking sign was found in this photo. Try a closer, "
            "straight-on photo of the sign in good light."
        ),
        "failed": "Something went wrong while analyzing the photo. Please try again.",
        "ai_unavailable": (
            "The AI explanation is temporarily unavailable because the AI "
            "service is busy. Below are the sign text and the calculated "
            "status. Please try again in a minute for a full explanation."
        ),
    },
    "es": {
        "too_many": "Demasiados escaneos. Espere un minuto e inténtelo de nuevo.",
        "daily_limit": "Se alcanzó el límite diario de escaneos. Inténtelo de nuevo mañana.",
        "too_large": "Esta foto es demasiado grande. Use una foto de menos de 10 MB.",
        "not_image": "Por favor, suba una imagen.",
        "empty": "La imagen está vacía. Elija otra foto.",
        "invalid": "No se pudo leer este archivo como imagen. Elija otra foto.",
        "no_signs": (
            "No se encontró ninguna señal de estacionamiento en esta foto. "
            "Intente con una foto más cercana y de frente, con buena luz."
        ),
        "failed": "Algo salió mal al analizar la foto. Inténtelo de nuevo.",
        "ai_unavailable": (
            "La explicación de la IA no está disponible temporalmente porque "
            "el servicio de IA está ocupado. A continuación se muestran el "
            "texto de la señal y el estado calculado. Inténtelo de nuevo en "
            "un minuto para obtener una explicación completa."
        ),
    },
}


def message(language, key):
    return MESSAGES["es" if language == "es" else "en"][key]


def check_limits(request: Request, language: str):
    """Blocks a user who scans too fast and stops all scans after the daily cap."""
    forwarded = request.headers.get("x-forwarded-for", "")
    user_ip = forwarded.split(",")[0].strip() or (
        request.client.host if request.client else "unknown"
    )

    # Start a new daily count at midnight (New York time)
    today = datetime.now(ZoneInfo("America/New_York")).date()
    if daily_scans["date"] != today:
        daily_scans["date"] = today
        daily_scans["count"] = 0
        recent_scans.clear()

    now = time.time()
    user_scans = recent_scans[user_ip]
    while user_scans and now - user_scans[0] > 60:
        user_scans.popleft()
    if len(user_scans) >= SCANS_PER_MINUTE:
        raise HTTPException(status_code=429, detail=message(language, "too_many"))

    if daily_scans["count"] >= SCANS_PER_DAY:
        raise HTTPException(status_code=429, detail=message(language, "daily_limit"))

    user_scans.append(now)
    daily_scans["count"] += 1


async def read_image_upload(file: UploadFile, language: str):
    """Reads the uploaded photo with a size limit and returns an OpenCV image."""
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail=message(language, "not_image"))

    image_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(image_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=message(language, "too_large"))
    if not image_bytes:
        raise HTTPException(status_code=400, detail=message(language, "empty"))

    image_array = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail=message(language, "invalid"))
    return image


def ask_gemini(prompt):
    """
    Asks Gemini and retries when it is busy (for example a 503 error).
    Returns the explanation text, or None if Gemini is still unavailable.
    """
    for attempt in range(GEMINI_ATTEMPTS):
        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
            )
            text = (response.text or "").strip()
            if text:
                return text
            print(f"Gemini returned an empty answer (attempt {attempt + 1})")
        except Exception as error:
            print(f"Gemini error (attempt {attempt + 1}): {error}")
        if attempt < GEMINI_ATTEMPTS - 1:
            time.sleep(2 ** attempt)   # wait 1s, then 2s
    return None


@app.get("/")
def home():
    return {"message": "ParkScan backend is running"}

@app.get("/campus-directory/search")
def campus_directory_search(query: str = ""):
    results = search_campus_directory(query)

    return {
        "success": True,
        "query": query,
        "count": len(results),
        "results": results,
    }

@app.post("/analyze")
async def analyze_parking_sign(
    request: Request,
    file: UploadFile = File(...),
    language: str = Form("en"),
    current_time: str = Form("")
):
    check_limits(request, language)

    try:
        # Read uploaded photo (with a 10 MB limit)
        image = await read_image_upload(file, language)

        height, width = image.shape[:2]

        # Detect parking sign panels, arrows, and symbols
        print(f"Image size: {width}x{height}")

        yolo_start = time.perf_counter()
        results = model(image, conf=0.25)
        yolo_time = time.perf_counter() - yolo_start

        panels = []
        arrows = []
        symbols = []

        for result in results:
            for box in result.boxes:

                class_id = int(box.cls[0])
                class_name = model.names[class_id]
                confidence = float(box.conf[0])

                x1, y1, x2, y2 = map(
                    int, box.xyxy[0].tolist()
                )

                # Keep coordinates inside the image
                x1 = max(0, min(x1, width))
                x2 = max(0, min(x2, width))
                y1 = max(0, min(y1, height))
                y2 = max(0, min(y2, height))

                if x2 <= x1 or y2 <= y1:
                    continue

                detection = {
                    "class_name": class_name,
                    "confidence": confidence,
                    "box": [x1, y1, x2, y2],
                }

                if class_name == "parking_sign_panel":
                    panels.append(detection)

                elif class_name in ARROW_CLASSES:
                    arrows.append(detection)

                elif class_name in [
                    "night",
                    "no_parking_cleaning"
                ]:
                    symbols.append(detection)

        # Process signs from top to bottom
        panels.sort(key=lambda item: item["box"][1])

        all_signs = []
        prompt_signs = []
        sign_number = 0
        ocr_time = 0.0

        current_time = current_time.strip()[:100]
        now = parse_current_time(current_time) if current_time else None

        for panel in panels:

            x1, y1, x2, y2 = panel["box"]

            sign_crop = image[y1:y2, x1:x2]

            if sign_crop.size == 0:
                continue

            sign_number += 1

            # Extract text from the parking sign panel
            ocr_start = time.perf_counter()
            ocr_results = ocr.predict(sign_crop)
            ocr_time += time.perf_counter() - ocr_start
            sign_text = []

            for ocr_result in ocr_results:
                sign_text.extend(ocr_result["rec_texts"])

            # Find arrows belonging to this panel
            matching_arrows = []

            for arrow in arrows:
                ax1, ay1, ax2, ay2 = arrow["box"]

                arrow_center_x = (ax1 + ax2) / 2
                arrow_center_y = (ay1 + ay2) / 2

                # Match arrows whose center lies inside the panel
                if (
                    x1 <= arrow_center_x <= x2
                    and y1 <= arrow_center_y <= y2
                ):
                    matching_arrows.append(
                        arrow["class_name"]
                    )

            # Find symbols belonging to this panel
            matching_symbols = []

            for symbol in symbols:
                sx1, sy1, sx2, sy2 = symbol["box"]

                symbol_center_x = (sx1 + sx2) / 2
                symbol_center_y = (sy1 + sy2) / 2

                if (
                    x1 <= symbol_center_x <= x2
                    and y1 <= symbol_center_y <= y2
                ):
                    matching_symbols.append(
                        symbol["class_name"]
                    )

            # Build information for Gemini
            sign_info = f"Sign {sign_number}:\n"

            if sign_text:
                sign_info += "\n".join(sign_text)
            else:
                sign_info += "No readable text detected."

            if matching_arrows:
                directions = ", ".join(
                    sorted(set(matching_arrows))
                )
                sign_info += (
                    f"\nDetected arrow directions: {directions}"
                )
            else:
                sign_info += "\nArrow direction: Not detected"

            if matching_symbols:
                detected_symbols = ", ".join(
                    sorted(set(matching_symbols))
                )
                sign_info += (
                    f"\nDetected symbols: {detected_symbols}"
                )

            all_signs.append(sign_info)

            # Calculated status for Gemini only (not shown as OCR text)
            if current_time:
                status = get_sign_status(sign_text, now, matching_symbols)
                prompt_signs.append(
                    sign_info + f"\nStatus right now (calculated): {status}"
                )
            else:
                prompt_signs.append(sign_info)

        # Keep the existing response structure
        if not panels or not all_signs:
            return {
                "success": False,
                "message": message(language, "no_signs"),
                "ocr_text": "",
                "explanation": "",
                "sign_count": 0,
            }

        ocr_text = "\n\n".join(all_signs)
        prompt_sign_text = "\n\n".join(prompt_signs)

        time_section = ""
        if current_time:
            time_section = f"""
Current local date and time for the user: {current_time}

Each sign above includes a "Status right now (calculated)" line.
It was calculated by code from the sign text and the current time
and is always correct.

For each sign, after explaining it, add a line that starts with
"Right now: " followed by that sign's calculated status, copied
exactly and completely. Do not shorten it, reword it, add to it,
or change any days or times. If responding in Spanish, translate
it accurately without changing its meaning.
"""

        # Gemini prompt with language support,
        # arrow directions, and symbol interpretation
        prompt = f"""
Respond in {"Spanish" if language == "es" else "English"}.
Translate the explanation only. Preserve all original sign text,
numbers, days, times, and restrictions accurately.

The following information was extracted from NYC parking
signs using YOLO object detection and PaddleOCR.

Each numbered sign represents a separate detected panel.

The information includes:
1. OCR text extracted from each panel.
2. Directional arrows detected by YOLO.
3. Parking-related symbols detected by YOLO.

Detected parking sign information:

{prompt_sign_text}

Explain each sign separately in simple language for the user.

Arrow meanings:
- arrow_left: The sign's restriction points left.
- arrow_right: The sign's restriction points right.
- arrow_both: The sign's restriction points both left and right.

These directions are relative to the photographed sign.
Do not assume the direction of travel or the exact street
boundaries.

Symbol meanings:
- night: A nighttime-related symbol was detected.
- no_parking_cleaning: A street-cleaning-related symbol
  was detected.

A detected symbol does not establish exact restrictions,
days, or times by itself.

{time_section}
Important rules:
- Keep the answer short.
- Use plain text only without Markdown symbols.
- Explain each sign separately.
- Include exact days, times, restrictions, and exceptions
  only when supported by the extracted text.
- Explain arrow directions when detected.
- Use only the arrows and symbols listed under each sign.
- Do not assign arrows or symbols from one sign to another.
- Do not invent missing information.
- Do not invent fines, towing rules, or exceptions.
- Do not assume different signs apply to the same space.
- Do not define or expand legal terms such as
  "No Standing" or "No Parking."
- Simply state that the listed restriction applies during
  the displayed days and times.
- If an arrow is not detected, say its direction is unknown.
- If OCR text is unclear or incomplete, say so.
- YOLO detections may be incorrect.
- Never claim that parking is definitely legal based
  only on this analysis.
"""

        gemini_start = time.perf_counter()
        explanation = ask_gemini(prompt)
        gemini_time = time.perf_counter() - gemini_start

        print(
            f"Timing | YOLO: {yolo_time:.2f}s | "
            f"OCR ({sign_number} panels): {ocr_time:.2f}s | "
            f"Gemini: {gemini_time:.2f}s"
        )

        # If Gemini is still busy, show the sign text and the calculated status
        if not explanation:
            fallback = [message(language, "ai_unavailable")]
            for sign_info in prompt_signs:
                fallback.append(
                    sign_info.replace("Status right now (calculated):", "Right now:")
                )
            explanation = "\n\n".join(fallback)

        return {
            "success": True,
            "ocr_text": ocr_text,
            "explanation": explanation,
            "sign_count": sign_number,
            "warning": (
                "AI explanations are for guidance only. "
                "Always check the physical parking signs."
            ),
        }

    except HTTPException:
        raise
    except Exception as error:
        print(f"Analysis error: {error}")
        raise HTTPException(
            status_code=500,
            detail=message(language, "failed")
        )


@app.post("/analyze-campus")
async def analyze_campus_sign(
    request: Request,
    file: UploadFile = File(...),
    language: str = Form("en")
):
    check_limits(request, language)

    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Please upload an image."
        )

    try:
        image_bytes = await file.read(MAX_UPLOAD_BYTES + 1)

        if len(image_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=message(language, "too_large")
            )

        if not image_bytes:
            raise HTTPException(
                status_code=400,
                detail="Image is empty."
            )

        image_array = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if image is None:
            raise HTTPException(
                status_code=400,
                detail="Invalid image file."
            )

        # Campus signs use OCR on the full image.
        # The parking-specific YOLO model is not used.
        ocr_results = ocr.predict(image)
        extracted_lines = []

        for ocr_result in ocr_results:
            extracted_lines.extend(ocr_result["rec_texts"])

        extracted_lines = [
            str(line).strip()
            for line in extracted_lines
            if str(line).strip()
        ]

        if not extracted_lines:
            return {
                "success": False,
                "message": "No readable campus sign text detected.",
                "ocr_text": "",
                "explanation": "",
                "sign_count": 0
            }

        ocr_text = "\n".join(extracted_lines)

        prompt = f"""
Respond in {"Spanish" if language == "es" else "English"}.
Translate the explanation only. Preserve original room numbers,
building names, locations, and other sign details accurately.

The following text was extracted from a campus room
or building sign using OCR:

{ocr_text}

Explain the campus sign in clear, simple language.

Instructions:
- Identify room numbers, building names, locations,
  directions, opening hours, and restrictions if present.
- Explain what the sign tells students or visitors.
- Preserve exact numbers, times, and instructions.
- Do not invent missing information.
- Do not assume directions or locations not shown.
- If text is incomplete or unclear, say so.
- Keep the explanation concise and use plain text.
"""

        response = client.models.generate_content(
            model="gemini-3.1-flash-lite",
            contents=prompt,
        )

        explanation = (response.text or "").strip()

        if not explanation:
            raise HTTPException(
                status_code=502,
                detail="AI did not return an explanation."
            )

        return {
            "success": True,
            "ocr_text": ocr_text,
            "explanation": explanation,
            "sign_count": 1,
            "warning": (
                "AI explanations are for guidance only. "
                "Always check the physical campus sign."
            )
        }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Campus analysis error: {error}")
        raise HTTPException(
            status_code=500,
            detail="Unable to analyze the campus sign."
        )