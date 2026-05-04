# -*- coding: utf-8 -*-
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_file
from config import DATABASE, CNPJ_FIXO, CEP_FIXO
from datetime import datetime, timedelta
from functools import wraps
import sqlite3
import json
import os
import hashlib
import socket
from flask_socketio import SocketIO, emit, join_room
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.utils import ImageReader
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.piecharts import Pie
import io

app = Flask(__name__)
app.secret_key = 'sua_chave_secreta_super_segura_aqui_2024'
socketio = SocketIO(app, cors_allowed_origins="*")

# Configuração do banco de dados
DATABASE = 'transporte.db'

# DADOS FIXOS PARA CÓPIA
CNPJ_FIXO = "10.598.826/0001-58"
CEP_FIXO = "88811-850"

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
    except:
        try:
            hostname = socket.gethostname()
            ip = socket.gethostbyname(hostname)
            if ip.startswith('127.'):
                return "IP local não detectado"
            return ip
        except:
            return "Não foi possível obter o IP"

def init_db():
    with app.app_context():
        db = get_db()
        
        db.execute('''CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            nome_completo TEXT,
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        usuarios_padrao = [
            ('admin', 'admin123', 'Administrador'),
            ('usuario2', 'senha123', 'Usuário 2'),
            ('mateus', 'mateus1044', 'Mateus Guollo')
        ]
        
        for username, password, nome in usuarios_padrao:
            try:
                db.execute('''
                    INSERT INTO usuarios (username, password, nome_completo)
                    VALUES (?, ?, ?)
                ''', (username, hash_password(password), nome))
            except sqlite3.IntegrityError:
                pass
        
        db.execute('''CREATE TABLE IF NOT EXISTS transportadoras (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            cnpj TEXT UNIQUE,
            telefone_cotacoes TEXT,
            email TEXT,
            site TEXT,
            estados_atendidos TEXT,
            bloqueada INTEGER DEFAULT 0,
            motivo_bloqueio TEXT,
            data_cadastro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        db.execute('''CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            cnpj TEXT UNIQUE,
            estado TEXT,
            cidade TEXT,
            cep TEXT,
            telefone TEXT,
            bloqueado INTEGER DEFAULT 0,
            motivo_bloqueio TEXT,
            data_cadastro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        db.execute('''CREATE TABLE IF NOT EXISTS cotacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_cotacao TEXT UNIQUE,
            data_cotacao DATE,
            cliente_id INTEGER,
            valor_nota_fiscal REAL,
            medidas TEXT,
            volume REAL,
            peso REAL,
            status TEXT DEFAULT 'Em andamento',
            proposta_aceita_id INTEGER,
            data_finalizacao TIMESTAMP,
            numero_nf TEXT,
            data_prevista_entrega DATE,
            usuario_criacao TEXT,
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            amostra INTEGER DEFAULT 0,
            guardada INTEGER DEFAULT 0,
            FOREIGN KEY (cliente_id) REFERENCES clientes(id)
        )''')
        
        db.execute('''CREATE TABLE IF NOT EXISTS propostas_frete (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cotacao_id INTEGER,
            transportadora_id INTEGER,
            valor_frete REAL,
            tempo_entrega INTEGER,
            tipo_entrega TEXT,
            desconto REAL DEFAULT 0,
            valor_final REAL,
            porcentagem_sobre_nota REAL,
            numero_cotacao_text TEXT,
            medidas TEXT,
            FOREIGN KEY (cotacao_id) REFERENCES cotacoes(id),
            FOREIGN KEY (transportadora_id) REFERENCES transportadoras(id)
        )''')
        
        db.execute('''CREATE TABLE IF NOT EXISTS coleta_entrega (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cotacao_id INTEGER,
            status_coleta TEXT DEFAULT 'Pendente',
            data_coleta TIMESTAMP,
            data_prevista_entrega DATE,
            data_entrega_real TIMESTAMP,
            numero_cotacao_text TEXT,
            FOREIGN KEY (cotacao_id) REFERENCES cotacoes(id)
        )''')
        
        db.execute('''CREATE TABLE IF NOT EXISTS notificacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER,
            tipo TEXT NOT NULL,
            mensagem TEXT NOT NULL,
            lida INTEGER DEFAULT 0,
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        )''')

        db.execute('''CREATE TABLE IF NOT EXISTS chat_conversas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL CHECK(tipo IN ('privado', 'grupo')),
            nome TEXT,
            criado_por INTEGER,
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (criado_por) REFERENCES usuarios(id)
        )''')

        db.execute('''CREATE TABLE IF NOT EXISTS chat_participantes (
            conversa_id INTEGER NOT NULL,
            usuario_id INTEGER NOT NULL,
            data_entrada TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (conversa_id, usuario_id),
            FOREIGN KEY (conversa_id) REFERENCES chat_conversas(id),
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        )''')

        db.execute('''CREATE TABLE IF NOT EXISTS chat_mensagens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversa_id INTEGER NOT NULL,
            usuario_id INTEGER NOT NULL,
            mensagem TEXT NOT NULL,
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversa_id) REFERENCES chat_conversas(id),
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        )''')

        chat_mensagens_cols = {
            row['name'] for row in db.execute('PRAGMA table_info(chat_mensagens)').fetchall()
        }
        if 'conversa_id' not in chat_mensagens_cols:
            db.execute('ALTER TABLE chat_mensagens ADD COLUMN conversa_id INTEGER')
        if 'data_criacao' not in chat_mensagens_cols:
            db.execute('ALTER TABLE chat_mensagens ADD COLUMN data_criacao TIMESTAMP')
        
        db.execute('''CREATE TABLE IF NOT EXISTS redespachos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cotacao_id INTEGER,
            transportadora_nome TEXT,
            cnpj TEXT,
            cep TEXT,
            cidade TEXT,
            estado_destino TEXT,
            valor_redespacho REAL DEFAULT 0,
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (cotacao_id) REFERENCES cotacoes(id)
        )''')

        try:
            clientes_exemplo = [
                ('Empresa ABC Ltda', '12.345.678/0001-90', 'SP', 'São Paulo', '01234-567', '(11) 9999-8888'),
                ('Comércio XYZ S/A', '98.765.432/0001-10', 'RJ', 'Rio de Janeiro', '20999-000', '(21) 8888-7777'),
                ('Indústria QWE EIRELI', '11.223.344/0001-55', 'MG', 'Belo Horizonte', '30123-456', '(31) 7777-6666')
            ]
            
            for nome, cnpj, estado, cidade, cep, telefone in clientes_exemplo:
                try:
                    db.execute('''
                        INSERT OR IGNORE INTO clientes (nome, cnpj, estado, cidade, cep, telefone)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (nome, cnpj, estado, cidade, cep, telefone))
                except:
                    pass
            
            transportadoras_exemplo = [
                ('Transportadora Rápida', '12.345.678/0001-90', '(11) 3333-4444', 'contato@rapida.com', 'www.rapida.com', 'SP,RJ,MG,ES'),
                ('Logística Express', '98.765.432/0001-10', '(21) 2222-3333', 'vendas@express.com', 'www.express.com', 'RJ,SP,MG,PR,SC,RS'),
                ('Entregas Seguras', '11.223.344/0001-55', '(31) 4444-5555', 'financeiro@seguras.com', 'www.seguras.com', 'MG,SP,RJ,GO,DF')
            ]
            
            for nome, cnpj, tel1, email, site, estados in transportadoras_exemplo:
                try:
                    db.execute('''
                        INSERT OR IGNORE INTO transportadoras (nome, cnpj, telefone_cotacoes, email, site, estados_atendidos)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (nome, cnpj, tel1, email, site, estados))
                except:
                    pass
            
            cotacoes_exemplo = [
                ('COT2024001', '2024-01-15', 1, 15000.00, '[{"largura": 1.0, "comprimento": 1.2, "altura": 1.5, "volume": 1.8}]', 1.8, 300.0, 'admin'),
                ('COT2024002', '2024-01-16', 2, 28000.00, '[{"largura": 1.2, "comprimento": 1.5, "altura": 1.8, "volume": 3.24}]', 3.24, 450.0, 'admin'),
                ('COT2024003', '2024-01-17', 3, 7500.00, '[{"largura": 0.8, "comprimento": 1.0, "altura": 1.2, "volume": 0.96}]', 0.96, 200.0, 'usuario2')
            ]
            
            for numero, data, cliente, valor, medidas, volume, peso, usuario in cotacoes_exemplo:
                try:
                    db.execute('''
                        INSERT OR IGNORE INTO cotacoes (numero_cotacao, data_cotacao, cliente_id, valor_nota_fiscal, medidas, volume, peso, usuario_criacao)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (numero, data, cliente, valor, medidas, volume, peso, usuario))
                except:
                    pass
            
            # Adicionar algumas propostas de exemplo
            propostas_exemplo = [
                (1, 1, 850.00, 5, 'Útil', 50.00, 800.00, 5.33, 'COT-TRANS-001', '[{"largura": 1.0, "comprimento": 1.2, "altura": 1.5, "volume": 1.8}]'),
                (1, 2, 920.00, 3, 'Corrido', 20.00, 900.00, 6.00, 'COT-EXP-001', '[{"largura": 1.0, "comprimento": 1.2, "altura": 1.5, "volume": 1.8}]'),
                (2, 1, 1250.00, 7, 'Útil', 100.00, 1150.00, 4.11, 'COT-TRANS-002', '[{"largura": 1.2, "comprimento": 1.5, "altura": 1.8, "volume": 3.24}]')
            ]
            
            for cotacao_id, transportadora_id, valor_frete, tempo_entrega, tipo_entrega, desconto, valor_final, porcentagem, numero_cot, medidas in propostas_exemplo:
                try:
                    db.execute('''
                        INSERT OR IGNORE INTO propostas_frete (cotacao_id, transportadora_id, valor_frete, tempo_entrega, tipo_entrega, desconto, valor_final, porcentagem_sobre_nota, numero_cotacao_text, medidas)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (cotacao_id, transportadora_id, valor_frete, tempo_entrega, tipo_entrega, desconto, valor_final, porcentagem, numero_cot, medidas))
                except:
                    pass
            
            db.commit()
        except Exception as e:
            print(f"Erro ao inserir dados exemplo: {e}")
        
        print("Banco de dados inicializado!")
        print("\n=== CREDENCIAIS DE ACESSO ===")
        print("Usuário 1: admin / Senha: admin123")
        print("Usuário 2: usuario2 / Senha: senha123")
        print("Usuário 3: mateus / Senha: mateus1044")
        print("=============================\n")

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        db = get_db()
        user = db.execute(
            'SELECT * FROM usuarios WHERE username = ? AND password = ?',
            (username, hash_password(password))
        ).fetchone()
        
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['nome_completo'] = user['nome_completo']
            return redirect(url_for('index'))
        else:
            return render_template('login.html', error='Usuário ou senha inválidos!')

    return render_template('login.html')

@app.route('/logout')
def logout():
    if 'user_id' in session:
        db = get_db()
        db.commit()
        
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_template('index.html')

@app.route('/api/dashboard-metrics')
@login_required
def dashboard_metrics():
    db = get_db()
    now = datetime.now()
    mes_atual = now.strftime('%m-%Y')
    mes_anterior_data = now.replace(day=1) - timedelta(days=1)
    mes_anterior = mes_anterior_data.strftime('%m-%Y')

    # Totais
    total_cotacoes = db.execute('SELECT COUNT(*) as cnt FROM cotacoes').fetchone()['cnt']
    total_propostas = db.execute('SELECT COUNT(*) as cnt FROM propostas_frete').fetchone()['cnt']
    total_transportadoras = db.execute('SELECT COUNT(*) as cnt FROM transportadoras').fetchone()['cnt']
    total_clientes = db.execute('SELECT COUNT(*) as cnt FROM clientes').fetchone()['cnt']
    total_entregas = db.execute('SELECT COUNT(*) as cnt FROM coleta_entrega').fetchone()['cnt']

    # Cotações por status
    status_cotacoes = []
    for row in db.execute("SELECT status, COUNT(*) as cnt FROM cotacoes GROUP BY status").fetchall():
        status_cotacoes.append({'status': row['status'], 'count': row['cnt']})

    # Cotacoes do mês atual
    cotacoes_mes = db.execute('SELECT COUNT(*) as cnt FROM cotacoes WHERE strftime("%m-%Y", data_cotacao) = ?', (mes_atual,)).fetchone()['cnt']
    cotacoes_mes_anterior = db.execute('SELECT COUNT(*) as cnt FROM cotacoes WHERE strftime("%m-%Y", data_cotacao) = ?', (mes_anterior,)).fetchone()['cnt']
    variacao_cotacoes = 0
    if cotacoes_mes_anterior > 0:
        variacao_cotacoes = round(((cotacoes_mes - cotacoes_mes_anterior) / cotacoes_mes_anterior) * 100, 1)

    # Propostas do mês atual
    propostas_mes = db.execute("SELECT COUNT(*) as cnt FROM propostas_frete pf JOIN cotacoes c ON pf.cotacao_id = c.id WHERE strftime('%m-%Y', c.data_cotacao) = ?", (mes_atual,)).fetchone()['cnt']
    propostas_mes_anterior = db.execute("SELECT COUNT(*) as cnt FROM propostas_frete pf JOIN cotacoes c ON pf.cotacao_id = c.id WHERE strftime('%m-%Y', c.data_cotacao) = ?", (mes_anterior,)).fetchone()['cnt']
    variacao_propostas = 0
    if propostas_mes_anterior > 0:
        variacao_propostas = round(((propostas_mes - propostas_mes_anterior) / propostas_mes_anterior) * 100, 1)

    # Valor total em notas fiscais do mês
    vl_nf_mes = db.execute('SELECT COALESCE(SUM(valor_nota_fiscal), 0) as total FROM cotacoes WHERE strftime("%m-%Y", data_cotacao) = ?',
                           (mes_atual,)).fetchone()['total'] or 0
    # Valor total de frete do mês (media das propostas)
    vl_frete_mes = db.execute("SELECT COALESCE(SUM(pf.valor_final), 0) as total FROM propostas_frete pf JOIN cotacoes c ON pf.cotacao_id = c.id WHERE strftime('%m-%Y', c.data_cotacao) = ?",
                              (mes_atual,)).fetchone()['total'] or 0

    # Top 5 transportadoras por número de propostas
    top_trans = []
    for row in db.execute('''SELECT t.nome, COUNT(pf.id) as total_propostas,
                                  COALESCE(AVG(pf.valor_final), 0) as media_valor
                           FROM propostas_frete pf
                           JOIN transportadoras t ON pf.transportadora_id = t.id
                           GROUP BY t.id ORDER BY total_propostas DESC LIMIT 5''').fetchall():
        top_trans.append({'nome': row['nome'], 'total': row['total_propostas'], 'media_valor': round(row['media_valor'], 2)})

    # Top 5 clientes por cotações
    # KPIs de transportadoras
    total_frete_finalizado = db.execute('''
        SELECT COALESCE(SUM(pf.valor_final), 0) as total
        FROM cotacoes c
        JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
        WHERE c.status = 'Finalizada'
    ''').fetchone()['total'] or 0

    kpis_transportadoras = []
    for row in db.execute('''
        SELECT 
            t.nome,
            COUNT(DISTINCT pf.id) as propostas_enviadas,
            COUNT(DISTINCT CASE WHEN c.proposta_aceita_id = pf.id THEN c.id END) as fretes_fechados,
            COALESCE(AVG(pf.valor_final), 0) as ticket_medio,
            COALESCE(AVG(pf.porcentagem_sobre_nota), 0) as percentual_medio_nf,
            COALESCE(SUM(CASE WHEN c.status = 'Finalizada' AND c.proposta_aceita_id = pf.id THEN pf.valor_final ELSE 0 END), 0) as valor_fechado
        FROM transportadoras t
        LEFT JOIN propostas_frete pf ON pf.transportadora_id = t.id
        LEFT JOIN cotacoes c ON c.id = pf.cotacao_id
        GROUP BY t.id, t.nome
        HAVING propostas_enviadas > 0 OR fretes_fechados > 0
        ORDER BY fretes_fechados DESC, valor_fechado DESC, propostas_enviadas DESC
        LIMIT 8
    ''').fetchall():
        propostas_enviadas = row['propostas_enviadas'] or 0
        fretes_fechados = row['fretes_fechados'] or 0
        valor_fechado = float(row['valor_fechado'] or 0)
        taxa_conversao = (fretes_fechados / propostas_enviadas * 100) if propostas_enviadas else 0
        participacao = (valor_fechado / total_frete_finalizado * 100) if total_frete_finalizado else 0

        kpis_transportadoras.append({
            'nome': row['nome'],
            'propostas_enviadas': propostas_enviadas,
            'fretes_fechados': fretes_fechados,
            'taxa_conversao': round(taxa_conversao, 1),
            'ticket_medio': round(float(row['ticket_medio'] or 0), 2),
            'percentual_medio_nf': round(float(row['percentual_medio_nf'] or 0), 2),
            'valor_fechado': round(valor_fechado, 2),
            'participacao': round(participacao, 1)
        })

    melhor_transportadora = kpis_transportadoras[0] if kpis_transportadoras else None

    top_clientes = []
    for row in db.execute('''SELECT cl.nome, COUNT(c.id) as total_cotacoes
                             FROM cotacoes c
                             JOIN clientes cl ON c.cliente_id = cl.id
                             GROUP BY c.cliente_id ORDER BY total_cotacoes DESC LIMIT 5''').fetchall():
        top_clientes.append({'nome': row['nome'], 'total': row['total_cotacoes']})

    # Cotações por dia (últimos 7 dias)
    cotacoes_diario = []
    for i in range(6, -1, -1):
        d = now - timedelta(days=i)
        data_str = d.strftime('%Y-%m-%d')
        cnt = db.execute('SELECT COUNT(*) as cnt FROM cotacoes WHERE data_cotacao = ?', (data_str,)).fetchone()['cnt']
        cotacoes_diario.append({'data': d.strftime('%d/%m'), 'quantidade': cnt})

    # Entregas por status
    entregas_status = []
    for row in db.execute("SELECT status_coleta, COUNT(*) as cnt FROM coleta_entrega GROUP BY status_coleta").fetchall():
        entregas_status.append({'status': row['status_coleta'], 'count': row['cnt']})

    # Cotações por status (para doughnut)
    cotacoes_status_doughnut = []
    for row in db.execute("SELECT status, COUNT(*) as cnt FROM cotacoes GROUP BY status").fetchall():
        cotacoes_status_doughnut.append({'status': row['status'], 'count': row['cnt']})

    # Média de propostas por cotação
    media_propostas = db.execute('SELECT COALESCE(AVG(c_prop), 0) as media FROM (SELECT COUNT(pf.id) as c_prop FROM propostas_frete pf GROUP BY pf.cotacao_id)').fetchone()['media'] or 0

    # Cotações recentes
    cotacoes_recentes = []
    for row in db.execute('''SELECT c.numero_cotacao, c.data_cotacao, c.status, c.valor_nota_fiscal,
                                    c.peso, c.volume, cl.nome as cliente_nome, COUNT(pf.id) as qtd_propostas
                             FROM cotacoes c
                             LEFT JOIN clientes cl ON c.cliente_id = cl.id
                             LEFT JOIN propostas_frete pf ON pf.cotacao_id = c.id
                             GROUP BY c.id
                             ORDER BY c.id DESC LIMIT 10''').fetchall():
        cotacoes_recentes.append({
            'numero': row['numero_cotacao'],
            'data': row['data_cotacao'],
            'status': row['status'],
            'valor_nota': row['valor_nota_fiscal'],
            'peso': row['peso'],
            'volume': row['volume'],
            'cliente': row['cliente_nome'] or '-',
            'propostas': row['qtd_propostas']
        })

    return jsonify({
        'total_cotacoes': total_cotacoes,
        'total_propostas': total_propostas,
        'total_transportadoras': total_transportadoras,
        'total_clientes': total_clientes,
        'total_entregas': total_entregas,
        'cotacoes_mes': cotacoes_mes,
        'cotacoes_mes_anterior': cotacoes_mes_anterior,
        'variacao_cotacoes': variacao_cotacoes,
        'propostas_mes': propostas_mes,
        'variacao_propostas': variacao_propostas,
        'vl_nf_mes': vl_nf_mes,
        'vl_frete_mes': vl_frete_mes,
        'cotacoes_diario': cotacoes_diario,
        'top_trans': top_trans,
        'kpis_transportadoras': kpis_transportadoras,
        'melhor_transportadora': melhor_transportadora,
        'top_clientes': top_clientes,
        'status_cotacoes': cotacoes_status_doughnut,
        'entregas_status': entregas_status,
        'media_propostas': round(media_propostas, 1),
        'cotacoes_recentes': cotacoes_recentes
    })

@socketio.on('connect')
def handle_connect():
    user_id = session.get('user_id')
    if user_id:
        join_room(f'user_{user_id}')
    print(f'Cliente conectado: {request.sid}')

@socketio.on('disconnect')
def handle_disconnect():
    print(f'Cliente desconectado: {request.sid}')

def usuario_na_conversa(db, conversa_id, usuario_id):
    participante = db.execute('''
        SELECT 1 FROM chat_participantes
        WHERE conversa_id = ? AND usuario_id = ?
    ''', (conversa_id, usuario_id)).fetchone()
    return participante is not None

def montar_conversa_chat(row, user_id):
    participantes = row['participantes'] or ''
    nomes_participantes = [nome for nome in participantes.split('||') if nome]
    titulo = row['nome'] or 'Conversa'
    if row['tipo'] == 'privado':
        outros = [nome for nome in nomes_participantes if nome != session.get('nome_completo')]
        titulo = outros[0] if outros else titulo

    return {
        'id': row['id'],
        'tipo': row['tipo'],
        'nome': titulo,
        'participantes': nomes_participantes,
        'ultima_mensagem': row['ultima_mensagem'] or '',
        'ultima_data': row['ultima_data'] or row['data_criacao']
    }

@app.route('/api/chat/usuarios')
@login_required
def chat_usuarios():
    db = get_db()
    usuarios = db.execute('''
        SELECT id, username, nome_completo
        FROM usuarios
        WHERE id != ?
        ORDER BY nome_completo, username
    ''', (session['user_id'],)).fetchall()

    return jsonify([{
        'id': u['id'],
        'username': u['username'],
        'nome': u['nome_completo'] or u['username']
    } for u in usuarios])

@app.route('/api/chat/conversas')
@login_required
def chat_conversas():
    db = get_db()
    conversas = db.execute('''
        SELECT
            cc.id,
            cc.tipo,
            cc.nome,
            cc.data_criacao,
            GROUP_CONCAT(COALESCE(u.nome_completo, u.username), '||') as participantes,
            (
                SELECT cm.mensagem
                FROM chat_mensagens cm
                WHERE cm.conversa_id = cc.id
                ORDER BY cm.id DESC
                LIMIT 1
            ) as ultima_mensagem,
            (
                SELECT COALESCE(cm.data_criacao, cm.data_envio)
                FROM chat_mensagens cm
                WHERE cm.conversa_id = cc.id
                ORDER BY cm.id DESC
                LIMIT 1
            ) as ultima_data
        FROM chat_conversas cc
        JOIN chat_participantes cp_user ON cp_user.conversa_id = cc.id AND cp_user.usuario_id = ?
        JOIN chat_participantes cp ON cp.conversa_id = cc.id
        JOIN usuarios u ON u.id = cp.usuario_id
        GROUP BY cc.id
        ORDER BY COALESCE(ultima_data, cc.data_criacao) DESC
    ''', (session['user_id'],)).fetchall()

    return jsonify([montar_conversa_chat(c, session['user_id']) for c in conversas])

@app.route('/api/chat/conversas/private', methods=['POST'])
@login_required
def chat_conversa_privada():
    data = request.get_json() or {}
    outro_usuario_id = data.get('usuario_id')

    if not outro_usuario_id or int(outro_usuario_id) == session['user_id']:
        return jsonify({'error': 'Selecione um usuario valido.'}), 400

    db = get_db()
    outro_usuario = db.execute('SELECT id FROM usuarios WHERE id = ?', (outro_usuario_id,)).fetchone()
    if not outro_usuario:
        return jsonify({'error': 'Usuario nao encontrado.'}), 404

    conversa = db.execute('''
        SELECT cc.id
        FROM chat_conversas cc
        JOIN chat_participantes cp1 ON cp1.conversa_id = cc.id AND cp1.usuario_id = ?
        JOIN chat_participantes cp2 ON cp2.conversa_id = cc.id AND cp2.usuario_id = ?
        WHERE cc.tipo = 'privado'
          AND (SELECT COUNT(*) FROM chat_participantes cp WHERE cp.conversa_id = cc.id) = 2
        LIMIT 1
    ''', (session['user_id'], outro_usuario_id)).fetchone()

    if conversa:
        return jsonify({'id': conversa['id']})

    cursor = db.execute('''
        INSERT INTO chat_conversas (tipo, criado_por)
        VALUES ('privado', ?)
    ''', (session['user_id'],))
    conversa_id = cursor.lastrowid
    db.execute('INSERT INTO chat_participantes (conversa_id, usuario_id) VALUES (?, ?)', (conversa_id, session['user_id']))
    db.execute('INSERT INTO chat_participantes (conversa_id, usuario_id) VALUES (?, ?)', (conversa_id, outro_usuario_id))
    db.commit()

    for uid in (session['user_id'], int(outro_usuario_id)):
        socketio.emit('chat_conversa_atualizada', {'conversa_id': conversa_id}, room=f'user_{uid}')

    return jsonify({'id': conversa_id})

@app.route('/api/chat/grupos', methods=['POST'])
@login_required
def chat_criar_grupo():
    data = request.get_json() or {}
    nome = (data.get('nome') or '').strip()
    participantes = data.get('participantes') or []

    if not nome:
        return jsonify({'error': 'Informe o nome do grupo.'}), 400

    participantes_ids = {session['user_id']}
    for participante_id in participantes:
        try:
            participantes_ids.add(int(participante_id))
        except (TypeError, ValueError):
            pass

    if len(participantes_ids) < 2:
        return jsonify({'error': 'Selecione pelo menos uma pessoa para o grupo.'}), 400

    db = get_db()
    usuarios_validos = db.execute(
        f"SELECT id FROM usuarios WHERE id IN ({','.join(['?'] * len(participantes_ids))})",
        list(participantes_ids)
    ).fetchall()
    participantes_ids = {u['id'] for u in usuarios_validos}

    cursor = db.execute('''
        INSERT INTO chat_conversas (tipo, nome, criado_por)
        VALUES ('grupo', ?, ?)
    ''', (nome, session['user_id']))
    conversa_id = cursor.lastrowid

    for usuario_id in participantes_ids:
        db.execute('INSERT INTO chat_participantes (conversa_id, usuario_id) VALUES (?, ?)', (conversa_id, usuario_id))

    db.commit()

    for usuario_id in participantes_ids:
        socketio.emit('chat_conversa_atualizada', {'conversa_id': conversa_id}, room=f'user_{usuario_id}')

    return jsonify({'id': conversa_id})

@app.route('/api/chat/conversas/<int:conversa_id>/mensagens')
@login_required
def chat_mensagens(conversa_id):
    db = get_db()
    if not usuario_na_conversa(db, conversa_id, session['user_id']):
        return jsonify({'error': 'Voce nao participa desta conversa.'}), 403

    mensagens = db.execute('''
        SELECT cm.id, cm.mensagem, COALESCE(cm.data_criacao, cm.data_envio) as data_criacao, u.id as usuario_id,
               u.username, COALESCE(u.nome_completo, u.username) as nome
        FROM chat_mensagens cm
        JOIN usuarios u ON u.id = cm.usuario_id
        WHERE cm.conversa_id = ?
        ORDER BY cm.id ASC
        LIMIT 200
    ''', (conversa_id,)).fetchall()

    return jsonify([{
        'id': m['id'],
        'conversa_id': conversa_id,
        'usuario_id': m['usuario_id'],
        'usuario_nome': m['nome'],
        'mensagem': m['mensagem'],
        'data_criacao': m['data_criacao']
    } for m in mensagens])

@app.route('/api/chat/conversas/<int:conversa_id>/mensagens', methods=['POST'])
@login_required
def chat_enviar_mensagem(conversa_id):
    data = request.get_json() or {}
    mensagem = (data.get('mensagem') or '').strip()

    if not mensagem:
        return jsonify({'error': 'Digite uma mensagem.'}), 400

    db = get_db()
    if not usuario_na_conversa(db, conversa_id, session['user_id']):
        return jsonify({'error': 'Voce nao participa desta conversa.'}), 403

    cursor = db.execute('''
        INSERT INTO chat_mensagens (conversa_id, usuario_id, mensagem, data_criacao)
        VALUES (?, ?, ?, ?)
    ''', (conversa_id, session['user_id'], mensagem, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    db.commit()

    nova_mensagem = db.execute('''
        SELECT cm.id, cm.mensagem, COALESCE(cm.data_criacao, cm.data_envio) as data_criacao, u.id as usuario_id,
               COALESCE(u.nome_completo, u.username) as nome
        FROM chat_mensagens cm
        JOIN usuarios u ON u.id = cm.usuario_id
        WHERE cm.id = ?
    ''', (cursor.lastrowid,)).fetchone()

    payload = {
        'id': nova_mensagem['id'],
        'conversa_id': conversa_id,
        'usuario_id': nova_mensagem['usuario_id'],
        'usuario_nome': nova_mensagem['nome'],
        'mensagem': nova_mensagem['mensagem'],
        'data_criacao': nova_mensagem['data_criacao']
    }

    participantes = db.execute('''
        SELECT usuario_id FROM chat_participantes
        WHERE conversa_id = ?
    ''', (conversa_id,)).fetchall()

    for participante in participantes:
        socketio.emit('chat_mensagem', payload, room=f"user_{participante['usuario_id']}")

    return jsonify(payload)

def criar_notificacao(usuario_id, tipo, mensagem):
    db = get_db()
    db.execute('''
        INSERT INTO notificacoes (usuario_id, tipo, mensagem)
        VALUES (?, ?, ?)
    ''', (usuario_id, tipo, mensagem))
    db.commit()

@app.route('/api/consulta/transportadoras')
@login_required
def consulta_transportadoras():
    db = get_db()
    
    try:
        nome = request.args.get('nome', '')
        estado = request.args.get('estado', '')
        
        query = 'SELECT * FROM transportadoras WHERE 1=1'
        params = []
        
        if nome:
            query += ' AND nome LIKE ?'
            params.append(f'%{nome}%')
        
        if estado:
            query += ' AND estados_atendidos LIKE ?'
            params.append(f'%{estado}%')
        
        query += ' ORDER BY nome'
        
        transportadoras = db.execute(query, params).fetchall()
        return jsonify([dict(t) for t in transportadoras])
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/transportadoras', methods=['GET', 'POST'])
@login_required
def transportadoras():
    db = get_db()
    
    if request.method == 'POST':
        data = request.json
        try:
            db.execute('''
                INSERT INTO transportadoras (nome, cnpj, telefone_cotacoes, email, site, estados_atendidos)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (data['nome'], data.get('cnpj'), data.get('telefone_cotacoes'),
                  data.get('email'), data.get('site'), data.get('estados_atendidos')))
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400
    
    transportadoras = db.execute('SELECT * FROM transportadoras ORDER BY nome').fetchall()
    return jsonify([dict(t) for t in transportadoras])

