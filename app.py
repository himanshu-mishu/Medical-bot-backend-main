from flask import Flask, jsonify, request
from dotenv import load_dotenv
import os
import uuid
from prompt import system_prompt, chat_history_prompt
from langchain.chains.retrieval import create_retrieval_chain
from langchain.chains.history_aware_retriever import create_history_aware_retriever
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain_core.prompts import ChatPromptTemplate , MessagesPlaceholder
from flask import Flask, jsonify
from helper import (
    download_embeddings,
    get_by_session_id,
    print_chat_history,
    session_store,
    clear_session,
    clear_all_sessions,
)
from langchain_groq import ChatGroq
from langchain_pinecone import PineconeVectorStore
from flask_cors import CORS
from langchain_core.runnables.history import RunnableWithMessageHistory
from flask_pymongo import PyMongo

from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    jwt_required,
    get_jwt_identity
)
import bcrypt
import psutil
from google.oauth2 import id_token
from google.auth.transport import requests as grequests
from dotenv import load_dotenv




# =========================
# Load environment
# =========================
load_dotenv()

app = Flask(__name__)

# print(os.getenv("GROQ_API_KEY"))
# =========================
# CORS configuration
# =========================
# CORS: allow frontend origins (local + Vercel). Add more via env ALLOWED_ORIGINS (comma-separated).
_origins = [
    "http://localhost:5173",
    "https://medical-chatbot-frontend-8xc4.vercel.app"
]

_env_origins = os.getenv("ALLOWED_ORIGINS", "").strip()
if _env_origins:
    _origins = [o.strip() for o in _env_origins.split(",") if o.strip()] or _origins

# CORS(app, resources={
#     r"/*": {
#         "origins": _origins,
#         "methods": ["GET", "POST", "OPTIONS"],
#         "allow_headers": ["Content-Type", "Authorization"],
#         "expose_headers": [],
#         "supports_credentials": False,
#     }
# })

CORS(
    app,
    resources={
        r"/*": {
            "origins": _origins,
            "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization"],
            "supports_credentials": False,
        }
    }
)


# =========================
# MongoDB setup
# =========================
print(os.getenv("MONGODB_URI"))
app.config["MONGO_URI"] = os.getenv("MONGODB_URI")
mongo = PyMongo(app)

app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY")
from datetime import timedelta
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=1)
jwt = JWTManager(app)

users_collection = mongo.db.users
chat_history_collection = mongo.db.chat_history
print("Database name:", mongo.db.name)
print(users_collection.name)


# =========================
# User login & signup and details
# =========================
@app.route("/signup", methods=["POST"])
def signup():
    data = request.json

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    # Validate input
    if not email or not password:
        return jsonify({"message": "Email and password required"}), 400

    email = str(email).strip()
    password = str(password)   # Convert to string safely

    if users_collection.find_one({"email": email}):
        return jsonify({"message": "User already exists"}), 400

    hashed_pw = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())

    users_collection.insert_one({
        "name": name,
        "email": email,
        "password": hashed_pw,
        "provider": "local",
        "Sessions": [] 
    })

    return jsonify({"message": "User created successfully"}), 201


@app.route("/login", methods=["POST"])
def login():
    data = request.json
    email = data.get("email")
    password = data.get("password")

    print(email, password)

    if not email or not password:
        return jsonify({"message": "Email and password required"}), 400

    # Convert safely to string
    email = str(email).strip()
    password = str(password)

    user = users_collection.find_one({"email": email})

    if not user:
        return jsonify({"message": "Invalid credentials"}), 401

    # Compare hashed password
    if not bcrypt.checkpw(
        password.encode("utf-8"),
        user["password"]
    ):
        return jsonify({"message": "Invalid credentials"}), 401

    access_token = create_access_token(identity=email)

    return jsonify({
        "message": "Login successful",
        "access_token": access_token
    }), 200

@app.route("/google-login", methods=["POST"])
def google_login():
    try:
        data = request.get_json()

        email = data.get("email")
        name = data.get("name")

        if not email:
            return jsonify({"message": "Email required"}), 400

        user = users_collection.find_one({"email": email})

        if not user:
            users_collection.insert_one({
                "name": name,
                "email": email,
                "provider": "google",
                "Sessions": []
            })

        access_token = create_access_token(identity=email)

        return jsonify({
            "message": "Google login successful",
            "access_token": access_token
        }), 200

    except Exception as e:
        print("Google Login Error:", str(e))
        return jsonify({
            "message": "Google login failed"
        }), 500

