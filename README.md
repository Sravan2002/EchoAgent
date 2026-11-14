# EchoAgent

**An AI-powered personal communication assistant.**

EchoAgent is a personal project I'm building to make everyday communication easier to manage using AI.

The idea came from a simple problem: we can't always attend calls or respond to messages, but that doesn't mean communication has to stop. Whether I'm busy with work, travelling, or unavailable for some other reason, EchoAgent is intended to help manage communication based on the situation.

The goal is to have one place where I can manage how I communicate with different people, without having to manually handle every interaction.

## What I'm Building

EchoAgent is being developed around a few communication modes:

- **Normal Mode** – Regular communication.
- **Busy Mode** – Manage incoming communication when I'm occupied.
- **Emergency Mode** – Give priority to urgent communication.
- **Travel Mode** – Handle communication while travelling.
- **Hospital Mode** – Manage communication when I'm at a hospital or unavailable.
- **Broadcast Mode** – Send updates to multiple selected contacts.

Apart from these modes, the application is being designed to support:

- AI-generated messages based on the situation and contact context.
- Memory for storing useful information about contacts.
- Scheduled communication.
- Call history and conversation management.
- Caller intent and urgency analysis.
- AI-powered voice communication.

Some of these are already part of the application, while others are still under development.

## How It Works

The project has two main parts:

**Mobile Application**

The mobile application is built using Flutter. It acts as the main interface for selecting communication modes, managing contacts, and interacting with EchoAgent.

**Backend**

The backend is built using Python and FastAPI. It handles API requests, message generation, call sessions, transcript processing, and AI-related operations.

The backend is designed with separate components for transcription, analysis, and classification. This makes it easier to experiment with different AI and speech-processing providers without changing the entire application.

## Tech Stack

| Area | Technologies |
|---|---|
| Mobile | Flutter, Dart |
| Android | Kotlin |
| Backend | Python, FastAPI |
| AI Integration | OpenAI-compatible APIs, OpenRouter |
| Agent Frameworks | LangChain, LangGraph |
| Database | SQLite |
| Speech Processing | STT provider integration architecture |
| Voice | ElevenLabs (explored) |
| Telephony | Twilio (explored) |
| Version Control | Git, GitHub |

## Backend Design

One of the important parts of EchoAgent is its call-processing pipeline.

It is currently structured around three components:

**Transcriber:** Responsible for converting supported audio input into transcript segments.

**Analyzer:** Processes the transcript to identify information such as intent, urgency, tone, and summary.

**Classifier:** Uses the available information to determine the appropriate communication mode. It is designed to return an unknown result when there isn't enough reliable information.

The current implementation includes mock components for testing the complete processing flow. These are not real speech-recognition or production AI integrations.

I'm also working on evaluating speech-to-text providers, particularly for Telugu, English, and conversations where both languages are used together.

## Development Progress

This is an ongoing project, and I'm developing it in stages.

| Phase | Work |
|---|---|
| 1 | Initial Flutter application and backend setup |
| 2 | Call sessions, transcript models, and API persistence |
| 3 | Mock end-to-end call-processing pipeline |
| 4 | AI provider research and architecture design |
| 5 | Backend authentication and security improvements |
| 6 | Speech-to-text evaluation and benchmark development |

The backend currently has a growing automated test suite. At the latest Phase 5 checkpoint, 86 backend tests were passing.

## What's Next?

The next areas I'm focusing on are:

- Evaluating speech-to-text providers for Telugu and English.
- Improving the accuracy of transcription and language detection.
- Integrating a real transcription provider after benchmarking.
- Connecting call-processing information to the Flutter interface.
- Building a more detailed call history and transcript screen.
- Adding caller intent, urgency, and conversation summaries to the application.
- Exploring practical ways to support incoming and outgoing AI-assisted calls.

One of the bigger technical challenges is accessing cellular call audio on Android. A regular Android application does not have unrestricted access to both sides of a SIM-based phone conversation. I'm still exploring what can realistically be achieved without requiring users to change their existing phone numbers.

## Current Limitations

EchoAgent is still under active development.

- The current transcription pipeline includes mock implementations.
- Real-time cellular call transcription is not implemented.
- Full AI-powered incoming and outgoing calling is not yet available.
- Production-level data encryption and user-level identity management are still being worked on.

I want to keep the distinction between what's implemented and what's planned clear as the project evolves.

## Project Structure

The repository contains the mobile application, backend, and supporting development files.

```text
EchoAgent/
├── backend/
├── mobile/
├── docs/
├── .gitignore
└── README.md
```

## Running Locally

### Backend

```bash
cd backend
python -m venv .venv
```

Activate the environment on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the required environment variables using the backend's `.env.example` file, then start the application using the configured FastAPI entry point.

API documentation is available at:

`http://127.0.0.1:8000/docs`

### Mobile Application

```bash
cd mobile
flutter pub get
flutter run
```

*These instructions may need minor adjustments depending on the current repository structure and backend configuration.*

## About

EchoAgent is an independent project that I'm developing to explore how AI can be used to make personal communication more intelligent and convenient.

The project is still evolving, and I'll keep updating this repository as new features and integrations are developed.

**GitHub:** [Sravan2002](https://github.com/Sravan2002)

