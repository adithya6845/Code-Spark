# Code-Spark

Code-Spark contains an Android prototype branded **EduSuccess AI**, with a Campus Connect discovery flow, and a separate Python FastAPI backend for campus queries and teacher voice-call workflows. The Android app is the primary application; the backend can be run independently.

The repository includes demo data and prototype screens. Provider-backed actions require the relevant third-party credentials and services; not every screen or integration is a production-ready service.

## What is implemented

### Android app

The native Kotlin/Jetpack Compose app starts at the EduSuccess AI onboarding screen. Its navigation includes sign-in/role selection and student learning, voice-assistant, assignment-grading, progress, classroom analytics, student-risk, intervention, institution-management, offline-mode, prediction-report, and celebration screens. A Campus Bot entry opens the Campus Connect research/discovery flow, with result, match explanation, conversation-starter, and chat screens.

EduSuccess data is loaded from CSV files in `app/src/main/assets`; campus profile, project, placement, and research data is loaded from JSON assets. The repository code identifies the EduSuccess CSV datasets as synthetic demo data. AI-related app flows use configured Databricks, OpenAI, or NVIDIA providers where available and include local fallback behavior in the relevant clients.

### FastAPI backend

`backend campus/main.py` exposes:

- `GET /` and `GET /api/health` for service status.
- `POST /api/ask` for a natural-language campus query. The Genie service uses Databricks when configured and otherwise returns a simulated response.
- `POST /api/simulate` for a demo scenario response.
- `GET /api/teacher/students`, `POST /api/teacher/call-student`, and `GET /api/teacher/call-status/{execution_id}` for the Bolna voice workflow and the included student CSV data.

The Android app has its own provider clients; this backend is a separately runnable service. The teacher routes currently check an `X-User-Role` header only. That caller-supplied value is not authentication or authorization suitable for a deployed service; do not expose these routes as protected endpoints without adding a real identity/authorization layer.

## Requirements

- Android Studio with Android SDK Platform 35 installed.
- JDK 21 for the Gradle daemon (the app source/target compatibility is Java 17).
- Python 3 and pip for the backend (dependencies are pinned in `backend campus/requirements.txt`; the repository does not declare a minimum Python version).

The Android module targets SDK 35 and supports API 26 and newer. The checked-in Gradle wrapper uses Gradle 8.9.

## Run the Android app

1. Open this repository root in Android Studio and allow Gradle sync to complete.
2. Select an API 26+ emulator or connected device and run the `app` configuration.

Alternatively, from the repository root:

```bash
./gradlew :app:assembleDebug
```

On Windows, use `gradlew.bat :app:assembleDebug`. Android SDK Platform 35 must be installed and Android Studio/Gradle must be able to locate the SDK.

### Optional Android provider configuration

The Gradle build reads these values from the root `local.properties` file or the corresponding environment variables:

- `DATABRICKS_HOST`
- `DATABRICKS_TOKEN`
- `DATABRICKS_SPACE_ID`
- `OPENAI_API_KEY`
- `NVIDIA_API_KEY`

Only configure credentials when you intend to use the corresponding live integrations. `local.properties` is ignored by Git; do not commit credentials or place them in source files. Provider-dependent actions may use their implemented local fallback when credentials are absent or a provider request fails.

## Run the FastAPI backend

From the repository root:

```bash
cd "backend campus"
python3 -m venv .venv
# Activate the environment: source .venv/bin/activate (Linux/macOS)
# On Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` only for integrations you plan to use, replacing example values with your own credentials. Then start the service:

```bash
python main.py
```

By default, the backend listens on `0.0.0.0:8000`; `HOST` and `PORT` can override this. With Databricks credentials omitted, `/api/ask` uses the local simulated Genie response. The teacher call endpoints require `BOLNA_API_KEY` and `BOLNA_AGENT_ID`; actual calls also contact Bolna. Do not commit `.env`.

When the server is running, its FastAPI/OpenAPI UI is at `http://localhost:8000/docs`.

## Validation

There are no Android unit or instrumentation test sources in the repository. To compile the debug app (with Android SDK 35 installed), run:

```bash
./gradlew :app:assembleDebug
```

The two Python files named as tests are live provider smoke-test scripts, not isolated unit tests: `backend campus/test_genie.py` contacts Databricks, and `test_nvidia_api.py` contacts NVIDIA and may prompt for a key. Do not run them without the appropriate credentials and an intention to make those external requests. A dependency-free backend syntax check is:

```bash
cd "backend campus"
python -m compileall -q main.py services
```

## Main paths

```text
app/src/main/java/com/example/collisionengine/   Android app, screens, navigation, data, and provider clients
app/src/main/assets/                              Android CSV and JSON demo assets
backend campus/main.py                            FastAPI entry point and routes
backend campus/services/                          Databricks Genie and Bolna integrations
backend campus/.env.example                       Backend configuration template
```
