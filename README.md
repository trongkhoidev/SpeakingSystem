<div align="center">
  <h1>🎓 LexiLearn: Advanced IELTS Speaking System</h1>
  <p><strong>A premium, AI-powered IELTS Speaking assessment and practice platform.</strong></p>

  <p>
    <img src="https://img.shields.io/badge/React-19-blue?style=for-the-badge&logo=react" alt="React" />
    <img src="https://img.shields.io/badge/FastAPI-0.109+-009688?style=for-the-badge&logo=fastapi" alt="FastAPI" />
    <img src="https://img.shields.io/badge/SQL_Server-Azure-0078D4?style=for-the-badge&logo=microsoft-sql-server" alt="SQL Server" />
    <img src="https://img.shields.io/badge/OpenAI-Transcription-412991?style=for-the-badge&logo=openai" alt="OpenAI Transcription" />
    <img src="https://img.shields.io/badge/Google_Gemini-GenAI-orange?style=for-the-badge&logo=google" alt="Google Gemini" />
  </p>
</div>

---

## 📖 Introduction

**LexiLearn Speaking System** is an EdTech platform designed to simulate the IELTS Speaking Test environment. It combines **Speech Recognition (STT)**, transparent acoustic diagnostics, and **Large Language Models (LLMs)** to provide transcript-grounded learning feedback.

Whether users are practicing a topic or taking a timed mock exam, the system evaluates language criteria and returns a compatibility pronunciation estimate. That estimate is diagnostic until a validated phoneme-level engine is added.

## ⚙️ How It Works (System Architecture)

The current C4 views (Context, Container, Component, Code, Dynamic and Deployment), with source references and editable PlantUML, are in [docs/architecture](docs/architecture/README.md).

The system operates through a sophisticated, multi-stage pipeline:

### 🏛️ High-Level Architecture Flow

```mermaid
graph TD
    %% Entities
    User((👨‍🎓 User))
    FE[💻 React Frontend<br/>MediaRecorder API]
    BE[⚙️ FastAPI Backend<br/>Token & Logic Service]
    DB[(🗄️ SQL Server<br/>Wallets & Sessions)]
    Whisper[☁️ OpenAI Transcription<br/>Authoritative Transcript]
    LLM[🧠 Google Gemini<br/>Linguistic Evaluation]

    %% Flow
    User -- "Records Audio" --> FE
    FE -- "Sends Audio Blob" --> BE
    BE -- "Validates Tokens" --> DB
    BE -- "Sends normalized WAV" --> Whisper
    Whisper -- "Returns transcript &<br/>timing evidence" --> BE
    BE -- "Sends Transcript" --> LLM
    LLM -- "Returns Lexical/Grammar<br/>Analysis & Sub-bands" --> BE
    BE -- "Aggregates Final<br/>IELTS Band Score" --> DB
    BE -- "Sends JSON Result" --> FE
    FE -- "Displays Color-Coded<br/>Feedback" --> User

    %% Styling
    classDef frontend fill:#61DAFB,stroke:#000,stroke-width:1px,color:#000;
    classDef backend fill:#009688,stroke:#000,stroke-width:1px,color:#FFF;
    classDef ai fill:#0078D4,stroke:#000,stroke-width:1px,color:#FFF;
    classDef db fill:#F2C811,stroke:#000,stroke-width:1px,color:#000;
    
    class FE frontend;
    class BE backend;
    class Whisper,LLM ai;
    class DB db;
```

### 🧠 The Assessment Pipeline

1. **Audio Acquisition:** The React frontend captures user audio via the native `MediaRecorder` API, providing visual feedback of voice activity.
2. **Authoritative Transcription:** The backend normalizes the recording to 16 kHz WAV and sends it to OpenAI `gpt-transcribe` with English and IELTS context hints. `whisper-1` remains selectable through `OPENAI_TRANSCRIPTION_MODEL` only for temporary timestamp compatibility. Acoustic values shown by the current UI are diagnostic proxies, not phoneme-level or official IELTS pronunciation scores.
3. **Linguistic Evaluation:** The generated text transcript is forwarded to an LLM (Google Gemini / GPT-4o / DeepSeek). The AI acts as a certified IELTS examiner, analyzing the transcript for:
   - Idiomatic language and high-level vocabulary (C1/C2 words).
   - Complex grammatical structures vs. repeated simple sentences.
   - Grammatical errors (and provides corrected suggestions).
4. **Scoring & Aggregation:** The backend combines timing diagnostics with the LLM's linguistic metrics and returns the existing UI contract. Pronunciation remains explicitly marked diagnostic until a validated pronunciation engine or calibrated model is added.
5. **Token Economy:** The transaction is logged, and tokens are deducted from the user's `UserTokenWallet` based on their active subscription tier.

### 💰 Token Economy & Subscription Logic