@app.route("/me", methods=["GET"])
@jwt_required()
def get_current_user():
    try:
        email = get_jwt_identity()

        user = mongo.db.users.find_one(
            {"email": email},
            {"_id": 0, "password": 0}  # exclude sensitive fields
        )

        if not user:
            return jsonify({"error": "User not found"}), 404

        return jsonify(user), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =========================
# DB session history endpoint
# =========================
@app.route("/db-test")
def db_test():
    return {"status": "ok", "db": mongo.db.name}

# @app.route("/add-data", methods=["POST"])
def add_data():
    data = request.get_json()
    mongo.db.collection.insert_one(data)
    return {"status": "ok", "data": data}


def store_session_history(session_id):
    try:
        mongo.db.collection.update_one({"session_id": session_id}, {"$push": {"chat_history": {"input": input, "response": response}}})
        return {"status": "ok"}
    except Exception as e:
        print("ERROR:", str(e))
        return jsonify({"error": str(e)}), 500

def store_chat_history(input, response, session_id):
    """Store a user/assistant turn as two Message-shaped docs (id, role, content)."""
    try:
        user_msg = {
            "id": str(uuid.uuid4()),
            "role": "user",
            "content": input,
        }
        assistant_msg = {
            "id": str(uuid.uuid4()),
            "role": "assistant",
            "content": response,
        }
        data = {
            "session_id": session_id,
            "messages": [user_msg, assistant_msg],
        }
        mongo.db.collection.insert_one(data)
        return {"status": "ok", "data": data}
    except Exception as e:
        print("ERROR:", str(e))
        return jsonify({"error": str(e)}), 500