@app.route('/api/transportadoras/<int:id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def transportadora(id):
    db = get_db()
    
    if request.method == 'GET':
        transportadora = db.execute('SELECT * FROM transportadoras WHERE id = ?', (id,)).fetchone()
        if transportadora:
            return jsonify(dict(transportadora))
        return jsonify({'error': 'Transportadora não encontrada'}), 404
    
    elif request.method == 'PUT':
        data = request.json
        try:
            db.execute('''
                UPDATE transportadoras 
                SET nome = ?, cnpj = ?, telefone_cotacoes = ?, email = ?, site = ?, estados_atendidos = ?
                WHERE id = ?
            ''', (data['nome'], data.get('cnpj'), data.get('telefone_cotacoes'),
                  data.get('email'), data.get('site'), data.get('estados_atendidos'), id))
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            db.execute('DELETE FROM transportadoras WHERE id = ?', (id,))
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400

@app.route('/api/transportadoras/estado/<estado>')
@login_required
def transportadoras_por_estado(estado):
    db = get_db()
    
    try:
        # Buscar transportadoras que atendem ao estado especificado
        transportadoras = db.execute('''
            SELECT * FROM transportadoras 
            WHERE estados_atendidos LIKE ? 
            AND bloqueada = 0
            ORDER BY nome
        ''', (f'%{estado}%',)).fetchall()
        
        return jsonify([dict(t) for t in transportadoras])
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/transportadoras/<int:id>/bloquear', methods=['POST'])
@login_required
def bloquear_transportadora(id):
    db = get_db()
    data = request.json
    
    try:
        db.execute('''
            UPDATE transportadoras 
            SET bloqueada = 1, motivo_bloqueio = ?
            WHERE id = ?
        ''', (data.get('motivo', ''), id))
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/transportadoras/<int:id>/desbloquear', methods=['POST'])
@login_required
def desbloquear_transportadora(id):
    db = get_db()
    
    try:
        db.execute('''
            UPDATE transportadoras 
            SET bloqueada = 0, motivo_bloqueio = NULL
            WHERE id = ?
        ''', (id,))
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/clientes', methods=['GET', 'POST'])
@login_required
def clientes():
    db = get_db()
    
    if request.method == 'POST':
        data = request.json
        try:
            db.execute('''
                INSERT INTO clientes (nome, cnpj, estado, cidade, cep, telefone)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (data['nome'], data['cnpj'], data['estado'], 
                  data['cidade'], data['cep'], data.get('telefone')))
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400
    
    clientes = db.execute('SELECT * FROM clientes ORDER BY nome').fetchall()
    return jsonify([dict(c) for c in clientes])

@app.route('/api/clientes/buscar')
@login_required
def buscar_cliente():
    db = get_db()
    
    try:
        nome = request.args.get('nome', '')
        
        if not nome or len(nome) < 2:
            return jsonify([])
        
        query = 'SELECT * FROM clientes WHERE nome LIKE ? ORDER BY nome'
        params = [f'%{nome}%']
        
        clientes = db.execute(query, params).fetchall()
        return jsonify([dict(c) for c in clientes])
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/clientes/<int:id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def cliente(id):
    db = get_db()
    
    if request.method == 'GET':
        cliente = db.execute('SELECT * FROM clientes WHERE id = ?', (id,)).fetchone()
        if cliente:
            return jsonify(dict(cliente))
        return jsonify({'error': 'Cliente não encontrada'}), 404
    
    elif request.method == 'PUT':
        data = request.json
        try:
            db.execute('''
                UPDATE clientes 
                SET nome = ?, cnpj = ?, estado = ?, cidade = ?, cep = ?, telefone = ?
                WHERE id = ?
            ''', (data['nome'], data['cnpj'], data['estado'], 
                  data['cidade'], data['cep'], data.get('telefone'), id))
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            db.execute('DELETE FROM clientes WHERE id = ?', (id,))
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400

@app.route('/api/clientes/<int:id>/desbloquear', methods=['POST'])
@login_required
def desbloquear_cliente(id):
    db = get_db()
    
    try:
        db.execute('''
            UPDATE clientes 
            SET bloqueado = 0, motivo_bloqueio = NULL
            WHERE id = ?
        ''', (id,))
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/cotacoes', methods=['GET', 'POST'])
@login_required
def cotacoes():
    db = get_db()
    
    if request.method == 'POST':
        data = request.json
        try:
            # Usar data manual informada pelo usuário
            # Verificar se a data foi enviada
            if not data.get('data_cotacao'):
                return jsonify({'error': 'Data da cotação é obrigatória'}), 400
            
            data_cotacao = data['data_cotacao']  # Usar data manual informada pelo usuário
            
            # Inserir cotação
            cursor = db.execute('''
                INSERT INTO cotacoes (numero_cotacao, data_cotacao, cliente_id, 
                                    valor_nota_fiscal, medidas, volume, peso, 
                                    usuario_criacao, amostra)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (data['numero_cotacao'], data_cotacao, data['cliente_id'],
                  data['valor_nota_fiscal'], data['medidas'], data['volume'], 
                  data['peso'], session['username'], data.get('amostra', 0)))
            
            cotacao_id = cursor.lastrowid
            
            # Se houver redespacho, inserir
            if 'redespacho' in data:
                redespacho = data['redespacho']
                db.execute('''
                    INSERT INTO redespachos (cotacao_id, transportadora_nome, cnpj, 
                                           cep, cidade, estado_destino, valor_redespacho)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (cotacao_id, redespacho['transportadora_nome'], 
                      redespacho['cnpj'], redespacho['cep'], 
                      redespacho['cidade'], redespacho['estado_destino'],
                      redespacho.get('valor_redespacho', 0)))
            
            db.commit()
            return jsonify({'success': True, 'id': cotacao_id})
        except Exception as e:
            return jsonify({'error': str(e)}), 400
    
    # CORREÇÃO IMPORTANTE: Listar apenas cotações em andamento NÃO guardadas
    cotacoes = db.execute('''
        SELECT c.*, cl.nome as cliente_nome, cl.estado as cliente_estado, 
               cl.cidade as cliente_cidade
        FROM cotacoes c
        JOIN clientes cl ON c.cliente_id = cl.id
        WHERE c.status = 'Em andamento'
        AND c.guardada = 0         ORDER BY c.data_criacao DESC
    ''').fetchall()
    
    return jsonify([dict(c) for c in cotacoes])

@app.route('/api/cotacoes/guardadas')
@login_required
def cotacoes_guardadas():
    db = get_db()
    
    # Listar apenas cotações guardadas
    cotacoes = db.execute('''
        SELECT c.*, cl.nome as cliente_nome, cl.estado as cliente_estado, 
               cl.cidade as cliente_cidade
        FROM cotacoes c
        JOIN clientes cl ON c.cliente_id = cl.id
        WHERE c.status = 'Em andamento'
        AND c.guardada = 1
        ORDER BY c.data_criacao DESC
    ''').fetchall()
    
    return jsonify([dict(c) for c in cotacoes])

@app.route('/api/cotacoes/<int:id>/guardar', methods=['POST'])
@login_required
def guardar_cotacao(id):
    db = get_db()
    
    try:
        db.execute('''
            UPDATE cotacoes 
            SET guardada = 1
            WHERE id = ?
        ''', (id,))
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/cotacoes/<int:id>/usar', methods=['POST'])
@login_required
def usar_cotacao_guardada(id):
    db = get_db()
    
    try:
        db.execute('''
            UPDATE cotacoes 
            SET guardada = 0
            WHERE id = ?
        ''', (id,))
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/cotacoes/finalizadas')
@login_required
def cotacoes_finalizadas():
    db = get_db()
    
    cotacoes = db.execute('''
        SELECT c.*, cl.nome as cliente_nome, cl.estado as cliente_estado, 
               cl.cidade as cliente_cidade, t.nome as transportadora_nome,
               pf.valor_frete, pf.numero_cotacao_text, pf.medidas as medidas_proposta,
               pf.porcentagem_sobre_nota
        FROM cotacoes c
        JOIN clientes cl ON c.cliente_id = cl.id
        LEFT JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
        LEFT JOIN transportadoras t ON pf.transportadora_id = t.id
        WHERE c.status = 'Finalizada'
        ORDER BY c.data_finalizacao DESC
    ''').fetchall()
    
    return jsonify([dict(c) for c in cotacoes])

@app.route('/api/cotacoes/<int:id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def cotacao(id):
    db = get_db()
    
    if request.method == 'GET':
        cotacao = db.execute('''
            SELECT c.*, cl.nome as cliente_nome, cl.estado as cliente_estado, 
                   cl.cidade as cliente_cidade, cl.cnpj as cliente_cnpj,
                   cl.cep as cliente_cep
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            WHERE c.id = ?
        ''', (id,)).fetchone()
        
        if cotacao:
            return jsonify(dict(cotacao))
        return jsonify({'error': 'Cotação não encontrada'}), 404
    
    elif request.method == 'PUT':
        data = request.json
        try:
            # Usar data manual informada pelo usuário
            data_cotacao = data.get('data_cotacao', datetime.now().strftime('%Y-%m-%d'))
            
            db.execute('''
                UPDATE cotacoes 
                SET numero_cotacao = ?, data_cotacao = ?, cliente_id = ?,
                    valor_nota_fiscal = ?, medidas = ?, volume = ?, peso = ?,
                    amostra = ?
                WHERE id = ?
            ''', (data['numero_cotacao'], data_cotacao, data['cliente_id'],
                  data['valor_nota_fiscal'], data['medidas'], data['volume'], 
                  data['peso'], data.get('amostra', 0), id))
            
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            # Excluir propostas associadas primeiro
            db.execute('DELETE FROM propostas_frete WHERE cotacao_id = ?', (id,))
            # Excluir coleta/entrega associada
            db.execute('DELETE FROM coleta_entrega WHERE cotacao_id = ?', (id,))
            # Excluir redespacho associado
            db.execute('DELETE FROM redespachos WHERE cotacao_id = ?', (id,))
            # Excluir cotação
            db.execute('DELETE FROM cotacoes WHERE id = ?', (id,))
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400

@app.route('/api/cotacoes/<int:id>/copiar')
@login_required
def copiar_cotacao(id):
    db = get_db()
    
    try:
        cotacao = db.execute('''
            SELECT c.*, cl.nome as cliente_nome, cl.cnpj as cliente_cnpj,
                   cl.estado as cliente_estado, cl.cidade as cliente_cidade,
                   cl.cep as cliente_cep
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            WHERE c.id = ?
        ''', (id,)).fetchone()
        
        if not cotacao:
            return jsonify({'error': 'Cotação não encontrada'}), 404
        
        # Criar texto formatado para cópia
        texto_cotacao = f"""COTAÇÃO DE FRETE - {cotacao['numero_cotacao']}

DADOS DO CLIENTE:
NOME: {cotacao['cliente_nome']}
CNPJ: {cotacao['cliente_cnpj']}
ESTADO: {cotacao['cliente_estado']}
CIDADE: {cotacao['cliente_cidade']}
CEP: {cotacao['cliente_cep']}

DADOS DA MERCADORIA:
VALOR DA NOTA FISCAL: R$ {float(cotacao['valor_nota_fiscal']):.2f}
PESO: {float(cotacao['peso']):.2f} kg
VOLUME TOTAL: {float(cotacao['volume']):.3f} m³

MEDIDAS DOS VOLUMES:"""
        
        # Adicionar medidas
        medidas = json.loads(cotacao['medidas'])
        for i, medida in enumerate(medidas, 1):
            texto_cotacao += f"\nVolume {i}: {medida['largura']:.3f} x {medida['comprimento']:.3f} x {medida['altura']:.3f} m (Volume: {medida['volume']:.3f} m³)"
        
        texto_cotacao += f"\n\nCRIADO POR: {cotacao['usuario_criacao']}"
        if cotacao['amostra'] == 1:
            texto_cotacao += "\n\n⚠️ ESTA COTAÇÃO É UMA AMOSTRA"
        
        return jsonify({
            'success': True,
            'texto_cotacao': texto_cotacao,
            'numero_cotacao': cotacao['numero_cotacao']
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/cotacoes/<int:id>/propostas')
@login_required
def propostas_cotacao(id):
    db = get_db()
    
    try:
        propostas = db.execute('''
            SELECT pf.*, t.nome as transportadora_nome, t.telefone_cotacoes, t.email
            FROM propostas_frete pf
            LEFT JOIN transportadoras t ON pf.transportadora_id = t.id
            WHERE pf.cotacao_id = ?
            ORDER BY pf.valor_final ASC
        ''', (id,)).fetchall()
        
        return jsonify([dict(p) for p in propostas])
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/propostas', methods=['POST'])
@login_required
def criar_proposta():
    db = get_db()
    data = request.json
    
    try:
        # Buscar valor da NF para cálculo da porcentagem
        cotacao = db.execute('SELECT valor_nota_fiscal FROM cotacoes WHERE id = ?', 
                           (data['cotacao_id'],)).fetchone()
        
        if not cotacao:
            return jsonify({'error': 'Cotação não encontrada'}), 404
        
        valor_nf = float(cotacao['valor_nota_fiscal'])
        valor_final = float(data['valor_final'])
        porcentagem = (valor_final / valor_nf) * 100 if valor_nf > 0 else 0
        
        cursor = db.execute('''
            INSERT INTO propostas_frete 
            (cotacao_id, transportadora_id, valor_frete, tempo_entrega, 
             tipo_entrega, desconto, valor_final, porcentagem_sobre_nota,
             numero_cotacao_text, medidas)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (data['cotacao_id'], data['transportadora_id'], 
              data['valor_frete'], data['tempo_entrega'], 
              data['tipo_entrega'], data['desconto'], 
              data['valor_final'], porcentagem,
              data.get('numero_cotacao_text', ''),
              data.get('medidas', '[]')))
        
        proposta_id = cursor.lastrowid
        db.commit()
        
        # Enviar notificação via WebSocket
        socketio.emit('nova_proposta', {
            'cotacao_id': data['cotacao_id'],
            'proposta_id': proposta_id,
            'transportadora_id': data['transportadora_id'],
            'valor_final': data['valor_final']
        })
        
        return jsonify({'success': True, 'id': proposta_id})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/propostas/<int:id>', methods=['PUT', 'DELETE'])
@login_required
def proposta(id):
    db = get_db()
    
    if request.method == 'PUT':
        data = request.json
        
        try:
            # Buscar valor da NF para cálculo da porcentagem
            cotacao = db.execute('SELECT valor_nota_fiscal FROM cotacoes WHERE id = ?', 
                               (data['cotacao_id'],)).fetchone()
            
            if not cotacao:
                return jsonify({'error': 'Cotação não encontrada'}), 404
            
            valor_nf = float(cotacao['valor_nota_fiscal'])
            valor_final = float(data['valor_final'])
            porcentagem = (valor_final / valor_nf) * 100 if valor_nf > 0 else 0
            
            db.execute('''
                UPDATE propostas_frete 
                SET transportadora_id = ?, valor_frete = ?, tempo_entrega = ?,
                    tipo_entrega = ?, desconto = ?, valor_final = ?,
                    porcentagem_sobre_nota = ?, numero_cotacao_text = ?,
                    medidas = ?
                WHERE id = ?
            ''', (data['transportadora_id'], data['valor_frete'], 
                  data['tempo_entrega'], data['tipo_entrega'], 
                  data['desconto'], data['valor_final'], porcentagem,
                  data.get('numero_cotacao_text', ''),
                  data.get('medidas', '[]'), id))
            
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400
    
    elif request.method == 'DELETE':
        try:
            db.execute('DELETE FROM propostas_frete WHERE id = ?', (id,))
            db.commit()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)}), 400