```mermaid
sequenceDiagram
    participant U as 👨‍🎓 User
    participant F as 💻 Frontend
    participant B as ⚙️ Backend
    participant DB as 🗄️ Database

    U->>F: Clicks "Start Practice/Test"
    F->>B: Request Session Initialization
    B->>DB: Fetch UserTokenWallet & Plan Code
    
    alt Insufficient Tokens
        DB-->>B: Return Error (Balance < Cost)
        B-->>F: HTTP 402 Payment Required
        F-->>U: Prompt to Upgrade/Top-up Plan
    else Sufficient Tokens
        B->>DB: Deduct Tokens (Dynamic based on Tier)
        B->>DB: Initialize TestSession
        B-->>F: Session Started successfully
        F-->>U: Begins recording
    end
```


## ✨ Core Features

### 🎙️ Student Capabilities
* **Interactive Mock Exams:** Full simulations covering Part 1, Part 2 (Cue Card with 1-min prep), and Part 3.
* **Targeted Practice:** Browse hundreds of topics and practice specific questions at will.
* **Color-Coded Feedback:** Word-by-word recognition-confidence feedback and highlights for advanced vocabulary. The colors are not phoneme-level pronunciation grades.
* **Token Wallet System:** A dynamic credit system where practices and tests cost tokens. Users can upgrade plans or claim daily guest rewards.
* **Guest Trials:** Device-fingerprint-based tracking allows new users to try the system without creating an account.

### 🛡️ Administrative Control
* **Dashboard Overview:** Real-time metrics on user growth, active sessions, and revenue.
* **Dynamic Subscription Plans:** Manage plan pricing (Free, Basic, Plus) and token consumption rates directly from the UI without touching code.
* **User Management:** Inspect user test histories, grant/revoke tokens manually, and suspend abusive accounts.
* **Question Bank Management:** Add, edit, or categorize IELTS questions and topics.

## 🏗️ Technology Stack

**Frontend Architecture:**
* **React 19 & TypeScript:** Strongly typed, modern UI.
* **Vite:** Blazing fast build tooling.
* **Tailwind CSS & Framer Motion:** Responsive, glass-morphism designs with fluid micro-animations.
* **Zustand / Context API:** Global state management for authentication and wallets.

**Backend Architecture:**
* **FastAPI (Python):** High-performance asynchronous API handling.
* **SQLAlchemy & PyODBC:** ORM layer connecting to an **Azure SQL Server** database.
* **JWT Authentication:** Secure, stateless session management with Google OAuth integration.

**AI & External Services:**
* **OpenAI Transcription:** `gpt-transcribe` is the default authoritative English transcript provider.
* **Google Generative AI (Gemini):** Advanced semantic analysis and grammar correction.
* **Browser Speech Recognition:** Optional local live preview; the saved transcript always comes from the backend provider.
* **Azure Blob Storage:** Persistent storage for user audio records.

## 🚀 Getting Started

### 1. Prerequisites
* Python 3.11+
* Node.js 18+
* An active **SQL Server** instance (e.g., Azure SQL).
* API keys for **OpenAI** and the configured LLM provider (Google Gemini by default).

### 2. Backend Setup
```bash
# Navigate to backend
cd backend

# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# --> Edit .env to add your SQL Server connection string and API keys

# Apply database migrations (Alembic) and load starter questions (re-runnable)
alembic upgrade head
python seed_questions.py

# Start the server (also runs `alembic upgrade head` on startup)
python main.py
# Server will start on http://localhost:8000
```

#### Database migrations
Schema changes are managed with Alembic (`backend/alembic`, config in `backend/alembic.ini`; the URL is built from `app.core.config.settings`).
* Apply: `alembic upgrade head` (the app also does this on every boot and refuses to start if a migration fails).
* New change: `alembic revision -m "message"` and write the upgrade/downgrade by hand.
* `0001` is an idempotent baseline: it creates missing tables and adds only the missing legacy columns.
* `0002` renames `azure_result` to `speech_diagnostics` and drops the unused `completeness_score` on `practice_answers` and `test_answers`.

**Production deploy note (one time):** the existing production database has no `alembic_version` table. No manual `alembic stamp` is needed: on first deploy `0001` runs idempotently against it (existing tables and columns are skipped), then `0002` applies. Take a database backup before the first deploy since `0002` drops a column.

### 3. Frontend Setup
```bash
# Navigate to frontend
cd frontend

# Install packages
npm install

# Configure environment
cp .env.example .env
# --> Ensure VITE_API_URL points to your backend (http://localhost:8000/api/v1)

# Start development server
npm run dev
# App will be accessible at http://localhost:5173
```

## 🗄️ Database Schema Snapshot
The system relies on a tightly integrated relational schema:
* `users`: OAuth integration and core profile.
* `user_token_wallets`: Tracks balance, plan tiers, and billing cycles.
* `practice_sessions` & `practice_answers`: Granular tracking of casual practice attempts.
* `test_sessions` & `test_answers`: Official mock test attempts linking back to `exam_sets`.
* `billing_plans`: Dynamic pricing configurations managed by admins.

## 📜 License
This project is proprietary and confidential. Unauthorized copying, distribution, or modification is strictly prohibited.

---
*Built with ❤️ to empower language learners worldwide.*
