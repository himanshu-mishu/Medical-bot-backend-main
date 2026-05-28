# HealthMate Medical Chatbot — Backend

Backend API for the HealthMate medical Q&A chatbot. Provides JWT auth, session-based chat with conversation history, and RAG (retrieval-augmented generation) over a medical knowledge base using LangChain, Groq, and Pinecone.

## Features

- **Auth:** Signup, login, JWT access tokens (1-hour expiry)
- **Chat:** Medical Q&A with RAG over Pinecone; conversation history per session
- **Sessions:** Per-user sessions with titles (first message); list and fetch history
- **Storage:** MongoDB for users and session chat history (messages as `id`, `role`, `content`)
- **Safety:** Prompt restricts answers to health/medical topics; off-topic and greetings handled explicitly

## Tech Stack

- **Python 3.12+**
- **Flask** — API server
- **Flask-JWT-Extended** — JWT auth
- **Flask-PyMongo** — MongoDB
- **LangChain** — RAG, chat history, prompts
- **LangChain-Groq** — LLM (e.g. Llama)
- **Pinecone** — vector store for medical docs
- **FastEmbed** — embeddings (via helper)
- **Gunicorn** — production WSGI server

## Prerequisites

- Python 3.12+
- MongoDB (e.g. Atlas) — connection string with TLS (certifi used for SSL)
- Pinecone index — medical documents embedded and indexed
- Groq API key — for the LLM

## Environment Variables

Create a `.env` file in the project root (do not commit it):

```env
# Required
MONGODB_URI=mongodb+srv://<user>:<password>@<cluster>.mongodb.net/<dbname>
GROQ_API_KEY=<your-groq-api-key>
JWT_SECRET_KEY=<strong-random-secret>

# Optional
ALLOWED_ORIGINS=http://localhost:5173,https://your-frontend.vercel.app
```

| Variable           | Description                                      |
|--------------------|--------------------------------------------------|
| `MONGODB_URI`      | MongoDB connection string (Atlas or local)      |
| `GROQ_API_KEY`     | Groq API key for the LLM                         |
| `JWT_SECRET_KEY`   | Secret used to sign/verify JWT access tokens      |
| `ALLOWED_ORIGINS`  | Comma-separated CORS origins (defaults include localhost and a Vercel URL) |

## Installation

```bash
cd Server
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Run

**Development:**

```bash
python app.py
```

Server runs at `http://localhost:5000` (or the host/port you configure).

**Production (e.g. Gunicorn):**

```bash
gunicorn -c gunicorn.conf.py app:app
```

## API Overview

| Method | Endpoint                    | Auth   | Description                    |
|--------|-----------------------------|--------|--------------------------------|
| GET    | `/`                         | No     | Health check                   |
| POST   | `/signup`                   | No     | Register (name, email, password) |
| POST   | `/login`                   | No     | Login → `access_token`         |
| GET    | `/me`                      | JWT    | Current user profile           |
| GET    | `/sessions`                | JWT    | List current user’s sessions   |
| GET    | `/chat/history/<session_id>` | JWT  | Get session messages          |
| POST   | `/chat`                    | JWT    | Send message; returns `response`, `session_id` |

**Chat request body:** `{ "input": "user message", "session_id": "uuid" }`  
**Chat response:** `{ "response": "assistant reply", "session_id": "uuid" }`  
**Session history response:** `{ "session_id", "title", "messages": [{ "id", "role", "content" }, ...] }`

All JWT routes expect: `Authorization: Bearer <access_token>`.

## Project Structure

```
Server/
├── app.py           # Flask app, routes, RAG chain, MongoDB
├── prompt.py        # System and chat-history prompts for the LLM
├── helper.py        # Embeddings, document loaders, chat history helpers
├── store.py         # Optional in-memory store utilities
├── requirements.txt
├── gunicorn.conf.py
├── .env             # Not committed; see Environment Variables
└── README.md
```

## Security Notes

- Do not commit `.env` or any file containing secrets.
- Use a strong, random `JWT_SECRET_KEY`.
- In production, use HTTPS and restrict `ALLOWED_ORIGINS` to your frontend.
- MongoDB connection uses TLS; certifi is used for the CA bundle where needed.

