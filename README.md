# ParkScan – Parking Sign and Campus Room Reader

ParkScan is a mobile application designed to help users understand parking restrictions and campus signs using computer vision, Optical Character Recognition (OCR), and Artificial Intelligence (AI).

Users capture or upload a photo of a parking sign or a campus room sign. The backend detects the sign panels and the directional arrows and parking symbols on them, extracts the text, and generates a plain-language explanation of the restrictions in English or Spanish.

This project is being developed as part of our Computer Science capstone project at Brooklyn College.

## Try It

ParkScan is deployed and can be used on any phone without installing anything:

**https://parking-sign-reader.netlify.app**

- The web app is hosted on Netlify. The backend runs on AWS Lambda.
- On iPhone or Android, the site can be added to the home screen to open like an app.
- The same app also runs as a native mobile app through Expo Go (see [Installation and Setup](#installation-and-setup)).
- The first scan after the backend has been idle can take longer while the models load.

## Project Features

### Parking Sign Reader
- Capture parking sign images using the phone camera.
- Select existing images from the photo library.
- Preview and enlarge the selected image before analysis.
- Detect individual parking sign panels using a custom-trained YOLO26 model (v9).
- Detect directional arrows (left, right, and both directions) and parking symbols (nighttime and street-cleaning symbols).
- Match each detected arrow and symbol to the sign panel it belongs to.
- Extract text from each detected sign panel using PaddleOCR.
- Interpret each sign separately using Google Gemini, using the OCR text plus the arrows and symbols matched to that panel.
- Show a **"Right now"** status for each sign based on the phone's current date and time: whether the restriction is in effect, when it ends or next starts, and the latest time to move a car on time-limited signs.
- Display the number of detected signs, the AI explanation, and the extracted text.
- Identify unclear or incomplete information instead of guessing missing restrictions.

### Campus Sign Reader
- Capture or upload a photo of a campus room or building sign.
- Extract text from the full image using PaddleOCR.
- Use Gemini to explain room numbers, building names, locations, directions, hours, and restrictions shown on the sign.

### Campus Directory
- Search Brooklyn College departments by name, room number, or building.
- The directory is stored in a SQLite database on the backend and served by the `/campus-directory/search` endpoint.
- The app downloads the directory and saves it on the device, so searches also work offline.

### Language Support
- English and Spanish interface.
- The preferred language is selected in **Settings** and saved on the device.
- The selected language is sent to the backend, and Gemini returns the explanation in that language while preserving the original sign text, numbers, days, and times.

### Scan History
- Successful scans are saved automatically on the device.
- Up to 50 recent scans are kept.
- Saved scans can be opened to review the detected sign count, AI explanation, and extracted text.
- Individual scans can be deleted.

### Planned Features
- Reading explanations aloud using text-to-speech (in progress).
- Additional accessibility improvements.

## Technologies Used

| Component | Technology |
|---|---|
| Mobile Frontend | React Native, Expo (SDK 58), Expo Router, TypeScript |
| On-Device Storage | AsyncStorage (language preference and scan history) |
| Backend | Python, FastAPI, Uvicorn |
| Object Detection | YOLO26 (Ultralytics), custom v9 model |
| Text Recognition | PaddleOCR |
| AI Interpretation | Google Gemini API |
| Dataset Preparation | Roboflow |
| Campus Database | SQLite |
| Backend Hosting | AWS Lambda (Docker container), Amazon ECR, Amazon EventBridge |
| Web Hosting | Netlify |
| Continuous Deployment | GitHub Actions |
| Version Control | Git, GitHub |

## YOLO v9 Model

The backend uses the custom model at `ocr-testing/parking_sign_v9_best.pt`. It replaces the earlier v6 model (`ocr-testing/parking_sign_v6_best.pt`, kept in the repository for reference). The earlier model only detected sign panels. The v9 model detects these classes:

| Class | Meaning |
|---|---|
| `parking_sign_panel` | An individual parking sign panel |
| `arrow_left` | Arrow pointing left |
| `arrow_right` | Arrow pointing right |
| `arrow_both` | Arrow pointing both left and right |
| `night` | Nighttime-related symbol |
| `no_parking_cleaning` | Street-cleaning-related symbol |

**Matching arrows and symbols to panels:** After detection, the backend calculates the center point of each arrow and symbol. An arrow or symbol is assigned to a panel when its center falls inside that panel's bounding box. This keeps each sign's arrows and symbols attached to the correct panel when several signs appear in one photo. Panels are processed from top to bottom.

Arrow directions are reported relative to the photographed sign. They do not identify the direction of travel or exact street boundaries.

## Current Progress

### 1. OCR Research and Testing
- Researched and tested Tesseract, EasyOCR, and PaddleOCR.
- Tested OCR performance on real parking sign images.
- Identified difficulties recognizing small, distant, and multiple signs.
- Compared OCR results to determine a suitable approach for the application.
- Selected PaddleOCR for integration with the parking sign processing pipeline.

### 2. Parking Sign Detection
- Collected parking sign images for testing.
- Created and annotated a custom NYC parking sign dataset using Roboflow.
- Trained a YOLO26 model to detect individual parking sign panels.
- Tested the model on additional parking sign images.
- Experimented with different YOLO model versions.
- Implemented sign detection and cropping before text recognition.
- Trained the YOLO26 v9 model to also detect directional arrows and parking symbols.

### 3. YOLO and PaddleOCR Integration
- Integrated YOLO object detection with PaddleOCR.
- Developed testing scripts to process detected parking sign regions.
- Tested extracting text from individual sign panels.
- Continued evaluating detection and recognition accuracy for complex parking signs.

### 4. Gemini AI Testing
- Configured the Gemini API for parking sign interpretation.
- Developed and tested prompts for explaining parking restrictions.
- Tested single signs, multiple signs, and incomplete OCR text.
- Tested campus directions, building hours, and signs containing multiple instructions.
- Improved prompts to reduce unsupported assumptions.
- Added guidance warnings to help users understand that explanations should be verified against posted signs.

### 5. Backend Development
- Developed a Python backend using FastAPI.
- Created the `/analyze` endpoint for parking sign analysis and the `/analyze-campus` endpoint for campus sign analysis.
- Integrated YOLO detection, PaddleOCR text extraction, and Gemini interpretation into the backend.
- Upgraded the backend to the YOLO26 v9 model with arrow and symbol detection.
- Implemented matching of arrows and symbols to individual sign panels.
- Added English and Spanish response support.
- Implemented image validation and structured analysis responses.
- Successfully tested the backend locally.
- Verified that the backend can be reached from the mobile device over the local network.

### 6. Mobile Frontend Development
- Developed the ParkScan mobile interface using React Native, Expo, and TypeScript.
- Created the home screen with parking and campus scanning options.
- Added camera and photo library image selection.
- Implemented image preview and full-screen image viewing.
- Implemented image uploads to the backend.
- Developed interface components for displaying the sign count, OCR text, and AI explanations.
- Added loading and error handling states.
- Added the Settings screen with English and Spanish language selection.
- Added the Scan History screen with saved scan details and deletion.

### 7. Real-Time Parking Status
- Moved the time comparison out of Gemini into `backend/sign_time.py`, which calculates the status in code so the results are consistent and testable.
- The app sends the phone's current date and time with each scan.
- Handles day ranges, multiple day groups on one sign, overnight times, midnight and noon, "All Days", school days (Monday to Friday), `EXCEPT` days, time limits, commercial vehicle signs, and no-parking/no-standing signs.
- Gemini includes the calculated status in its explanation without changing it.

### 8. Campus Directory
- Created a SQLite database of Brooklyn College departments, rooms, and buildings.
- Added the `/campus-directory/search` endpoint and an offline cache in the app.

### 9. Deployment and Performance
- Added abuse protection: scan limits per network (30 per minute) and per server (300 per day), a 10 MB photo limit, image type checks, and Gemini retries with a basic fallback explanation when Gemini is unavailable.
- Moved the backend URL into the `EXPO_PUBLIC_API_BASE_URL` setting instead of hard-coding it.
- Packaged the backend as a Docker image and deployed it to AWS Lambda with a public function URL.
- Added a GitHub Actions workflow that builds the image and updates Lambda on every push to `main` that changes the backend.
- Deployed the web version of the app to Netlify, which rebuilds on every push to `main`.
- Reduced waiting time: a schedule pings the backend every 5 minutes to keep it ready, the models are warmed up when a server starts, and the app waits up to 180 seconds. A typical scan went from about 46 seconds to about 10–20 seconds.

**Current Status:** The full parking sign pipeline (YOLO v9 detection, arrow and symbol matching, PaddleOCR, and Gemini interpretation) and the campus sign pipeline (PaddleOCR and Gemini) are implemented, together with the real-time parking status, the SQLite campus directory, English and Spanish support, and on-device scan history. The app is deployed (web app on Netlify, backend on AWS Lambda) and has been tested on several phones, including live camera scans by other users. Text-to-speech is in progress.

## System Architecture

ParkScan has two main parts:

- **Mobile app (`frontend/`):** An Expo app that captures or selects photos, converts them to JPEG, and sends them to the backend together with the user's selected language and the current time. It displays the results and saves them to scan history on the device. The same code runs as a native app (Expo Go) and as a web app.
- **Backend (`backend/main.py`):** A FastAPI server that loads the YOLO v9 model, PaddleOCR, and the Gemini client once at startup, then processes each uploaded image.

| Endpoint | Method | Purpose |
|---|---|---|
| `/` | GET | Health check. Returns `ParkScan backend is running`. |
| `/analyze` | POST | Parking sign analysis. Form fields: `file` (image), `language` (`en` or `es`), `current_time` (the phone's date and time). |
| `/analyze-campus` | POST | Campus sign analysis. Form fields: `file` (image), `language` (`en` or `es`). |
| `/campus-directory/search` | GET | Campus directory search. Query parameter: `query` (empty returns the full directory). |

### Parking Sign Pipeline

1. **Image Input:** The user captures or selects a parking sign image. The app converts it to JPEG and uploads it.
2. **Object Detection:** YOLO v9 detects sign panels, directional arrows, and parking symbols.
3. **Panel Matching:** Arrows and symbols are assigned to the panel that contains their center point.
4. **Image Cropping:** Each detected panel is cropped, ordered from top to bottom.
5. **OCR:** PaddleOCR extracts the text from each cropped panel.
6. **Real-Time Status:** `sign_time.py` compares each sign's days and times with the phone's current time.
7. **AI Interpretation:** Gemini receives the text, arrows, symbols, and calculated status for each panel and explains each sign separately in the selected language.
8. **Results:** The app displays the sign count, explanation, extracted text, and warnings, and saves the scan to history.

**Processing Pipeline:**

Camera / Image Upload → YOLO v9 Detection (panels, arrows, symbols) → Arrow and Symbol Matching → Panel Cropping → PaddleOCR → Real-Time Status → Gemini AI → Results Display → Scan History

### Campus Sign Pipeline

Camera / Image Upload → PaddleOCR (full image) → Gemini AI → Results Display → Scan History

The parking-specific YOLO model is not used for campus signs.

### Deployment

| Part | Where it runs | How it updates |
|---|---|---|
| Web app | Netlify (`frontend/`, built with `npx expo export --platform web`) | Rebuilds automatically on every push to `main` |
| Backend | AWS Lambda (us-east-2), Docker image stored in Amazon ECR | `.github/workflows/deploy-backend.yml` builds the image and updates Lambda on pushes to `main` that change the backend |
| Keep-warm | Amazon EventBridge schedule | Pings the backend every 5 minutes |

- The `Dockerfile` installs CPU-only PyTorch and the Python packages, downloads the PaddleOCR models during the build, and includes the AWS Lambda Web Adapter so the FastAPI server runs on Lambda unchanged.
- The Gemini API key is stored as a Lambda environment variable and is never committed to the repository.
- GitHub Actions signs in to AWS with a short-lived role (OpenID Connect), so no AWS keys are stored in GitHub.

## Testing and Evaluation

### OCR Testing
Tesseract, EasyOCR, and PaddleOCR were evaluated using parking sign images. Testing showed that directly applying OCR to complex images can produce inaccurate or incomplete text, particularly when signs are small or contain multiple panels.

Object detection was introduced to isolate individual signs before OCR processing.

### YOLO Testing
A custom parking sign dataset was created and annotated using Roboflow. YOLO models were trained and tested to identify individual parking sign panels.

Testing included evaluating detection performance on different parking sign images and experimenting with updated model versions. The v9 model added classes for directional arrows and parking symbols.

### Gemini API Testing

**Test 1 – Single Parking Sign**

Tested whether Gemini could explain a single parking restriction while preserving the correct days, times, and exceptions.

**Test 2 – Multiple Parking Signs**

Tested whether Gemini could explain multiple parking restrictions separately. The prompt was refined after early responses combined restrictions or included unsupported information.

**Test 3 – Incomplete OCR Text**

Tested whether Gemini could recognize missing information without inventing details.

**Test 4 – Campus Signs**

Tested campus directions, building hours, and multiple instructions to evaluate how the AI handled different types of sign information.

### Backend Testing
- Tested the FastAPI backend locally.
- Tested the image processing pipeline with parking sign images.
- Verified the backend's accessibility from a mobile device on the same network.
- Tested image uploads from the Expo mobile application.

## Project Structure

The repository is organized into the following main directories:

- **frontend/** – React Native and Expo mobile application.
  - `src/app/` – Screens and navigation (Expo Router).
  - `src/config/api.ts` – Backend URL, read from `EXPO_PUBLIC_API_BASE_URL`.
  - `src/components/parking-scanner.tsx` – Parking and campus scanner screen, including the campus directory search.
  - `src/storage/campus-directory.ts` – Offline cache of the campus directory.
  - `src/components/scan-history-screen.tsx` and `src/storage/scan-history.ts` – Scan history.
  - `src/components/settings-screen.tsx` – Language settings.
  - `src/i18n/translations.ts` – English and Spanish interface text.
- **backend/** – FastAPI backend.
  - `main.py` – Endpoints, detection, OCR, Gemini, and abuse protection.
  - `sign_time.py` – Real-time parking status calculation.
  - `campus_directory.py`, `campus_directory.db`, `create_database.py`, `import_departments.py` – Campus directory database and search.
  - `requirements.txt` – Python dependencies.
- **Dockerfile** – Backend container image used for AWS Lambda.
- **.github/workflows/deploy-backend.yml** – Builds and deploys the backend to AWS.
- **ocr-testing/** – OCR experiments, YOLO testing scripts, and trained model weights (`parking_sign_v6_best.pt`, `parking_sign_v9_best.pt`).
- **api-testing/** – Gemini API testing scripts and the `.env` file containing the Gemini API key (an `.env.example` template is provided).

## Installation and Setup

These instructions are for running ParkScan locally for the first time on Windows. The backend runs on your computer, and the mobile app runs on your phone through Expo Go.

> **Just want to work on the app?** You can skip steps 3–7 and point the app to the deployed backend instead (see step 8).

> **Note:** These steps were written from the current project files. A full clean installation on a new machine has not been tested yet. If you run into a problem, please open an issue.

### 1. Prerequisites

Install the following before you begin:

| Tool | Notes |
|---|---|
| [Git](https://git-scm.com/downloads) | Used to clone the repository. |
| [Python 3.11](https://www.python.org/downloads/) | During installation, check **Add Python to PATH**. |
| [Node.js](https://nodejs.org/) (LTS) | Includes **npm**. |
| [Expo Go](https://expo.dev/go) | Install on your iPhone or Android phone. The installed Expo Go version must support the project's Expo SDK (SDK 58). |

You also need a **Google Gemini API key**, which you can create in [Google AI Studio](https://aistudio.google.com/).

Check that the tools are installed:

```powershell
git --version
py -3.11 --version
node --version
npm --version
```

### 2. Clone the Repository

```powershell
git clone https://github.com/adeel-25/Parking-sign-reader.git
cd Parking-sign-reader
```

All remaining commands assume you start in the repository root folder.

### 3. Create and Activate a Python Virtual Environment

From the repository root:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
```

When the environment is active, your terminal prompt starts with `(.venv)`.

> **PowerShell tip:** If activation fails with a message about running scripts being disabled, run this once and then try again:
>
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
>
> In Command Prompt (cmd), use `.venv\Scripts\activate.bat` instead.

### 4. Install Backend Dependencies

With the virtual environment active:

```powershell
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```

This installs FastAPI, Uvicorn, PaddleOCR, PaddlePaddle, Ultralytics (YOLO), PyTorch, OpenCV, and the Gemini SDK. The download is large and may take several minutes.

### 5. Add Your Gemini API Key

Copy the example environment file:

```powershell
copy api-testing\.env.example api-testing\.env
```

Open `api-testing/.env` in a text editor and replace the placeholder with your own key:

```
GEMINI_API_KEY=your_gemini_api_key_here
```

> **Never commit your `.env` file or share your API key.** The `.env` file is already listed in `.gitignore`.

### 6. Start the FastAPI Backend

From the repository root, with the virtual environment active:

```powershell
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

- `--host 0.0.0.0` allows your phone to reach the backend over the local network.
- Startup can take a while because the YOLO model, PaddleOCR, and the Gemini client are loaded at startup.
- **On the first run, PaddleOCR may download its OCR models.** This requires an internet connection and can take several minutes. Later runs use the downloaded models.

Check that the backend is running by opening this address in a browser on your computer:

```
http://localhost:8000
```

You should see:

```json
{"message": "ParkScan backend is running"}
```

Leave this terminal open while you use the app.

### 7. Find Your Computer's IPv4 Address

Open a new terminal and run:

```powershell
ipconfig
```

Find the network adapter you are currently using (usually **Wireless LAN adapter Wi-Fi**) and copy its **IPv4 Address**, for example `192.168.1.25`.

> Your IP address can change when you switch networks or reconnect. If the app stops connecting, check this value again.

### 8. Point the App to Your Backend

Create a file named `.env.local` in the `frontend` folder with your computer's IPv4 address and port `8000`:

```
EXPO_PUBLIC_API_BASE_URL=http://YOUR_IPV4_ADDRESS:8000
```

For example:

```
EXPO_PUBLIC_API_BASE_URL=http://192.168.1.25:8000
```

To use the deployed backend instead of running it on your computer, set the value to the AWS Lambda URL (ask a team member for it).

All endpoints use this address. `.env.local` is listed in `.gitignore`, so it stays on your computer. If no value is set, the app uses `http://localhost:8000`.

### 9. Install Frontend Dependencies

In a new terminal (the backend should keep running in the first one):

```powershell
cd frontend
npm ci
```

`npm ci` installs the exact dependency versions listed in `frontend/package-lock.json`.

### 10. Start Expo

From the `frontend` folder:

```powershell
npx expo start
```

A QR code appears in the terminal.

### 11. Connect Your Phone and Test the App

1. Connect your **computer and phone to the same Wi-Fi network** (or connect the computer to your phone's hotspot).
2. Open the QR code:
   - **Android:** Scan it with the Expo Go app.
   - **iPhone:** Scan it with the Camera app, then open it in Expo Go.
3. Before testing the app, open `http://YOUR_IPV4_ADDRESS:8000` in your phone's browser to confirm the phone can reach the backend.
4. In ParkScan, choose **Parking Sign Scanner** or **Campus Rooms**, take or upload a photo, and tap **Analyze**.
5. Optionally, change the language in **Settings** and review saved results in **Scan History**.

### 12. Troubleshooting

**The app shows "Unable to connect to the backend" or the analysis never finishes**
- Make sure the backend terminal is still running and shows no errors.
- Confirm that `EXPO_PUBLIC_API_BASE_URL` in `frontend/.env.local` matches your computer's current IPv4 address and uses port `8000`.
- Make sure the computer and phone are on the same network. Guest or public Wi-Fi networks often block connections between devices.
- Make sure the backend was started with `--host 0.0.0.0`.
- Open `http://YOUR_IPV4_ADDRESS:8000` in the phone's browser. If it does not load, the problem is the network or firewall, not the app.
- Windows Firewall may block incoming connections. When Windows asks, allow Python on **Private networks**, or add an inbound rule for TCP port `8000`. Also check that your Wi-Fi network is set to **Private** in Windows settings.
- After changing `frontend/.env.local`, stop Expo and start it again with `npx expo start`, because the value is read when Expo starts.

**The backend stops with `GEMINI_API_KEY is missing from api-testing/.env`**
- Confirm that the file is named exactly `.env` (not `.env.txt`) and is in the `api-testing` folder.
- Confirm that the line reads `GEMINI_API_KEY=your_key` with no quotes or spaces around `=`.
- Restart the backend after editing the file.

**The analysis fails with "Unable to analyze the parking sign" or "Unable to analyze the campus sign"**
- Check the backend terminal for the full error message.
- If the message mentions an invalid API key, authentication, permission, or quota, verify your key in Google AI Studio, update `api-testing/.env`, and restart the backend.

**`uvicorn` is not recognized, or modules such as `fastapi` cannot be found**
- Activate the virtual environment (`.venv\Scripts\activate`) and run the command from the repository root.

**Expo Go reports an incompatible SDK version**
- Update Expo Go to the latest version from your phone's app store.

## Current Limitations

- Detection accuracy may vary depending on image quality, lighting, distance, angle, and the number of signs.
- Directional arrows and parking symbols are detected automatically but may be missed or misclassified.
- Arrows and symbols are matched to panels by their center point, which may fail when detections overlap neighboring panels.
- Only two parking symbol types (`night` and `no_parking_cleaning`) are currently detected.
- Arrow directions are relative to the photo and do not identify street boundaries or the direction of travel.
- OCR may produce incomplete or incorrect text when signs are blurry or difficult to read.
- AI-generated explanations depend on the accuracy of detection and extracted text and should not replace checking official posted parking restrictions.
- Campus sign photo analysis relies on OCR and Gemini only. Room lookups use the separate campus directory search.
- Text-to-speech is still in progress.
- Scan history is stored only on the device and is not synced between devices.
- OCR is the slowest step on the cloud server (about 4 seconds per sign panel).
- The first scan on a newly started server takes longer while the models load. This happens after a deployment or when several people scan at the same moment.
- Scan limits are counted separately on each server, so the total daily limit grows when AWS starts more servers.
- The backend's free AWS account is currently limited to 3 GB of memory, which also limits CPU speed.
- iPhone users use the web app or Expo Go. Publishing to the App Store requires a paid Apple developer account.
- A clean installation on a new machine has not been fully tested yet.

## Next Steps

- Finish text-to-speech for reading explanations aloud.
- Test PaddleOCR's lighter models to make scans faster.
- Improve parking sign, arrow, and symbol detection accuracy, and add more symbol types.
- Test the complete application with additional real-world NYC parking signs.
- Continue improving handling of multiple signs and unclear restrictions.
- Compare Gemini API interpretation with a local LLM approach.
- Test the installation steps on a clean machine.
- Improve the user interface and accessibility.
- Build an installable Android app and publish to the app stores.
- Store scan limits in a shared database so they apply across all servers.

## Project Team

Developed by:

- **Muhammad Adeel Ashraf**
- **Fahad Haider**

Brooklyn College – Computer Science Capstone Project

## Disclaimer

ParkScan is an educational project currently under development. Parking sign interpretations generated by the application may contain errors or incomplete information. Users should always verify parking restrictions using official posted signs and applicable regulations.