@app.route('/api/propostas/<int:id>/detalhes')
@login_required
def detalhes_proposta(id):
    db = get_db()
    
    try:
        proposta = db.execute('''
            SELECT pf.*, t.nome as transportadora_nome
            FROM propostas_frete pf
            LEFT JOIN transportadoras t ON pf.transportadora_id = t.id
            WHERE pf.id = ?
        ''', (id,)).fetchone()
        
        if proposta:
            return jsonify(dict(proposta))
        return jsonify({'error': 'Proposta não encontrada'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/cotacoes/<int:id>/finalizar', methods=['POST'])
@login_required
def finalizar_cotacao(id):
    db = get_db()
    data = request.json
    
    try:
        # Verificar se a proposta existe e pertence à cotação
        proposta = db.execute('''
            SELECT * FROM propostas_frete 
            WHERE id = ? AND cotacao_id = ?
        ''', (data['proposta_id'], id)).fetchone()
        
        if not proposta:
            return jsonify({'error': 'Proposta não encontrada para esta cotação'}), 404
        
        # Atualizar cotação com proposta aceita
        db.execute('''
            UPDATE cotacoes 
            SET status = 'Finalizada', 
                proposta_aceita_id = ?,
                data_finalizacao = CURRENT_TIMESTAMP,
                data_prevista_entrega = ?
            WHERE id = ?
        ''', (data['proposta_id'], data['data_prevista_entrega'], id))
        
        # Criar registro de coleta/entrega
        db.execute('''
            INSERT INTO coleta_entrega (cotacao_id, status_coleta, data_prevista_entrega, numero_cotacao_text)
            VALUES (?, 'Pendente', ?, ?)
        ''', (id, data['data_prevista_entrega'], proposta['numero_cotacao_text'] or ''))
        
        db.commit()
        
        # Enviar notificação via WebSocket
        socketio.emit('cotacao_finalizada', {
            'cotacao_id': id,
            'proposta_id': data['proposta_id'],
            'data_prevista_entrega': data['data_prevista_entrega']
        })
        
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/cotacoes/<int:id>/nf', methods=['POST'])
@login_required
def registrar_nf(id):
    db = get_db()
    data = request.json
    
    try:
        db.execute('''
            UPDATE cotacoes 
            SET numero_nf = ?
            WHERE id = ?
        ''', (data['numero_nf'], id))
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/cotacoes/<int:id>/redespacho')
@login_required
def redespacho_cotacao(id):
    db = get_db()
    
    try:
        redespacho = db.execute('''
            SELECT * FROM redespachos 
            WHERE cotacao_id = ?
        ''', (id,)).fetchone()
        
        if redespacho:
            return jsonify({'redespacho': dict(redespacho)})
        return jsonify({'redespacho': None})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/status-pedido')
@login_required
def status_pedido():
    db = get_db()
    
    try:
        # Cotações que foram finalizadas mas ainda não coletadas
        coletas = db.execute('''
            SELECT c.id as cotacao_id, c.numero_cotacao, c.valor_nota_fiscal,
                   c.peso, c.volume, c.medidas, c.numero_nf, c.amostra,
                   cl.nome as cliente_nome, cl.cidade as cliente_cidade,
                   pf.id as proposta_id, pf.valor_frete, pf.tempo_entrega,
                   t.nome as transportadora_nome,
                   ce.status_coleta, ce.data_coleta, ce.data_prevista_entrega
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            JOIN coleta_entrega ce ON c.id = ce.cotacao_id
            WHERE c.status = 'Finalizada'
            AND ce.status_coleta = 'Pendente'
            ORDER BY ce.data_prevista_entrega ASC
        ''').fetchall()
        
        return jsonify([dict(c) for c in coletas])
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/entregas')
@login_required
def entregas():
    db = get_db()
    
    try:
        # Cotações que foram coletadas mas ainda não entregues
        entregas = db.execute('''
            SELECT c.id as cotacao_id, c.numero_cotacao, c.valor_nota_fiscal,
                   c.peso, c.volume, c.medidas, c.numero_nf, c.amostra,
                   cl.nome as cliente_nome, cl.cidade as cliente_cidade,
                   pf.id as proposta_id, pf.valor_frete, pf.tempo_entrega,
                   t.nome as transportadora_nome,
                   ce.status_coleta, ce.data_coleta, ce.data_prevista_entrega
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            JOIN coleta_entrega ce ON c.id = ce.cotacao_id
            WHERE c.status = 'Finalizada'
            AND ce.status_coleta = 'Coletado'
            AND ce.data_entrega_real IS NULL
            ORDER BY ce.data_prevista_entrega ASC
        ''').fetchall()
        
        return jsonify([dict(e) for e in entregas])
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/historico-entregas')
@login_required
def historico_entregas():
    db = get_db()
    
    try:
        # Cotações que foram entregues
        entregas = db.execute('''
            SELECT c.*, cl.nome as cliente_nome, cl.estado as cliente_estado,
                   cl.cidade as cliente_cidade,
                   pf.valor_frete, pf.porcentagem_sobre_nota,
                   t.nome as transportadora_nome,
                   ce.data_coleta, ce.data_entrega_real
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            JOIN coleta_entrega ce ON c.id = ce.cotacao_id
            WHERE c.status = 'Finalizada'
            AND ce.data_entrega_real IS NOT NULL
            ORDER BY ce.data_entrega_real DESC
        ''').fetchall()
        
        return jsonify([dict(e) for e in entregas])
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/status-pedido/<int:cotacao_id>/coletar', methods=['POST'])
@login_required
def registrar_coleta(cotacao_id):
    db = get_db()
    
    try:
        # Verificar se a cotação existe e está finalizada
        cotacao = db.execute('''
            SELECT * FROM cotacoes 
            WHERE id = ? AND status = 'Finalizada'
        ''', (cotacao_id,)).fetchone()
        
        if not cotacao:
            return jsonify({'error': 'Cotação não encontrada ou não finalizada'}), 404
        
        # Atualizar registro de coleta
        db.execute('''
            UPDATE coleta_entrega 
            SET status_coleta = 'Coletado',
                data_coleta = CURRENT_TIMESTAMP
            WHERE cotacao_id = ?
        ''', (cotacao_id,))
        
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/entregas/<int:cotacao_id>/entregar', methods=['POST'])
@login_required
def registrar_entrega(cotacao_id):
    db = get_db()
    
    try:
        # Verificar se a cotação existe e está finalizada
        cotacao = db.execute('''
            SELECT * FROM cotacoes 
            WHERE id = ? AND status = 'Finalizada'
        ''', (cotacao_id,)).fetchone()
        
        if not cotacao:
            return jsonify({'error': 'Cotação não encontrada ou não finalizada'}), 404
        
        # Verificar se já foi coletada
        coleta = db.execute('''
            SELECT * FROM coleta_entrega 
            WHERE cotacao_id = ? AND status_coleta = 'Coletado'
        ''', (cotacao_id,)).fetchone()
        
        if not coleta:
            return jsonify({'error': 'Cotação precisa ser coletada antes de ser entregue'}), 400
        
        # Registrar entrega
        db.execute('''
            UPDATE coleta_entrega 
            SET data_entrega_real = CURRENT_TIMESTAMP
            WHERE cotacao_id = ?
        ''', (cotacao_id,))
        
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/status-pedido/excluir-lote', methods=['POST'])
@login_required
def excluir_cotacoes_status_pedido():
    db = get_db()
    data = request.json
    
    try:
        ids = data.get('ids', [])
        if not ids:
            return jsonify({'error': 'Nenhuma cotação selecionada'}), 400
        
        excluidas = 0
        for cotacao_id in ids:
            # Verificar se a cotação está no status pedido
            cotacao = db.execute('''
                SELECT c.*, ce.* FROM cotacoes c
                JOIN coleta_entrega ce ON c.id = ce.cotacao_id
                WHERE c.id = ? AND c.status = 'Finalizada'
                AND ce.status_coleta IN ('Pendente', 'Coletado')
                AND ce.data_entrega_real IS NULL
            ''', (cotacao_id,)).fetchone()
            
            if cotacao:
                # Retornar cotação para "Em andamento"
                db.execute('''
                    UPDATE cotacoes 
                    SET status = 'Em andamento',
                        proposta_aceita_id = NULL,
                        data_finalizacao = NULL,
                        data_prevista_entrega = NULL
                    WHERE id = ?
                ''', (cotacao_id,))
                
                # Remover registro de coleta/entrega
                db.execute('DELETE FROM coleta_entrega WHERE cotacao_id = ?', (cotacao_id,))
                excluidas += 1
        
        db.commit()
        return jsonify({'success': True, 'excluidas': excluidas})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/coletas/excluir-lote', methods=['POST'])
@login_required
def excluir_coletas():
    db = get_db()
    data = request.json
    
    try:
        ids = data.get('ids', [])
        if not ids:
            return jsonify({'error': 'Nenhuma cotação selecionada'}), 400
        
        excluidas = 0
        for cotacao_id in ids:
            # Verificar se a cotação está aguardando coleta
            cotacao = db.execute('''
                SELECT c.*, ce.* FROM cotacoes c
                JOIN coleta_entrega ce ON c.id = ce.cotacao_id
                WHERE c.id = ? AND c.status = 'Finalizada'
                AND ce.status_coleta = 'Pendente'
            ''', (cotacao_id,)).fetchone()
            
            if cotacao:
                # Retornar cotação para "Em andamento"
                db.execute('''
                    UPDATE cotacoes 
                    SET status = 'Em andamento',
                        proposta_aceita_id = NULL,
                        data_finalizacao = NULL,
                        data_prevista_entrega = NULL
                    WHERE id = ?
                ''', (cotacao_id,))
                
                # Remover registro de coleta/entrega
                db.execute('DELETE FROM coleta_entrega WHERE cotacao_id = ?', (cotacao_id,))
                excluidas += 1
        
        db.commit()
        return jsonify({'success': True, 'excluidas': excluidas})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/transportadoras/excluir-lote', methods=['POST'])
@login_required
def excluir_transportadoras_lote():
    db = get_db()
    data = request.json
    
    try:
        ids = data.get('ids', [])
        if not ids:
            return jsonify({'error': 'Nenhuma transportadora selecionada'}), 400
        
        excluidas = 0
        for transportadora_id in ids:
            # Verificar se há propostas associadas
            propostas = db.execute('''
                SELECT COUNT(*) as count FROM propostas_frete 
                WHERE transportadora_id = ?
            ''', (transportadora_id,)).fetchone()
            
            # Excluir propostas associadas primeiro
            if propostas['count'] > 0:
                db.execute('DELETE FROM propostas_frete WHERE transportadora_id = ?', (transportadora_id,))
            
            # Excluir transportadora
            db.execute('DELETE FROM transportadoras WHERE id = ?', (transportadora_id,))
            excluidas += 1
        
        db.commit()
        return jsonify({'success': True, 'excluidas': excluidas})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/transportadoras/bloquear-lote', methods=['POST'])
@login_required
def bloquear_transportadoras_lote():
    db = get_db()
    data = request.json
    
    try:
        ids = data.get('ids', [])
        acao = data.get('acao', 'bloquear')
        motivo = data.get('motivo', '')
        
        if not ids:
            return jsonify({'error': 'Nenhuma transportadora selecionada'}), 400
        
        if acao == 'bloquear' and not motivo:
            return jsonify({'error': 'Motivo do bloqueio é obrigatório'}), 400
        
        afetadas = 0
        for transportadora_id in ids:
            if acao == 'bloquear':
                db.execute('''
                    UPDATE transportadoras 
                    SET bloqueada = 1, motivo_bloqueio = ?
                    WHERE id = ?
                ''', (motivo, transportadora_id))
            else:
                db.execute('''
                    UPDATE transportadoras 
                    SET bloqueada = 0, motivo_bloqueio = NULL
                    WHERE id = ?
                ''', (transportadora_id,))
            afetadas += 1
        
        db.commit()
        return jsonify({'success': True, 'afetadas': afetadas})
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/relatorios/data')
@login_required
def relatorio_data():
    db = get_db()
    
    try:
        data_inicio = request.args.get('data_inicio')
        data_fim = request.args.get('data_fim')
        transportadoras = request.args.get('transportadoras', '')
        estados = request.args.get('estados', '')
        
        if not data_inicio or not data_fim:
            return jsonify({'error': 'Data início e data fim são obrigatórias'}), 400
        
        # Construir consulta base
        query_where = "WHERE c.status = 'Finalizada' AND date(c.data_finalizacao) BETWEEN ? AND ?"
        params = [data_inicio, data_fim]
        
        # Filtro por transportadoras
        if transportadoras:
            transportadoras_list = transportadoras.split(',')
            placeholders = ','.join(['?'] * len(transportadoras_list))
            query_where += f" AND pf.transportadora_id IN ({placeholders})"
            params.extend(transportadoras_list)
        
        # Filtro por estados
        if estados:
            estados_list = estados.split(',')
            estado_conditions = []
            for estado in estados_list:
                estado_conditions.append("cl.estado = ?")
                params.append(estado)
            query_where += f" AND ({' OR '.join(estado_conditions)})"
        
        # Consulta estatísticas gerais
        stats = db.execute(f'''
            SELECT 
                COUNT(DISTINCT c.id) as total_cotacoes,
                SUM(c.valor_nota_fiscal) as valor_total_nf,
                SUM(pf.valor_final) as valor_total_frete,
                SUM(c.volume) as volume_total
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            {query_where}
        ''', params).fetchone()
        
        # Consulta por estado
        por_estado = db.execute(f'''
            SELECT 
                cl.estado,
                COUNT(DISTINCT c.id) as total_cotacoes,
                SUM(c.valor_nota_fiscal) as valor_mercadoria,
                SUM(pf.valor_final) as valor_frete,
                SUM(c.volume) as volume
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            {query_where}
            GROUP BY cl.estado
            ORDER BY valor_frete DESC
        ''', params).fetchall()
        
        # Top clientes
        top_clientes = db.execute(f'''
            SELECT 
                cl.nome,
                COUNT(DISTINCT c.id) as quantidade,
                SUM(c.valor_nota_fiscal) as valor_total
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            {query_where}
            GROUP BY cl.id, cl.nome
            ORDER BY quantidade DESC
            LIMIT 10
        ''', params).fetchall()
        
        # Top transportadoras
        top_transportadoras = db.execute(f'''
            SELECT 
                t.nome,
                COUNT(DISTINCT c.id) as quantidade_fretes,
                SUM(pf.valor_final) as valor_total_frete,
                SUM(c.volume) as volume_total,
                SUM(c.valor_nota_fiscal) as valor_mercadoria
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            GROUP BY t.id, t.nome
            ORDER BY quantidade_fretes DESC
            LIMIT 10
        ''', params).fetchall()
        
        return jsonify({
            'total_cotacoes': stats['total_cotacoes'] or 0,
            'valor_total_nf': float(stats['valor_total_nf'] or 0),
            'valor_total_frete': float(stats['valor_total_frete'] or 0),
            'volume_total': float(stats['volume_total'] or 0),
            'por_estado': [dict(e) for e in por_estado],
            'clientes': [dict(c) for c in top_clientes],
            'transportadoras': [dict(t) for t in top_transportadoras]
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/relatorios/pdf')
@login_required
def relatorio_pdf():
    if 'relatorio_pdf_limpo' in globals():
        return relatorio_pdf_limpo()

    try:
        data_inicio = request.args.get('data_inicio')
        data_fim = request.args.get('data_fim')
        transportadoras = request.args.get('transportadoras', '')
        estados = request.args.get('estados', '')
        
        if not data_inicio or not data_fim:
            return jsonify({'error': 'Data início e data fim são obrigatórias'}), 400
        
        # Buscar dados do relatório
        db = get_db()
        
        # Construir consulta base
        query_where = "WHERE c.status = 'Finalizada' AND date(c.data_finalizacao) BETWEEN ? AND ?"
        params = [data_inicio, data_fim]
        
        # Filtro por transportadoras
        if transportadoras:
            transportadoras_list = transportadoras.split(',')
            placeholders = ','.join(['?'] * len(transportadoras_list))
            query_where += f" AND pf.transportadora_id IN ({placeholders})"
            params.extend(transportadoras_list)
        
        # Filtro por estados
        if estados:
            estados_list = estados.split(',')
            estado_conditions = []
            for estado in estados_list:
                estado_conditions.append("cl.estado = ?")
                params.append(estado)
            query_where += f" AND ({' OR '.join(estado_conditions)})"
        
        # Consulta dados detalhados
        dados = db.execute(f'''
            SELECT 
                c.numero_cotacao,
                c.data_cotacao,
                c.valor_nota_fiscal,
                c.peso,
                c.volume,
                c.numero_nf,
                cl.nome as cliente_nome,
                cl.estado as cliente_estado,
                cl.cidade as cliente_cidade,
                t.nome as transportadora_nome,
                pf.valor_final as valor_frete,
                pf.tempo_entrega,
                pf.porcentagem_sobre_nota,
                ce.data_coleta,
                ce.data_entrega_real
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            LEFT JOIN coleta_entrega ce ON c.id = ce.cotacao_id
            {query_where}
            ORDER BY c.data_finalizacao DESC
        ''', params).fetchall()
        
        # Criar PDF
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4)
        elements = []
        
        # Estilos
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'Title',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#2c3e50'),
            alignment=TA_CENTER,
            spaceAfter=20
        )
        
        header_style = ParagraphStyle(
            'Header',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=colors.HexColor('#3498db'),
            spaceAfter=10
        )
        
        normal_style = ParagraphStyle(
            'Normal',
            parent=styles['Normal'],
            fontSize=9
        )
        
        # Título
        title = Paragraph(f"RELATÓRIO DE FRETES - {data_inicio} a {data_fim}", title_style)
        elements.append(title)
        
        # Filtros aplicados
        filtros_texto = []
        if transportadoras:
            filtros_texto.append(f"Transportadoras: {transportadoras}")
        if estados:
            filtros_texto.append(f"Estados: {estados}")
        
        if filtros_texto:
            filtros_para = Paragraph("Filtros: " + " | ".join(filtros_texto), normal_style)
            elements.append(filtros_para)
            elements.append(Spacer(1, 10))
        
        # Dados resumidos
        stats = db.execute(f'''
            SELECT 
                COUNT(DISTINCT c.id) as total_cotacoes,
                SUM(c.valor_nota_fiscal) as valor_total_nf,
                SUM(pf.valor_final) as valor_total_frete
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            {query_where}
        ''', params).fetchone()
        
        resumo_data = [
            ["Total de Cotações", f"{stats['total_cotacoes'] or 0}"],
            ["Valor Total NF", f"R$ {float(stats['valor_total_nf'] or 0):,.2f}"],
            ["Valor Total Frete", f"R$ {float(stats['valor_total_frete'] or 0):,.2f}"]
        ]
        
        resumo_table = Table(resumo_data, colWidths=[200, 150])
        resumo_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8f9fa')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#2c3e50')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#dee2e6'))
        ]))
        elements.append(resumo_table)
        elements.append(Spacer(1, 20))
        
        # Tabela detalhada
        if dados:
            header = ["Cotação", "Cliente", "Estado", "Valor NF", "Frete", "%", "NF", "Transportadora"]
            table_data = [header]
            
            for d in dados:
                row = [
                    d['numero_cotacao'],
                    d['cliente_nome'],
                    d['cliente_estado'],
                    f"R$ {float(d['valor_nota_fiscal'] or 0):,.2f}",
                    f"R$ {float(d['valor_frete'] or 0):,.2f}",
                    f"{float(d['porcentagem_sobre_nota'] or 0):.2f}%",
                    d['numero_nf'] or '-',
                    d['transportadora_nome']
                ]
                table_data.append(row)
            
            table = Table(table_data, colWidths=[60, 90, 40, 60, 60, 40, 50, 90])
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498db')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 8),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                ('TEXTCOLOR', (0, 1), (-1, -1), colors.HexColor('#2c3e50')),
                ('FONTSIZE', (0, 1), (-1, -1), 7),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dee2e6')),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')])
            ]))
            
            elements.append(Paragraph("Detalhamento das Cotações", header_style))
            elements.append(table)
        else:
            elements.append(Paragraph("Nenhum dado encontrado com os filtros aplicados.", normal_style))
        
        # Adicionar rodapé com data de geração
        elements.append(Spacer(1, 30))
        data_geracao = datetime.now().strftime("%d/%m/%Y %H:%M")
        rodape = Paragraph(f"Gerado em: {data_geracao} | Usuário: {session['username']}", normal_style)
        elements.append(rodape)
        
        # Gerar PDF
        doc.build(elements)
        
        buffer.seek(0)
        return send_file(buffer, mimetype='application/pdf', as_attachment=True, download_name=f'relatorio_fretes_{data_inicio}_{data_fim}.pdf')
    
    except Exception as e:
        return jsonify({'error': str(e)}), 400