@app.route("/sessions", methods=["GET"])
@jwt_required()
def get_user_sessions():
    try:
        email = get_jwt_identity()

        user = mongo.db.users.find_one(
            {"email": email},
            {"_id": 0, "sessions": 1}
        )

        if not user:
            return jsonify({"error": "User not found"}), 404

        sessions = user.get("sessions", [])

        return jsonify({"sessions": sessions}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/chat/history/<session_id>", methods=["GET"])
@jwt_required()
def get_chat_history(session_id):
    """Return session with messages in frontend Message shape: { id, role, content }[]."""
    try:
        email = get_jwt_identity()

        user = mongo.db.users.find_one(
            {
                "email": email,
                "sessions.session_id": session_id,
            },
            {"_id": 0, "sessions.$": 1},
        )

        if not user or "sessions" not in user or not user["sessions"]:
            return jsonify({"error": "Session not found"}), 404

        session = user["sessions"][0]
        messages = session.get("chat_history", [])
        return jsonify({
            "session_id": session.get("session_id"),
            "title": session.get("title", ""),
            "messages": messages,
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =========================
# LLM setup
# =========================
llm = ChatGroq(
    groq_api_key=os.getenv("GROQ_API_KEY"),
    model="llama-3.1-8b-instant"
)

# =========================
# Embeddings setup
# =========================
embedding = download_embeddings()

# =========================
# Pinecone retriever setup
# =========================
docsearch = PineconeVectorStore.from_existing_index(
    index_name="medical-chatbot",
    embedding=embedding
)

retriever = docsearch.as_retriever(
    search_type="similarity",
    search_kwargs={"k": 3}
)


# =========================
# Contextual history prompt setup
# =========================
contextual_history_prompt =  ChatPromptTemplate.from_messages(
    [
        ("system", chat_history_prompt),
        MessagesPlaceholder("chat_history"),
        ("human", "{input}"),
    ]
)

# =========================
# History aware retriever setup
# =========================
history_aware_retriever = create_history_aware_retriever(
    llm,
    retriever,
    contextual_history_prompt
)

# =========================
# Prompt setup
# =========================
prompt = ChatPromptTemplate.from_messages(
    [
        ("system", system_prompt),
        MessagesPlaceholder("chat_history"),
        ("human", "{input}"),
    ]
)

# =========================
# Question answer chain setup
# =========================
question_answer_chain = create_stuff_documents_chain(llm, prompt)


# =========================
# RAG chain
# =========================
rag_chain = create_retrieval_chain(
    history_aware_retriever,
    question_answer_chain
)

# =========================
# RAG chain with with memory
# =========================
rag_chain_with_history = RunnableWithMessageHistory(
    rag_chain,
    get_session_history=get_by_session_id,
    input_messages_key="input",
    history_messages_key="chat_history",
    output_messages_key="answer",
)


# =========================
# Routes
# =========================
@app.route("/")
def home():
    return jsonify({
        "status": "Medical Chatbot API running"
    })


# =========================
# Chat endpoint
# =========================

@app.route("/chat", methods=["POST"])
@jwt_required()
def chat():

    data = request.get_json()

    if not data or "input" not in data:
        return jsonify({"error": "input is required"}), 400

    user_input = data["input"]

    session_id = data.get("session_id", "default_user")
   
    email = get_jwt_identity()


    try:
    
        user = mongo.db.users.find_one({
            "email": email,
            "sessions.session_id": session_id
        })

        if not user:
            # Title = first user message (first question), truncated for display
            session_title = (user_input or "New chat")[:100].strip() or "New chat"
            mongo.db.users.update_one(
                {"email": email},
                {
                    "$push": {
                        "sessions": {
                            "session_id": session_id,
                            "title": session_title,
                            "chat_history": []
                        }
                    }
                }
            )

        response = rag_chain_with_history.invoke(
            {"input": user_input},
            config={
                "configurable": {
                    "session_id": session_id
                }
            }
        )


        answer = response["answer"]

        user_msg = {
            "id": str(uuid.uuid4()),
            "role": "user",
            "content": user_input,
        }
        assistant_msg = {
            "id": str(uuid.uuid4()),
            "role": "assistant",
            "content": answer,
        }
        mongo.db.users.update_one(
            {
                "email": email,
                "sessions.session_id": session_id,
            },
            {
                "$push": {
                    "sessions.$.chat_history": {"$each": [user_msg, assistant_msg]}
                }
            },
        )
       
    
        print_chat_history(session_id)
        return jsonify({
            "response": answer,
            "session_id": session_id
        })

    except Exception as e:
        print("ERROR:", str(e))
        return jsonify({"error": str(e)}), 500


# =========================
# Get session history (for debugging / viewing stored history)
# =========================
@app.route("/chat/history", methods=["GET"])
@app.route("/chat/history/<session_id>", methods=["GET"])
def get_session_history(session_id=None):
    """Return chat history for a session. No session_id = list all session IDs."""
    if session_id is None:
        return jsonify({
            "sessions": list(session_store.keys()),
            "message": "Use GET /chat/history/<session_id> to get messages for one session.",
        })
    history = get_by_session_id(session_id)
    messages = []
    for msg in history.messages:
        role = "user" if msg.type == "human" else "assistant"
        messages.append({"role": role, "content": msg.content})
    return jsonify({"session_id": session_id, "messages": messages})


# =========================
# Delete session history
# =========================
@app.route("/chat/history/<session_id>", methods=["DELETE"])
def delete_session_history(session_id):
    """Clear chat history for this session. UI can call this for 'New chat'."""
    cleared = clear_session(session_id)
    return jsonify({
        "session_id": session_id,
        "cleared": cleared,
        "message": "Session history cleared." if cleared else "Session had no history.",
    })


@app.route("/chat/history", methods=["DELETE"])
def delete_all_history():
    """Clear chat history for all sessions (use with care)."""
    count = clear_all_sessions()
    return jsonify({
        "cleared_sessions": count,
        "message": f"Cleared {count} session(s).",
    })


process = psutil.Process(os.getpid())
memory = process.memory_info().rss / 1024 / 1024
print(f"Memory usage: {memory:.2f} MB")


if __name__ == "__main__":
    # use_reloader=False so the embedding model loads only once per process
    # (with reloader, Flask spawns a child and you see "Loading..." twice)
    port = int(os.environ.get("PORT", 10000))
    print(f"Starting server on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)