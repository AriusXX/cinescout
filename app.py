"""Flask web application for CineScout.

Provides HTTP routes for the web frontend and API endpoints:
- GET /: Renders the movie chat web interface
- GET /health: Lightweight health check for Cloud Run container monitoring
- POST /api/chat: Accepts user messages, executes the Gemini agent loop, and returns the answer with tool trace
"""

import os
from flask import Flask, jsonify, render_template, request

from agent import chat_with_agent

app = Flask(__name__)


# Render the CineScout single-page chat interface
@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


# Health check endpoint for container lifecycle monitoring
@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


# Process a user chat message with the conversational Gemini movie agent
@app.route("/api/chat", methods=["POST"])
def chat():
    # Verify required environment variables are present before proceeding
    if not os.environ.get("GEMINI_API_KEY"):
        return (
            jsonify({"error": "Missing required environment variable: GEMINI_API_KEY"}),
            500,
        )
    if not os.environ.get("TMDB_API_KEY"):
        return (
            jsonify({"error": "Missing required environment variable: TMDB_API_KEY"}),
            500,
        )

    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Missing message in request"}), 400

    history = data.get("history") or []

    try:
        response_data = chat_with_agent(message=message, history=history)
        return jsonify(response_data), 200
    except Exception as e:
        return jsonify({"error": f"Agent error: {str(e)}"}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