def relatorio_pdf_moderno():
    try:
        data_inicio = request.args.get('data_inicio')
        data_fim = request.args.get('data_fim')
        transportadoras = request.args.get('transportadoras', '')
        estados = request.args.get('estados', '')

        if not data_inicio or not data_fim:
            return jsonify({'error': 'Data inicio e data fim sao obrigatorias'}), 400

        def format_brl(valor):
            valor = float(valor or 0)
            return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        def format_numero(valor, casas=2):
            valor = float(valor or 0)
            return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

        def format_data(data):
            try:
                return datetime.strptime(data, "%Y-%m-%d").strftime("%d/%m/%Y")
            except (TypeError, ValueError):
                return data or "-"

        def format_medidas(medidas_texto):
            if not medidas_texto:
                return "-"
            try:
                medidas = json.loads(medidas_texto)
                partes = []
                for medida in medidas[:3]:
                    largura = float(medida.get('largura') or 0)
                    comprimento = float(medida.get('comprimento') or 0)
                    altura = float(medida.get('altura') or 0)
                    partes.append(f"{format_numero(largura, 2)}x{format_numero(comprimento, 2)}x{format_numero(altura, 2)}")
                if len(medidas) > 3:
                    partes.append(f"+{len(medidas) - 3}")
                return "; ".join(partes) or "-"
            except Exception:
                return str(medidas_texto)[:80]

        db = get_db()
        query_where = "WHERE c.status = 'Finalizada' AND date(c.data_finalizacao) BETWEEN ? AND ?"
        params = [data_inicio, data_fim]

        if transportadoras:
            transportadoras_list = transportadoras.split(',')
            placeholders = ','.join(['?'] * len(transportadoras_list))
            query_where += f" AND pf.transportadora_id IN ({placeholders})"
            params.extend(transportadoras_list)

        if estados:
            estados_list = estados.split(',')
            estado_conditions = []
            for estado in estados_list:
                estado_conditions.append("cl.estado = ?")
                params.append(estado)
            query_where += f" AND ({' OR '.join(estado_conditions)})"

        dados = db.execute(f'''
            SELECT 
                c.numero_cotacao,
                c.valor_nota_fiscal,
                c.numero_nf,
                cl.nome as cliente_nome,
                cl.estado as cliente_estado,
                t.nome as transportadora_nome,
                pf.valor_final as valor_frete,
                pf.porcentagem_sobre_nota
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            ORDER BY c.data_finalizacao DESC
        ''', params).fetchall()

        grafico_transportadoras = db.execute(f'''
            SELECT 
                t.nome,
                COUNT(DISTINCT c.id) as fretes,
                COALESCE(SUM(pf.valor_final), 0) as valor_frete
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            GROUP BY t.id, t.nome
            ORDER BY valor_frete DESC
            LIMIT 6
        ''', params).fetchall()

        grafico_estados = db.execute(f'''
            SELECT 
                cl.estado,
                COUNT(DISTINCT c.id) as fretes
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            GROUP BY cl.estado
            ORDER BY fretes DESC
            LIMIT 6
        ''', params).fetchall()

        stats = db.execute(f'''
            SELECT 
                COUNT(DISTINCT c.id) as total_cotacoes,
                SUM(c.valor_nota_fiscal) as valor_total_nf,
                SUM(pf.valor_final) as valor_total_frete
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            {query_where}
        ''', params).fetchone()

        por_estado = db.execute(f'''
            SELECT 
                cl.estado,
                COUNT(DISTINCT c.id) as total_cotacoes,
                SUM(c.valor_nota_fiscal) as valor_mercadoria,
                SUM(pf.valor_final) as valor_frete
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            {query_where}
            GROUP BY cl.estado
            ORDER BY valor_frete DESC
            LIMIT 8
        ''', params).fetchall()

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=1.1 * cm,
            leftMargin=1.1 * cm,
            topMargin=1.55 * cm,
            bottomMargin=1.35 * cm
        )

        styles = getSampleStyleSheet()
        brand_color = colors.HexColor('#0f172a')
        accent_color = colors.HexColor('#4f46e5')
        muted_color = colors.HexColor('#64748b')
        border_color = colors.HexColor('#e2e8f0')
        soft_bg = colors.HexColor('#f8fafc')

        title_style = ParagraphStyle('ReportTitle', parent=styles['Heading1'], fontSize=18, leading=22, textColor=brand_color, alignment=TA_LEFT, spaceAfter=6)
        metric_style = ParagraphStyle('ReportMetric', parent=styles['Heading2'], fontSize=12, leading=14, textColor=brand_color, alignment=TA_LEFT, spaceAfter=0)
        header_style = ParagraphStyle('ReportHeader', parent=styles['Heading2'], fontSize=11, leading=14, textColor=brand_color, spaceBefore=8, spaceAfter=8)
        normal_style = ParagraphStyle('ReportNormal', parent=styles['Normal'], fontSize=8, leading=10, textColor=colors.HexColor('#334155'))
        small_style = ParagraphStyle('ReportSmall', parent=normal_style, fontSize=7, leading=9, textColor=muted_color)
        cell_style = ParagraphStyle('ReportCell', parent=normal_style, fontSize=7, leading=8, wordWrap='CJK')

        def draw_page(canvas, doc):
            canvas.saveState()
            width, height = A4
            canvas.setFillColor(brand_color)
            canvas.rect(0, height - 0.95 * cm, width, 0.95 * cm, stroke=0, fill=1)
            canvas.setFillColor(colors.white)
            canvas.setFont('Helvetica-Bold', 9)
            canvas.drawString(1.1 * cm, height - 0.58 * cm, 'NexaFrete - Gestao de Transportes')
            canvas.setFont('Helvetica', 7)
            canvas.drawRightString(width - 1.1 * cm, height - 0.58 * cm, f'Pagina {doc.page}')
            canvas.setStrokeColor(border_color)
            canvas.setLineWidth(0.5)
            canvas.line(1.1 * cm, 1.0 * cm, width - 1.1 * cm, 1.0 * cm)
            canvas.setFillColor(muted_color)
            canvas.setFont('Helvetica', 7)
            canvas.drawString(1.1 * cm, 0.65 * cm, f'Gerado em {datetime.now().strftime("%d/%m/%Y %H:%M")} por {session["username"]}')
            canvas.restoreState()

        total_cotacoes = stats['total_cotacoes'] or 0
        valor_total_nf = float(stats['valor_total_nf'] or 0)
        valor_total_frete = float(stats['valor_total_frete'] or 0)
        percentual_frete = (valor_total_frete / valor_total_nf * 100) if valor_total_nf else 0

        elements = [
            Paragraph("Relatorio de Fretes", title_style),
            Paragraph(f"Periodo analisado: {format_data(data_inicio)} ate {format_data(data_fim)}", normal_style),
            Spacer(1, 8)
        ]

        filtros_texto = []
        if transportadoras:
            filtros_texto.append(f"Transportadoras: {transportadoras}")
        if estados:
            filtros_texto.append(f"Estados: {estados}")
        if filtros_texto:
            elements.append(Paragraph("Filtros aplicados: " + " | ".join(filtros_texto), normal_style))
            elements.append(Spacer(1, 8))

        resumo_data = [
            [Paragraph("Cotacoes", small_style), Paragraph("Valor das NFs", small_style), Paragraph("Frete total", small_style), Paragraph("% frete/NF", small_style)],
            [Paragraph(str(total_cotacoes), metric_style), Paragraph(format_brl(valor_total_nf), metric_style), Paragraph(format_brl(valor_total_frete), metric_style), Paragraph(f"{format_numero(percentual_frete, 2)}%", metric_style)]
        ]
        resumo_table = Table(resumo_data, colWidths=[4.1 * cm, 4.5 * cm, 4.5 * cm, 4.0 * cm], hAlign='LEFT')
        resumo_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), soft_bg),
            ('BOX', (0, 0), (-1, -1), 0.6, border_color),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, border_color),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8)
        ]))
        elements.append(resumo_table)
        elements.append(Spacer(1, 12))

        if por_estado:
            elements.append(Paragraph("Resumo por Estado", header_style))
            estado_data = [["Estado", "Cotacoes", "Valor NF", "Frete", "%"]]
            for e in por_estado:
                valor_nf_estado = float(e['valor_mercadoria'] or 0)
                valor_frete_estado = float(e['valor_frete'] or 0)
                perc_estado = (valor_frete_estado / valor_nf_estado * 100) if valor_nf_estado else 0
                estado_data.append([e['estado'] or '-', str(e['total_cotacoes'] or 0), format_brl(valor_nf_estado), format_brl(valor_frete_estado), f"{format_numero(perc_estado, 2)}%"])

            estado_table = Table(estado_data, colWidths=[2.2 * cm, 3.0 * cm, 4.2 * cm, 4.2 * cm, 2.3 * cm], hAlign='LEFT')
            estado_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), accent_color),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 7),
                ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
                ('ALIGN', (0, 0), (0, -1), 'CENTER'),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, soft_bg]),
                ('GRID', (0, 0), (-1, -1), 0.35, border_color),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6)
            ]))
            elements.append(estado_table)
            elements.append(Spacer(1, 12))

        if dados:
            elements.append(Paragraph("Detalhamento das Cotacoes", header_style))
            table_data = [["Cotacao", "Cliente", "UF", "Valor NF", "Frete", "%", "NF", "Transportadora"]]
            for d in dados:
                table_data.append([
                    Paragraph(str(d['numero_cotacao'] or '-'), cell_style),
                    Paragraph(str(d['cliente_nome'] or '-'), cell_style),
                    d['cliente_estado'] or '-',
                    format_brl(d['valor_nota_fiscal']),
                    format_brl(d['valor_frete']),
                    f"{format_numero(d['porcentagem_sobre_nota'], 2)}%",
                    d['numero_nf'] or '-',
                    Paragraph(str(d['transportadora_nome'] or '-'), cell_style)
                ])

            table = Table(table_data, colWidths=[2.0 * cm, 3.2 * cm, 1.0 * cm, 2.4 * cm, 2.3 * cm, 1.4 * cm, 2.0 * cm, 3.3 * cm], repeatRows=1)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), brand_color),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('ALIGN', (2, 1), (2, -1), 'CENTER'),
                ('ALIGN', (3, 1), (6, -1), 'RIGHT'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('FONTSIZE', (0, 0), (-1, -1), 7),
                ('GRID', (0, 0), (-1, -1), 0.3, border_color),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, soft_bg]),
                ('TOPPADDING', (0, 0), (-1, -1), 5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 5)
            ]))
            elements.append(table)
        else:
            elements.append(Paragraph("Nenhum dado encontrado com os filtros aplicados.", normal_style))

        doc.build(elements, onFirstPage=draw_page, onLaterPages=draw_page)
        buffer.seek(0)
        return send_file(buffer, mimetype='application/pdf', as_attachment=True, download_name=f'relatorio_fretes_{data_inicio}_{data_fim}.pdf')

    except Exception as e:
        return jsonify({'error': str(e)}), 400

