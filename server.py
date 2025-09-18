from flask import Flask, request, jsonify, send_from_directory
import os
from agent_new import run_agent
# from agent_optimized import run_agent
from flask_cors import CORS

app = Flask(__name__, static_folder='frontend/build')
CORS(app) # Enable CORS for all routes

@app.route('/api/chat', methods=['POST'])
def chat():
    data = request.get_json()
    user_message = data.get('message')
    subject = data.get('subject')
    action = data.get('action')

    if not all([user_message, subject, action]):
        return jsonify({'error': 'Missing message, subject, or action'}), 400

    bot_response = run_agent(subject, action, user_message)

    if isinstance(bot_response, dict):
        return jsonify({'response': bot_response, 'type': 'quiz'})
    else:
        return jsonify({'response': bot_response, 'type': 'text'})

# Serve React App
@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve(path):
    if path != "" and os.path.exists(app.static_folder + '/' + path):
        return send_from_directory(app.static_folder, path)
    else:
        return send_from_directory(app.static_folder, 'index.html')

if __name__ == '__main__':
    app.run(port=5000, debug=True)
