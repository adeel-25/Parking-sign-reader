# ParkScan – Parking Sign and Campus Room Reader

ParkScan is a mobile app that helps people understand NYC parking signs and find their way around Brooklyn College. Users take or upload a photo of a parking sign, and the app detects each sign, reads its text, and explains the rules in plain English or Spanish, including whether parking is allowed **right now**.

Brooklyn College – Computer Science Capstone Project

## Try It

**https://parking-sign-reader.netlify.app**

- Works on any phone or computer browser, with nothing to install.
- On iPhone or Android, the site can be added to the home screen to open like an app.
- The same app also runs as a native mobile app through Expo Go (see [Running Locally](#running-locally)).
- The first scan after the backend has been idle can take longer while the models load.

## Features

### Parking Sign Scanner
- Take a photo or choose one from the photo library.
- Detects each sign panel, directional arrows (left, right, both) and parking symbols (night, street cleaning) with a custom-trained YOLO26 model (v9).
- Matches each arrow and symbol to the sign it belongs to, even when several signs are on one pole.
- Reads the text on each sign with PaddleOCR.
- Shows a **"Right now"** status for each sign: whether the restriction is in effect, when it ends or next starts, and the latest time to move a car on time-limited signs.
- Explains each sign separately with Google Gemini and points out unclear text instead of guessing.

### Campus Directory
- Search Brooklyn College departments by name, room number or building.
- Stored in a SQLite database; the app saves a copy on the device so search works offline.
- Campus signs can also be photographed and explained.

### More
- English and Spanish interface and explanations.
- Scan history saved on the device (up to 50 scans).
- Text-to-speech for reading explanations aloud (in progress).

## Technologies

| Component | Technology |
|---|---|
| Mobile and Web App | React Native, Expo (SDK 58), Expo Router, TypeScript |
| On-Device Storage | AsyncStorage |
| Backend | Python, FastAPI, Uvicorn |
| Object Detection | YOLO26 (Ultralytics), custom v9 model |
| Text Recognition | PaddleOCR |
| AI Explanations | Google Gemini API |
| Campus Database | SQLite |
| Dataset Preparation | Roboflow |
| Hosting | AWS Lambda (Docker), Amazon ECR, Netlify |
| Continuous Deployment | GitHub Actions |

## How It Works

### Parking Sign Pipeline

Photo → YOLO v9 detection (panels, arrows, symbols) → Arrow and symbol matching → Panel cropping → PaddleOCR → Real-time status → Gemini explanation → Results and scan history

1. **Detection:** YOLO v9 finds each sign panel, arrow and symbol.
2. **Matching:** Each arrow and symbol is assigned to the panel that contains its center point. Panels are processed from top to bottom.
3. **OCR:** PaddleOCR reads the text of each cropped panel.
4. **Real-time status:** `sign_time.py` compares the sign's days and times with the phone's current time. This is calculated in code, not by the AI, so the result is consistent. It handles day ranges, overnight times, "All Days", school days, `EXCEPT` days, time limits and commercial vehicle signs.
5. **Explanation:** Gemini explains each sign in the selected language using the text, arrows, symbols and calculated status. If Gemini is unavailable, a basic explanation is shown instead.

### YOLO v9 Classes

| Class | Meaning |
|---|---|
| `parking_sign_panel` | An individual sign panel |
| `arrow_left`, `arrow_right`, `arrow_both` | Directional arrows |
| `night` | Nighttime symbol |
| `no_parking_cleaning` | Street-cleaning symbol |

### API Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/` | GET | Health check |
| `/analyze` | POST | Parking sign analysis. Form fields: `file`, `language` (`en`/`es`), `current_time` |
| `/analyze-campus` | POST | Campus sign analysis. Form fields: `file`, `language` |
| `/campus-directory/search` | GET | Campus directory search. Query parameter: `query` |

### Deployment

| Part | Where it runs | How it updates |
|---|---|---|
| Web app | Netlify | Rebuilds on every push to `main` |
| Backend | AWS Lambda (Docker image in Amazon ECR) | GitHub Actions builds and deploys on pushes to `main` that change the backend |
| Keep-warm | Amazon EventBridge | Pings the backend every 5 minutes |

- The backend has scan limits (30 per minute per network, 300 per day per server), a 10 MB photo limit and image type checks.
- The models are warmed up when a server starts, so a typical scan takes about 10–20 seconds.
- The Gemini API key is stored only on AWS and is never committed to the repository.

## Project Structure

- **frontend/** – Expo app (mobile and web).
  - `src/app/` – Screens and navigation.
  - `src/components/` – Scanner, scan history and settings screens.
  - `src/config/api.ts` – Backend URL, read from `EXPO_PUBLIC_API_BASE_URL`.
  - `src/storage/` – Scan history and offline campus directory.
  - `src/i18n/translations.ts` – English and Spanish text.
- **backend/** – FastAPI backend.
  - `main.py` – Endpoints, detection, OCR, Gemini and scan limits.
  - `sign_time.py` – Real-time parking status.
  - `campus_directory.py`, `campus_directory.db` – Campus directory search and database.
  - `requirements.txt` – Python dependencies.
- **ocr-testing/** – Trained YOLO models (`parking_sign_v9_best.pt`) and testing scripts.
- **api-testing/** – Gemini testing scripts and `.env.example`.
- **Dockerfile** – Backend container image for AWS Lambda.
- **.github/workflows/deploy-backend.yml** – Backend deployment workflow.

## Running Locally

You need [Git](https://git-scm.com/downloads), [Python 3.11](https://www.python.org/downloads/), [Node.js](https://nodejs.org/) (LTS), the [Expo Go](https://expo.dev/go) app on your phone, and a [Google Gemini API key](https://aistudio.google.com/). These steps are for Windows.

### 1. Clone the repository

```powershell
git clone https://github.com/adeel-25/Parking-sign-reader.git
cd Parking-sign-reader
```

### 2. Start the backend

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r backend/requirements.txt
copy api-testing\.env.example api-testing\.env
```

Open `api-testing/.env` and add your key: `GEMINI_API_KEY=your_key_here`. Then start the server:

```powershell
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in a browser. You should see `{"message": "ParkScan backend is running"}`. The first start can take several minutes while PaddleOCR downloads its models.

> **Only working on the app?** Skip this step and use the deployed backend URL in step 3 (ask a team member for it).

### 3. Point the app to the backend

Find your computer's IPv4 address with `ipconfig`, then create `frontend/.env.local`:

```
EXPO_PUBLIC_API_BASE_URL=http://YOUR_IPV4_ADDRESS:8000
```

`.env.local` is ignored by Git, so it stays on your computer.

### 4. Start the app

In a new terminal:

```powershell
cd frontend
npm ci
npx expo start
```

Scan the QR code with Expo Go (Android) or the Camera app (iPhone). Your phone and computer must be on the same Wi-Fi network. To run the web version instead, press `w`.

### Troubleshooting

- **"Unable to connect":** Make sure the backend is running, the IP address in `.env.local` is current, and both devices are on the same network. Open `http://YOUR_IPV4_ADDRESS:8000` in the phone's browser to test. Windows Firewall may need to allow Python on private networks.
- **After editing `.env.local`:** Stop Expo and run `npx expo start` again.
- **`GEMINI_API_KEY is missing`:** Make sure the file is named exactly `.env` in the `api-testing` folder.
- **`uvicorn` not recognized:** Activate the virtual environment first (`.venv\Scripts\activate`).

## Limitations

- Accuracy depends on photo quality, lighting, distance and angle.
- Arrows and symbols can be missed, and only two symbol types are detected.
- Arrow directions are relative to the photo, not to the street.
- OCR is the slowest step (about 4 seconds per sign on the cloud server).
- The first scan on a newly started server takes longer while the models load.
- iPhone users use the web app or Expo Go; publishing to the App Store requires a paid Apple developer account.
- Explanations should always be checked against the posted signs.

## Future Work

- Finish text-to-speech.
- Faster OCR with lighter PaddleOCR models.
- More symbol types and more real-world testing.
- Installable Android and iPhone apps.

## Team

- **Muhammad Adeel Ashraf**
- **Fahad Haider**

## Disclaimer

ParkScan is an educational project. Its explanations may contain errors or miss information. Always follow the official posted parking signs and regulations.