def relatorio_pdf_limpo():
    try:
        data_inicio = request.args.get('data_inicio')
        data_fim = request.args.get('data_fim')
        transportadoras = request.args.get('transportadoras', '')
        estados = request.args.get('estados', '')

        if not data_inicio or not data_fim:
            return jsonify({'error': 'Data inicio e data fim sao obrigatorias'}), 400

        def format_brl(valor):
            valor = float(valor or 0)
            return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        def format_numero(valor, casas=2):
            valor = float(valor or 0)
            return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

        def format_data(data):
            try:
                return datetime.strptime(data, "%Y-%m-%d").strftime("%d/%m/%Y")
            except (TypeError, ValueError):
                return data or "-"

        def format_medidas(medidas_texto):
            if not medidas_texto:
                return "-"
            try:
                medidas = json.loads(medidas_texto)
                partes = []
                for medida in medidas[:3]:
                    largura = float(medida.get('largura') or 0)
                    comprimento = float(medida.get('comprimento') or 0)
                    altura = float(medida.get('altura') or 0)
                    partes.append(f"{format_numero(largura, 2)}x{format_numero(comprimento, 2)}x{format_numero(altura, 2)}")
                if len(medidas) > 3:
                    partes.append(f"+{len(medidas) - 3}")
                return "; ".join(partes) or "-"
            except Exception:
                return str(medidas_texto)[:80]

        db = get_db()
        query_where = "WHERE c.status = 'Finalizada' AND date(c.data_finalizacao) BETWEEN ? AND ?"
        params = [data_inicio, data_fim]

        if transportadoras:
            transportadoras_list = transportadoras.split(',')
            placeholders = ','.join(['?'] * len(transportadoras_list))
            query_where += f" AND pf.transportadora_id IN ({placeholders})"
            params.extend(transportadoras_list)

        if estados:
            estados_list = estados.split(',')
            estado_conditions = []
            for estado in estados_list:
                estado_conditions.append("cl.estado = ?")
                params.append(estado)
            query_where += f" AND ({' OR '.join(estado_conditions)})"

        stats = db.execute(f'''
            SELECT 
                COUNT(DISTINCT c.id) as total_cotacoes,
                SUM(c.valor_nota_fiscal) as valor_total_nf,
                SUM(pf.valor_final) as valor_total_frete
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            {query_where}
        ''', params).fetchone()

        dados = db.execute(f'''
            SELECT 
                c.numero_cotacao,
                c.valor_nota_fiscal,
                c.volume,
                c.peso,
                c.medidas,
                cl.nome as cliente_nome,
                cl.estado as cliente_estado,
                t.nome as transportadora_nome,
                pf.valor_final as valor_frete,
                pf.porcentagem_sobre_nota
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            ORDER BY c.data_finalizacao DESC
        ''', params).fetchall()

        grafico_transportadoras = db.execute(f'''
            SELECT 
                t.nome,
                COUNT(DISTINCT c.id) as fretes,
                COALESCE(SUM(pf.valor_final), 0) as valor_frete
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            GROUP BY t.id, t.nome
            ORDER BY valor_frete DESC
            LIMIT 6
        ''', params).fetchall()

        grafico_estados = db.execute(f'''
            SELECT 
                cl.estado,
                COUNT(DISTINCT c.id) as fretes
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            GROUP BY cl.estado
            ORDER BY fretes DESC
            LIMIT 6
        ''', params).fetchall()

        resumo_transportadoras = db.execute(f'''
            SELECT
                t.nome,
                COUNT(DISTINCT c.id) as total_fretes,
                COALESCE(SUM(pf.valor_final), 0) as faturamento_frete,
                COALESCE(SUM(c.valor_nota_fiscal), 0) as valor_mercadoria,
                COALESCE(SUM(c.volume), 0) as volume_total,
                COALESCE(SUM(c.peso), 0) as peso_total
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            GROUP BY t.id, t.nome
            ORDER BY faturamento_frete DESC
        ''', params).fetchall()

        resumo_estados = db.execute(f'''
            SELECT
                cl.estado,
                COUNT(DISTINCT c.id) as total_fretes,
                COALESCE(SUM(pf.valor_final), 0) as faturamento_frete,
                COALESCE(SUM(c.valor_nota_fiscal), 0) as valor_mercadoria,
                COALESCE(SUM(c.volume), 0) as volume_total,
                COALESCE(SUM(c.peso), 0) as peso_total
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            GROUP BY cl.estado
            ORDER BY faturamento_frete DESC
        ''', params).fetchall()

        resumo_clientes = db.execute(f'''
            SELECT
                cl.nome,
                COUNT(DISTINCT c.id) as total_fretes,
                COALESCE(SUM(pf.valor_final), 0) as faturamento_frete,
                COALESCE(SUM(c.valor_nota_fiscal), 0) as valor_mercadoria,
                COALESCE(SUM(c.volume), 0) as volume_total,
                COALESCE(SUM(c.peso), 0) as peso_total
            FROM cotacoes c
            JOIN clientes cl ON c.cliente_id = cl.id
            JOIN propostas_frete pf ON c.proposta_aceita_id = pf.id
            JOIN transportadoras t ON pf.transportadora_id = t.id
            {query_where}
            GROUP BY cl.id, cl.nome
            ORDER BY valor_mercadoria DESC
        ''', params).fetchall()

        page_size = landscape(A4)
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=page_size,
            rightMargin=1.2 * cm,
            leftMargin=1.2 * cm,
            topMargin=1.35 * cm,
            bottomMargin=1.1 * cm
        )

        styles = getSampleStyleSheet()
        ink = colors.HexColor('#111827')
        muted = colors.HexColor('#6b7280')
        line = colors.HexColor('#e5e7eb')
        soft = colors.HexColor('#f9fafb')
        accent = colors.HexColor('#2563eb')
        brand = colors.HexColor('#0f766e')

        title_style = ParagraphStyle('CleanTitle', parent=styles['Heading1'], fontSize=15, leading=18, textColor=ink, alignment=TA_CENTER, spaceAfter=4, spaceBefore=2)
        section_title_style = ParagraphStyle('SectionTitle', parent=styles['Heading2'], fontSize=10, leading=12, textColor=ink, alignment=TA_CENTER, spaceAfter=6, spaceBefore=8)
        subtitle_style = ParagraphStyle('CleanSubtitle', parent=styles['Normal'], fontSize=8, leading=10, textColor=muted, alignment=TA_CENTER, spaceAfter=4)
        metric_label_style = ParagraphStyle('MetricLabel', parent=styles['Normal'], fontSize=7, leading=8, textColor=muted, alignment=TA_CENTER)
        metric_value_style = ParagraphStyle('MetricValue', parent=styles['Heading2'], fontSize=11, leading=13, textColor=ink, alignment=TA_CENTER, spaceAfter=0)
        cell_style = ParagraphStyle('CleanCell', parent=styles['Normal'], fontSize=7, leading=8, textColor=ink, wordWrap='CJK')

        def draw_page(canvas, doc):
            canvas.saveState()
            width, height = page_size

            logo_paths = [
                os.path.join(app.root_path, 'static', 'mt_sistemas_logo.png'),
                os.path.join(app.root_path, 'static', 'mt_sistemas_logo.jpg'),
                os.path.join(app.root_path, 'static', 'mt_sistemas_logo.jpeg'),
                os.path.join(app.root_path, 'static', 'mt_sistemas_logo.webp'),
                os.path.join(app.root_path, 'static', 'logo_mt_sistemas.png'),
                os.path.join(app.root_path, 'static', 'logo_mt_sistemas.jpg'),
                os.path.join(app.root_path, 'static', 'logo_mt_sistemas.jpeg'),
                os.path.join(app.root_path, 'static', 'logo_mt_sistemas.webp'),
                os.path.join(app.root_path, 'static', 'mt_sistemas.png'),
                os.path.join(app.root_path, 'static', 'mt_sistemas.jpg'),
                os.path.join(app.root_path, 'static', 'mt_sistemas.jpeg'),
                os.path.join(app.root_path, 'static', 'mt_sistemas.webp'),
                os.path.join(app.root_path, 'static', 'img', 'mt_sistemas_logo.png'),
                os.path.join(app.root_path, 'static', 'img', 'mt_sistemas_logo.jpg'),
                os.path.join(app.root_path, 'static', 'img', 'mt_sistemas_logo.jpeg'),
                os.path.join(app.root_path, 'static', 'img', 'mt_sistemas_logo.webp'),
                os.path.join(app.root_path, 'static', 'images', 'mt_sistemas_logo.png'),
                os.path.join(app.root_path, 'static', 'images', 'mt_sistemas_logo.jpg'),
                os.path.join(app.root_path, 'static', 'images', 'mt_sistemas_logo.jpeg'),
                os.path.join(app.root_path, 'static', 'images', 'mt_sistemas_logo.webp'),
                os.path.join(app.root_path, 'static', 'logo.png'),
                os.path.join(app.root_path, 'static', 'img', 'logo.png'),
                os.path.join(app.root_path, 'static', 'images', 'logo.png'),
            ]
            logo_path = next((path for path in logo_paths if os.path.exists(path)), None)

            canvas.saveState()
            try:
                if hasattr(canvas, 'setFillAlpha'):
                    canvas.setFillAlpha(0.12)
                if hasattr(canvas, 'setStrokeAlpha'):
                    canvas.setStrokeAlpha(0.12)

                if logo_path:
                    logo = ImageReader(logo_path)
                    logo_width, logo_height = logo.getSize()
                    max_width = 15 * cm
                    max_height = 9 * cm
                    scale = min(max_width / logo_width, max_height / logo_height)
                    draw_width = logo_width * scale
                    draw_height = logo_height * scale
                    canvas.drawImage(
                        logo,
                        (width - draw_width) / 2,
                        (height - draw_height) / 2,
                        width=draw_width,
                        height=draw_height,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
            finally:
                canvas.restoreState()

            canvas.setStrokeColor(line)
            canvas.setLineWidth(0.5)
            canvas.line(1.2 * cm, height - 1.0 * cm, width - 1.2 * cm, height - 1.0 * cm)
            canvas.line(1.2 * cm, 0.75 * cm, width - 1.2 * cm, 0.75 * cm)
            canvas.setFillColor(muted)
            canvas.setFont('Helvetica', 7)
            canvas.drawString(1.2 * cm, 0.45 * cm, 'NexaFrete')
            canvas.drawRightString(width - 1.2 * cm, 0.45 * cm, f'Pagina {doc.page}')
            canvas.restoreState()

        total_cotacoes = stats['total_cotacoes'] or 0
        valor_total_nf = float(stats['valor_total_nf'] or 0)
        valor_total_frete = float(stats['valor_total_frete'] or 0)
        percentual_frete = (valor_total_frete / valor_total_nf * 100) if valor_total_nf else 0

        elements = [
            Paragraph("NexaFrete | Relatorio de Fretes", title_style),
            Paragraph(f"Periodo: {format_data(data_inicio)} a {format_data(data_fim)} | Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}", subtitle_style),
            Spacer(1, 6)
        ]

        resumo_data = [
            [Paragraph("Cotacoes finalizadas", metric_label_style), Paragraph("Valor total NF", metric_label_style), Paragraph("Frete total", metric_label_style), Paragraph("Frete sobre NF", metric_label_style)],
            [Paragraph(str(total_cotacoes), metric_value_style), Paragraph(format_brl(valor_total_nf), metric_value_style), Paragraph(format_brl(valor_total_frete), metric_value_style), Paragraph(f"{format_numero(percentual_frete, 2)}%", metric_value_style)]
        ]
        resumo_table = Table(resumo_data, colWidths=[6.0 * cm, 6.0 * cm, 6.0 * cm, 6.0 * cm], hAlign='CENTER')
        resumo_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), soft),
            ('BOX', (0, 0), (-1, -1), 0.4, line),
            ('INNERGRID', (0, 0), (-1, -1), 0.25, line),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6)
        ]))
        elements.append(resumo_table)
        elements.append(Spacer(1, 8))

        grafico_transportadoras = grafico_transportadoras if 'grafico_transportadoras' in locals() else []
        grafico_estados = grafico_estados if 'grafico_estados' in locals() else []
        chart_cells = []

        if grafico_transportadoras:
            drawing = Drawing(360, 170)
            drawing.add(String(0, 155, 'Frete por transportadora (R$ mil)', fontName='Helvetica-Bold', fontSize=9, fillColor=ink))
            chart = VerticalBarChart()
            chart.x = 20
            chart.y = 28
            chart.height = 105
            chart.width = 315
            valores = [float(r['valor_frete'] or 0) / 1000 for r in grafico_transportadoras]
            chart.data = [valores]
            chart.categoryAxis.categoryNames = [str(r['nome'] or '-')[:13] for r in grafico_transportadoras]
            chart.valueAxis.valueMin = 0
            chart.valueAxis.valueMax = max(valores) * 1.2 if valores and max(valores) > 0 else 1
            chart.barLabelFormat = '%.1f'
            chart.barLabels.fontSize = 6
            chart.barLabels.nudge = 6
            chart.valueAxis.visibleGrid = 1
            chart.valueAxis.gridStrokeColor = line
            chart.bars[0].fillColor = brand
            chart.bars[0].strokeColor = brand
            chart.categoryAxis.labels.fontSize = 6
            chart.categoryAxis.labels.angle = 25
            chart.valueAxis.labels.fontSize = 6
            drawing.add(chart)
            chart_cells.append(drawing)

        if grafico_estados:
            drawing = Drawing(250, 170)
            drawing.add(String(0, 155, 'Participacao por UF', fontName='Helvetica-Bold', fontSize=9, fillColor=ink))
            pie = Pie()
            pie.x = 45
            pie.y = 20
            pie.width = 118
            pie.height = 118
            pie.data = [int(r['fretes'] or 0) for r in grafico_estados]
            pie.labels = [f"{str(r['estado'] or '-')}: {int(r['fretes'] or 0)}" for r in grafico_estados]
            palette = [brand, accent, colors.HexColor('#10b981'), colors.HexColor('#f59e0b'), colors.HexColor('#64748b'), colors.HexColor('#94a3b8')]
            for idx, color in enumerate(palette[:len(pie.data)]):
                pie.slices[idx].fillColor = color
                pie.slices[idx].strokeColor = colors.white
            pie.slices.fontSize = 7
            drawing.add(pie)
            chart_cells.append(drawing)

        if chart_cells:
            while len(chart_cells) < 2:
                chart_cells.append(Paragraph("", subtitle_style))
            charts_table = Table([chart_cells[:2]], colWidths=[13.8 * cm, 9.8 * cm], hAlign='CENTER')
            charts_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.white),
                ('BOX', (0, 0), (-1, -1), 0.4, line),
                ('INNERGRID', (0, 0), (-1, -1), 0.25, line),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('LEFTPADDING', (0, 0), (-1, -1), 8),
                ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8)
            ]))
            elements.append(charts_table)
            elements.append(Spacer(1, 8))

        if dados:
            elements.append(Paragraph("Detalhamento das Entregas", section_title_style))
            table_data = [["Cliente", "UF", "Valor NF", "Frete", "%", "Vol. m3", "Medidas LxCxA", "Transportadora"]]
            for d in dados:
                table_data.append([
                    Paragraph(str(d['cliente_nome'] or '-'), cell_style),
                    d['cliente_estado'] or '-',
                    format_brl(d['valor_nota_fiscal']),
                    format_brl(d['valor_frete']),
                    f"{format_numero(d['porcentagem_sobre_nota'], 2)}%",
                    format_numero(d['volume'], 3),
                    Paragraph(format_medidas(d['medidas']), cell_style),
                    Paragraph(str(d['transportadora_nome'] or '-'), cell_style)
                ])

            table = Table(table_data, colWidths=[4.4 * cm, 0.9 * cm, 2.8 * cm, 2.6 * cm, 1.3 * cm, 1.6 * cm, 5.0 * cm, 4.7 * cm], repeatRows=1, hAlign='CENTER')
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.white),
                ('TEXTCOLOR', (0, 0), (-1, 0), muted),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 7),
                ('LINEBELOW', (0, 0), (-1, 0), 0.8, accent),
                ('LINEBELOW', (0, 1), (-1, -1), 0.25, line),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('ALIGN', (0, 1), (0, -1), 'LEFT'),
                ('ALIGN', (1, 1), (1, -1), 'CENTER'),
                ('ALIGN', (2, 1), (5, -1), 'RIGHT'),
                ('ALIGN', (6, 1), (7, -1), 'LEFT'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, soft]),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6)
            ]))
            elements.append(table)
        else:
            elements.append(Paragraph("Nenhum dado encontrado com os filtros aplicados.", subtitle_style))

        def montar_tabela_resumo(titulo, linhas, primeira_coluna):
            if not linhas:
                return

            elements.append(Spacer(1, 8))
            elements.append(Paragraph(titulo, section_title_style))

            resumo = [[primeira_coluna, "Fretes", "Frete Faturado", "Mercadoria", "% Frete/NF", "Volume m3", "Peso kg"]]
            for item in linhas:
                valor_mercadoria = float(item['valor_mercadoria'] or 0)
                faturamento_frete = float(item['faturamento_frete'] or 0)
                percentual = (faturamento_frete / valor_mercadoria * 100) if valor_mercadoria else 0
                nome = item['nome'] if primeira_coluna in ("Transportadora", "Cliente") else item['estado']
                resumo.append([
                    Paragraph(str(nome or '-'), cell_style),
                    str(item['total_fretes'] or 0),
                    format_brl(faturamento_frete),
                    format_brl(valor_mercadoria),
                    f"{format_numero(percentual, 2)}%",
                    format_numero(item['volume_total'], 3),
                    format_numero(item['peso_total'], 2)
                ])

            resumo_table = Table(
                resumo,
                colWidths=[5.6 * cm, 1.6 * cm, 3.4 * cm, 3.5 * cm, 2.4 * cm, 2.6 * cm, 2.6 * cm],
                repeatRows=1,
                hAlign='CENTER'
            )
            resumo_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 7),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('ALIGN', (0, 1), (0, -1), 'LEFT'),
                ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, soft]),
                ('LINEBELOW', (0, 0), (-1, 0), 0.7, accent),
                ('LINEBELOW', (0, 1), (-1, -1), 0.25, line),
                ('TOPPADDING', (0, 0), (-1, 0), 6),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
                ('TOPPADDING', (0, 1), (-1, -1), 7),
                ('BOTTOMPADDING', (0, 1), (-1, -1), 7),
                ('LEFTPADDING', (0, 0), (0, -1), 8),
                ('RIGHTPADDING', (0, 0), (0, -1), 8),
                ('LEFTPADDING', (1, 0), (-1, -1), 7),
                ('RIGHTPADDING', (1, 0), (-1, -1), 9)
            ]))
            elements.append(resumo_table)

        montar_tabela_resumo("Resumo Geral por Transportadora", resumo_transportadoras, "Transportadora")
        montar_tabela_resumo("Resumo Geral por Cliente", resumo_clientes, "Cliente")
        montar_tabela_resumo("Resumo Geral por Estado", resumo_estados, "Estado")

        doc.build(elements, onFirstPage=draw_page, onLaterPages=draw_page)
        buffer.seek(0)
        return send_file(buffer, mimetype='application/pdf', as_attachment=True, download_name=f'relatorio_fretes_{data_inicio}_{data_fim}.pdf')

    except Exception as e:
        return jsonify({'error': str(e)}), 400

relatorio_pdf = relatorio_pdf_limpo
app.view_functions['relatorio_pdf'] = relatorio_pdf_limpo

if __name__ == '__main__':
    print("=== Inicializando NexaFrete - Gestao de Transportes ===")
    print(f"Servidor rodando em: http://{get_local_ip()}:5000")
    print("\n=== CREDENCIAIS DE ACESSO ===")
    print("Usuário 1: admin / Senha: admin123")
    print("Usuário 2: usuario2 / Senha: senha123")
    print("Usuário 3: mateus / Senha: mateus1044")
    print("=============================\n")
    
    init_db()
    
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
