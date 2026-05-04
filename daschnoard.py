# criar_dashboard.py
import sqlite3
import os
from datetime import datetime, timedelta

DATABASE = 'transporte.db'

def verificar_schema():
    """Verificar o schema atual do banco de dados"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    print("=" * 60)
    print("VERIFICANDO SCHEMA DO BANCO DE DADOS")
    print("=" * 60)
    
    # Verificar tabelas existentes
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tabelas = cursor.fetchall()
    
    print(f"\nTabelas encontradas ({len(tabelas)}):")
    for tabela in tabelas:
        print(f"  - {tabela['name']}")
    
    # Verificar schema de cada tabela importante
    tabelas_importantes = ['clientes', 'transportadoras', 'cotacoes', 'propostas_frete']
    
    for tabela in tabelas_importantes:
        print(f"\nSchema da tabela '{tabela}':")
        try:
            cursor.execute(f"PRAGMA table_info({tabela})")
            colunas = cursor.fetchall()
            
            if colunas:
                for coluna in colunas:
                    print(f"  {coluna['name']}: {coluna['type']} {'(PK)' if coluna['pk'] else ''}")
            else:
                print(f"  Tabela não encontrada")
        except:
            print(f"  Erro ao verificar tabela")
    
    conn.close()
    return True

def criar_tabelas_dashboard():
    """Criar tabelas do dashboard de forma segura"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("\n" + "=" * 60)
    print("CRIANDO TABELAS DO DASHBOARD")
    print("=" * 60)
    
    # 1. Tabela de métricas principais
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS dashboard_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data_referencia DATE NOT NULL,
        total_cotacoes INTEGER DEFAULT 0,
        cotacoes_andamento INTEGER DEFAULT 0,
        cotacoes_finalizadas INTEGER DEFAULT 0,
        total_transportadoras INTEGER DEFAULT 0,
        total_clientes INTEGER DEFAULT 0,
        valor_total_nf DECIMAL(15,2) DEFAULT 0,
        volume_total DECIMAL(10,3) DEFAULT 0,
        valor_total_frete DECIMAL(15,2) DEFAULT 0,
        data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(data_referencia)
    )
    ''')
    print("✓ Tabela 'dashboard_metrics' criada")
    
    # 2. Tabela de estatísticas por estado
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS dashboard_estados (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data_referencia DATE NOT NULL,
        estado TEXT NOT NULL,
        total_cotacoes INTEGER DEFAULT 0,
        valor_mercadoria DECIMAL(15,2) DEFAULT 0,
        valor_frete DECIMAL(15,2) DEFAULT 0,
        volume DECIMAL(10,3) DEFAULT 0,
        data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(data_referencia, estado)
    )
    ''')
    print("✓ Tabela 'dashboard_estados' criada")
    
    # 3. Tabela de top transportadoras
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS dashboard_top_transportadoras (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data_referencia DATE NOT NULL,
        transportadora_id INTEGER,
        transportadora_nome TEXT NOT NULL,
        quantidade_fretes INTEGER DEFAULT 0,
        valor_total_frete DECIMAL(15,2) DEFAULT 0,
        volume_total DECIMAL(10,3) DEFAULT 0,
        valor_mercadoria DECIMAL(15,2) DEFAULT 0,
        posicao INTEGER DEFAULT 0,
        data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    print("✓ Tabela 'dashboard_top_transportadoras' criada")
    
    # 4. Tabela de atividades
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS dashboard_atividades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo TEXT NOT NULL,
        descricao TEXT NOT NULL,
        detalhes TEXT,
        usuario TEXT,
        data_ocorrencia TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        data_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    print("✓ Tabela 'dashboard_atividades' criada")
    
    # 5. Tabela de configurações
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS dashboard_config (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chave TEXT UNIQUE NOT NULL,
        valor TEXT,
        descricao TEXT,
        data_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    print("✓ Tabela 'dashboard_config' criada")
    
    # Inserir configurações padrão
    configs = [
        ('atualizacao_automatica', '1', 'Atualização automática do dashboard'),
        ('intervalo_atualizacao', '300', 'Intervalo em segundos para atualização'),
        ('dias_retencao', '365', 'Dias de retenção de dados históricos'),
        ('tema', 'light', 'Tema do dashboard (light/dark)')
    ]
    
    for chave, valor, descricao in configs:
        cursor.execute('''
        INSERT OR IGNORE INTO dashboard_config (chave, valor, descricao) 
        VALUES (?, ?, ?)
        ''', (chave, valor, descricao))
    
    print("✓ Configurações padrão inseridas")
    
    conn.commit()
    conn.close()
    
    return True

def popular_dados_iniciais():
    """Popular as tabelas do dashboard com dados iniciais"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    print("\n" + "=" * 60)
    print("POPULANDO DADOS INICIAIS")
    print("=" * 60)
    
    hoje = datetime.now().strftime('%Y-%m-%d')
    
    try:
        # 1. Popular dashboard_metrics
        print("1. Coletando métricas principais...")
        
        # Total de cotações
        cursor.execute("SELECT COUNT(*) as total FROM cotacoes")
        total_cotacoes = cursor.fetchone()['total'] or 0
        
        # Cotações em andamento
        cursor.execute("SELECT COUNT(*) as total FROM cotacoes WHERE status = 'Em andamento'")
        cotacoes_andamento = cursor.fetchone()['total'] or 0
        
        # Cotações finalizadas
        cursor.execute("SELECT COUNT(*) as total FROM cotacoes WHERE status = 'Finalizada'")
        cotacoes_finalizadas = cursor.fetchone()['total'] or 0
        
        # Total de transportadoras
        cursor.execute("SELECT COUNT(*) as total FROM transportadoras")
        total_transportadoras = cursor.fetchone()['total'] or 0
        
        # Total de clientes
        cursor.execute("SELECT COUNT(*) as total FROM clientes")
        total_clientes = cursor.fetchone()['total'] or 0
        
        # Valor total NF (apenas finalizadas)
        cursor.execute("SELECT COALESCE(SUM(valor_nota_fiscal), 0) as total FROM cotacoes WHERE status = 'Finalizada'")
        valor_total_nf = cursor.fetchone()['total'] or 0
        
        # Volume total
        cursor.execute("SELECT COALESCE(SUM(volume), 0) as total FROM cotacoes")
        volume_total = cursor.fetchone()['total'] or 0
        
        # Valor total frete
        cursor.execute('''
        SELECT COALESCE(SUM(pf.valor_final), 0) as total 
        FROM propostas_frete pf 
        JOIN cotacoes c ON pf.cotacao_id = c.id 
        WHERE c.status = 'Finalizada'
        ''')
        valor_total_frete = cursor.fetchone()['total'] or 0
        
        # Inserir métricas
        cursor.execute('''
        INSERT OR REPLACE INTO dashboard_metrics (
            data_referencia, total_cotacoes, cotacoes_andamento, 
            cotacoes_finalizadas, total_transportadoras, total_clientes,
            valor_total_nf, volume_total, valor_total_frete
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (hoje, total_cotacoes, cotacoes_andamento, cotacoes_finalizadas,
              total_transportadoras, total_clientes, valor_total_nf,
              volume_total, valor_total_frete))
        
        print(f"   ✓ Inseridas métricas para {hoje}")
        
        # 2. Popular dashboard_estados
        print("2. Coletando dados por estado...")
        
        cursor.execute('''
        SELECT 
            c.estado,
            COUNT(ct.id) as total,
            COALESCE(SUM(ct.valor_nota_fiscal), 0) as valor_nf,
            COALESCE(SUM(pf.valor_final), 0) as valor_frete,
            COALESCE(SUM(ct.volume), 0) as volume
        FROM cotacoes ct
        JOIN clientes c ON ct.cliente_id = c.id
        LEFT JOIN propostas_frete pf ON ct.proposta_aceita_id = pf.id
        WHERE ct.status = 'Finalizada'
        GROUP BY c.estado
        ''')
        
        estados = cursor.fetchall()
        
        for estado in estados:
            cursor.execute('''
            INSERT OR REPLACE INTO dashboard_estados (
                data_referencia, estado, total_cotacoes, 
                valor_mercadoria, valor_frete, volume
            ) VALUES (?, ?, ?, ?, ?, ?)
            ''', (hoje, estado['estado'], estado['total'],
                  estado['valor_nf'], estado['valor_frete'], estado['volume']))
        
        print(f"   ✓ Inseridos dados de {len(estados)} estados")
        
        # 3. Popular dashboard_top_transportadoras
        print("3. Coletando top transportadoras...")
        
        cursor.execute('''
        SELECT 
            t.id,
            t.nome,
            COUNT(pf.id) as qtd_fretes,
            COALESCE(SUM(pf.valor_final), 0) as valor_frete,
            COALESCE(SUM(c.volume), 0) as volume,
            COALESCE(SUM(c.valor_nota_fiscal), 0) as valor_nf
        FROM transportadoras t
        LEFT JOIN propostas_frete pf ON t.id = pf.transportadora_id
        LEFT JOIN cotacoes c ON pf.cotacao_id = c.id AND c.status = 'Finalizada'
        GROUP BY t.id, t.nome
        ORDER BY qtd_fretes DESC
        LIMIT 10
        ''')
        
        transportadoras = cursor.fetchall()
        
        for i, transp in enumerate(transportadoras, 1):
            cursor.execute('''
            INSERT OR REPLACE INTO dashboard_top_transportadoras (
                data_referencia, transportadora_id, transportadora_nome,
                quantidade_fretes, valor_total_frete, volume_total,
                valor_mercadoria, posicao
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (hoje, transp['id'], transp['nome'], transp['qtd_fretes'],
                  transp['valor_frete'], transp['volume'], transp['valor_nf'], i))
        
        print(f"   ✓ Inseridas {len(transportadoras)} transportadoras no ranking")
        
        # 4. Popular dashboard_atividades
        print("4. Coletando atividades recentes...")
        
        # Últimas 20 cotações
        cursor.execute('''
        SELECT 
            numero_cotacao,
            data_criacao,
            usuario_criacao
        FROM cotacoes
        ORDER BY data_criacao DESC
        LIMIT 20
        ''')
        
        cotacoes = cursor.fetchall()
        
        for cotacao in cotacoes:
            cursor.execute('''
            INSERT OR IGNORE INTO dashboard_atividades (
                tipo, descricao, detalhes, usuario, data_ocorrencia
            ) VALUES (?, ?, ?, ?, ?)
            ''', ('cotacao', 'Nova cotação criada', 
                  cotacao['numero_cotacao'], cotacao['usuario_criacao'],
                  cotacao['data_criacao']))
        
        # Últimas 20 propostas
        cursor.execute('''
        SELECT 
            pf.id,
            c.numero_cotacao,
            c.usuario_criacao,
            c.data_criacao
        FROM propostas_frete pf
        JOIN cotacoes c ON pf.cotacao_id = c.id
        ORDER BY c.data_criacao DESC
        LIMIT 20
        ''')
        
        propostas = cursor.fetchall()
        
        for proposta in propostas:
            cursor.execute('''
            INSERT OR IGNORE INTO dashboard_atividades (
                tipo, descricao, detalhes, usuario, data_ocorrencia
            ) VALUES (?, ?, ?, ?, ?)
            ''', ('proposta', 'Proposta enviada', 
                  proposta['numero_cotacao'], proposta['usuario_criacao'],
                  proposta['data_criacao']))
        
        print(f"   ✓ Inseridas {len(cotacoes) + len(propostas)} atividades")
        
        conn.commit()
        print("\n✅ Dados populados com sucesso!")
        
    except Exception as e:
        print(f"\n❌ Erro ao popular dados: {e}")
        conn.rollback()
    
    finally:
        conn.close()

def criar_views():
    """Criar views para facilitar consultas"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("\n" + "=" * 60)
    print("CRIANDO VIEWS")
    print("=" * 60)
    
    # View para dashboard principal
    cursor.execute('''
    CREATE VIEW IF NOT EXISTS vw_dashboard_principal AS
    SELECT 
        dm.data_referencia,
        dm.total_cotacoes,
        dm.cotacoes_andamento,
        dm.cotacoes_finalizadas,
        dm.total_transportadoras,
        dm.total_clientes,
        dm.valor_total_nf,
        dm.volume_total,
        dm.valor_total_frete,
        CASE 
            WHEN dm.total_cotacoes > 0 THEN 
                ROUND((dm.cotacoes_finalizadas * 100.0 / dm.total_cotacoes), 2)
            ELSE 0 
        END as taxa_conversao_percentual,
        CASE 
            WHEN dm.valor_total_nf > 0 THEN 
                ROUND((dm.valor_total_frete * 100.0 / dm.valor_total_nf), 2)
            ELSE 0 
        END as percentual_frete_nf
    FROM dashboard_metrics dm
    ORDER BY dm.data_referencia DESC
    ''')
    print("✓ View 'vw_dashboard_principal' criada")
    
    # View para distribuição por estado
    cursor.execute('''
    CREATE VIEW IF NOT EXISTS vw_dashboard_estados AS
    SELECT 
        de.data_referencia,
        de.estado,
        de.total_cotacoes,
        de.valor_mercadoria,
        de.valor_frete,
        de.volume,
        ROUND((de.valor_frete * 100.0 / NULLIF(SUM(de.valor_frete) OVER (PARTITION BY de.data_referencia), 0)), 2) as percentual_total
    FROM dashboard_estados de
    ORDER BY de.data_referencia DESC, de.total_cotacoes DESC
    ''')
    print("✓ View 'vw_dashboard_estados' criada")
    
    # View para top transportadoras
    cursor.execute('''
    CREATE VIEW IF NOT EXISTS vw_dashboard_top_transportadoras AS
    SELECT 
        dtt.data_referencia,
        dtt.transportadora_nome,
        dtt.quantidade_fretes,
        dtt.valor_total_frete,
        dtt.volume_total,
        dtt.valor_mercadoria,
        dtt.posicao
    FROM dashboard_top_transportadoras dtt
    ORDER BY dtt.data_referencia DESC, dtt.posicao
    ''')
    print("✓ View 'vw_dashboard_top_transportadoras' criada")
    
    # View para atividades recentes
    cursor.execute('''
    CREATE VIEW IF NOT EXISTS vw_dashboard_atividades_recentes AS
    SELECT 
        da.*,
        CASE 
            WHEN datetime(da.data_ocorrencia) > datetime('now', '-1 hour') THEN 'Agora'
            WHEN datetime(da.data_ocorrencia) > datetime('now', '-1 day') THEN 'Hoje'
            WHEN datetime(da.data_ocorrencia) > datetime('now', '-2 days') THEN 'Ontem'
            ELSE strftime('%d/%m', da.data_ocorrencia)
        END as tempo_relativo
    FROM dashboard_atividades da
    ORDER BY da.data_ocorrencia DESC
    LIMIT 100
    ''')
    print("✓ View 'vw_dashboard_atividades_recentes' criada")
    
    conn.commit()
    conn.close()
    
    return True

def criar_triggers():
    """Criar triggers para atualização automática"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("\n" + "=" * 60)
    print("CRIANDO TRIGGERS")
    print("=" * 60)
    
    # Trigger para nova cotação
    cursor.execute('''
    CREATE TRIGGER IF NOT EXISTS trg_dashboard_cotacao_insert 
    AFTER INSERT ON cotacoes
    BEGIN
        -- Inserir atividade
        INSERT INTO dashboard_atividades (tipo, descricao, detalhes, usuario, data_ocorrencia)
        VALUES ('cotacao', 'Nova cotação criada', NEW.numero_cotacao, NEW.usuario_criacao, NEW.data_criacao);
        
        -- Verificar se já existe métrica para hoje
        INSERT OR IGNORE INTO dashboard_metrics (data_referencia) VALUES (DATE(NEW.data_criacao));
        
        -- Atualizar métricas do dia
        UPDATE dashboard_metrics 
        SET 
            total_cotacoes = total_cotacoes + 1,
            cotacoes_andamento = cotacoes_andamento + 1
        WHERE data_referencia = DATE(NEW.data_criacao);
    END;
    ''')
    print("✓ Trigger 'trg_dashboard_cotacao_insert' criada")
    
    # Trigger para cotação finalizada
    cursor.execute('''
    CREATE TRIGGER IF NOT EXISTS trg_dashboard_cotacao_finalizada 
    AFTER UPDATE OF status ON cotacoes
    WHEN NEW.status = 'Finalizada' AND OLD.status != 'Finalizada'
    BEGIN
        -- Inserir atividade
        INSERT INTO dashboard_atividades (tipo, descricao, detalhes, usuario, data_ocorrencia)
        VALUES ('cotacao', 'Cotação finalizada', NEW.numero_cotacao, NEW.usuario_criacao, NEW.data_finalizacao);
        
        -- Verificar se já existe métrica para hoje
        INSERT OR IGNORE INTO dashboard_metrics (data_referencia) VALUES (DATE(NEW.data_finalizacao));
        
        -- Atualizar métricas do dia
        UPDATE dashboard_metrics 
        SET 
            cotacoes_andamento = cotacoes_andamento - 1,
            cotacoes_finalizadas = cotacoes_finalizadas + 1,
            valor_total_nf = COALESCE(valor_total_nf, 0) + COALESCE(NEW.valor_nota_fiscal, 0),
            volume_total = COALESCE(volume_total, 0) + COALESCE(NEW.volume, 0)
        WHERE data_referencia = DATE(NEW.data_finalizacao);
    END;
    ''')
    print("✓ Trigger 'trg_dashboard_cotacao_finalizada' criada")
    
    # Trigger para nova proposta
    cursor.execute('''
    CREATE TRIGGER IF NOT EXISTS trg_dashboard_proposta_insert 
    AFTER INSERT ON propostas_frete
    BEGIN
        -- Inserir atividade
        INSERT INTO dashboard_atividades (tipo, descricao, detalhes, usuario, data_ocorrencia)
        SELECT 
            'proposta',
            'Nova proposta enviada',
            c.numero_cotacao,
            c.usuario_criacao,
            c.data_criacao
        FROM cotacoes c
        WHERE c.id = NEW.cotacao_id;
    END;
    ''')
    print("✓ Trigger 'trg_dashboard_proposta_insert' criada")
    
    conn.commit()
    conn.close()
    
    return True

def verificar_resultado():
    """Verificar se as tabelas foram criadas e mostrar dados"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    print("\n" + "=" * 60)
    print("VERIFICANDO RESULTADO")
    print("=" * 60)
    
    # Verificar tabelas criadas
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'dashboard_%'")
    tabelas_dashboard = cursor.fetchall()
    
    print(f"\nTabelas do dashboard criadas ({len(tabelas_dashboard)}):")
    for tabela in tabelas_dashboard:
        print(f"  ✓ {tabela['name']}")
    
    # Verificar views criadas
    cursor.execute("SELECT name FROM sqlite_master WHERE type='view' AND name LIKE 'vw_dashboard_%'")
    views_dashboard = cursor.fetchall()
    
    print(f"\nViews do dashboard criadas ({len(views_dashboard)}):")
    for view in views_dashboard:
        print(f"  ✓ {view['name']}")
    
    # Mostrar dados de exemplo
    print("\n" + "-" * 60)
    print("DADOS DE EXEMPLO")
    print("-" * 60)
    
    # Métricas principais
    print("\n1. Métricas principais:")
    cursor.execute("SELECT * FROM vw_dashboard_principal LIMIT 1")
    metricas = cursor.fetchone()
    
    if metricas:
        print(f"   Data: {metricas['data_referencia']}")
        print(f"   Total cotações: {metricas['total_cotacoes']}")
        print(f"   Em andamento: {metricas['cotacoes_andamento']}")
        print(f"   Finalizadas: {metricas['cotacoes_finalizadas']}")
        print(f"   Taxa conversão: {metricas['taxa_conversao_percentual']}%")
        print(f"   Valor total NF: R$ {metricas['valor_total_nf']:,.2f}")
        print(f"   Valor total frete: R$ {metricas['valor_total_frete']:,.2f}")
    else:
        print("   Nenhum dado encontrado")
    
    # Top transportadoras
    print("\n2. Top transportadoras:")
    cursor.execute("SELECT * FROM vw_dashboard_top_transportadoras LIMIT 3")
    top_transp = cursor.fetchall()
    
    for i, transp in enumerate(top_transp, 1):
        print(f"   {i}. {transp['transportadora_nome']}: {transp['quantidade_fretes']} fretes")
    
    # Atividades recentes
    print("\n3. Atividades recentes:")
    cursor.execute("SELECT descricao, detalhes, tempo_relativo FROM vw_dashboard_atividades_recentes LIMIT 3")
    atividades = cursor.fetchall()
    
    for atividade in atividades:
        print(f"   • {atividade['descricao']}: {atividade['detalhes']} ({atividade['tempo_relativo']})")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("✅ DASHBOARD CRIADO COM SUCESSO!")
    print("=" * 60)
    print("\nPara visualizar os dados, use as seguintes consultas:")
    print("\n  SELECT * FROM vw_dashboard_principal;")
    print("  SELECT * FROM vw_dashboard_estados;")
    print("  SELECT * FROM vw_dashboard_top_transportadoras;")
    print("  SELECT * FROM vw_dashboard_atividades_recentes LIMIT 10;")
    
    return True

def main():
    """Função principal"""
    print("🚀 INICIANDO CRIAÇÃO DO DASHBOARD")
    print("=" * 60)
    
    # Verificar se o banco de dados existe
    if not os.path.exists(DATABASE):
        print(f"❌ Erro: Banco de dados '{DATABASE}' não encontrado!")
        return False
    
    try:
        # Passo 1: Verificar schema
        verificar_schema()
        
        # Passo 2: Criar tabelas
        criar_tabelas_dashboard()
        
        # Passo 3: Popular dados iniciais
        popular_dados_iniciais()
        
        # Passo 4: Criar views
        criar_views()
        
        # Passo 5: Criar triggers
        criar_triggers()
        
        # Passo 6: Verificar resultado
        verificar_resultado()
        
        return True
        
    except Exception as e:
        print(f"\n❌ Erro durante a execução: {e}")
        return False

if __name__ == "__main__":
    success = main()
    
    if success:
        print("\n🎉 Processo concluído com sucesso!")
    else:
        print("\n💥 Ocorreu um erro durante o processo.")
    
    input("\nPressione Enter para sair...")