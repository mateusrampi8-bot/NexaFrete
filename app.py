from flask import Flask, render_template_string, request, jsonify, redirect, url_for, session, send_file
from datetime import datetime, timedelta
from functools import wraps
import sqlite3
import json
import os
import hashlib
import socket
import io

from flask_socketio import SocketIO, emit
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.units import inch, cm

from config import DATABASE, CNPJ_FIXO, CEP_FIXO, SECRET_KEY, DEFAULT_USERS

app = Flask(__name__)
app.secret_key = SECRET_KEY
socketio = SocketIO(app, cors_allowed_origins="*")


def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            hostname = socket.gethostname()
            ip = socket.gethostbyname(hostname)
            if ip.startswith('127.'):
                return "IP local não detectado"
            return ip
        except Exception:
            return "Não foi possível obter o IP"


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def criar_notificacao(usuario_id, tipo, mensagem):
    db = get_db()
    db.execute(
        'INSERT INTO notificacoes (usuario_id, tipo, mensagem) VALUES (?, ?, ?)',
        (usuario_id, tipo, mensagem)
    )
    db.commit()
