from flask import render_template, redirect, session, request, jsonify
from flask_socketio import emit, disconnect
from datetime import datetime
from extensions import db
from models import Message
from auth import login_required

MAX_MESSAGE_LENGTH = 2000


def register_messagerie_routes(app, socketio):

    @app.route('/chat')
    @login_required
    def chat():
        # Charger les 50 derniers messages (persistants)
        messages = Message.query.order_by(Message.id.desc()).limit(50).all()
        # ⚠️ On inverse pour afficher du plus ancien au plus récent
        messages = list(reversed(messages))
        return render_template('chat.html', messages=messages)

    @app.route('/chat/messages')
    @login_required
    def chat_messages():
        # Pagination : offset = nombre de messages déjà chargés
        offset = int(request.args.get('offset', 0))
        limit = 50
        messages = (Message.query
                    .order_by(Message.id.desc())
                    .offset(offset)
                    .limit(limit)
                    .all())
        # ⚠️ On renvoie en JSON
        return jsonify([
            {"username": m.username, "content": m.content, "timestamp": m.timestamp}
            for m in reversed(messages)
        ])

    @socketio.on('send_message')
    def handle_message(data):
        # 🔒 Un client connecté au websocket sans session valide (donc sans être passé
        # par /login) ne doit pas pouvoir écrire dans la messagerie interne.
        username = session.get('admin')
        if not username:
            disconnect()
            return

        content = (data or {}).get('content', '').strip()
        if not content:
            return
        content = content[:MAX_MESSAGE_LENGTH]

        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # ✅ Sauvegarde en base
        msg = Message(username=username, content=content, timestamp=timestamp)
        db.session.add(msg)
        db.session.commit()

        # ✅ Diffusion en temps réel
        emit('receive_message', {
            'username': username,
            'content': content,
            'timestamp': timestamp
        }, broadcast=True)
