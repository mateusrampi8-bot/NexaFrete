import sqlite3
import sys

DATABASE = 'transporte.db'

def listar_usuarios():
    """Lista todos os usuários cadastrados"""
    try:
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        usuarios = cursor.execute('''
            SELECT username, nome_completo, bloqueado
            FROM usuarios 
            ORDER BY username
        ''').fetchall()
        
        if len(usuarios) == 0:
            print("\n❌ Nenhum usuário cadastrado ainda!")
        else:
            print("\n" + "="*70)
            print("👥 USUÁRIOS DO SISTEMA")
            print("="*70)
            for user in usuarios:
                status = "🔴 BLOQUEADO" if user["bloqueado"] == 1 else "🟢 ATIVO"
                print(f"Usuário: {user['username']} | Nome: {user['nome_completo']} | Status: {status}")
            print("="*70)
        
        conn.close()
    except Exception as e:
        print(f"\n❌ Erro ao listar usuários: {e}")

def bloquear_usuario():
    """Bloqueia um usuário pelo username"""
    listar_usuarios()
    
    print("\n" + "="*70)
    print("⛔ BLOQUEAR USUÁRIO")
    print("="*70)
    
    try:
        username = input("\n👤 Digite o nome de usuário que deseja bloquear (ou ENTER para cancelar): ").strip()
        
        if username == "":
            print("❌ Operação cancelada!")
            return
        
        # Conectar ao banco
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Procurar usuário pelo NOME DE USUÁRIO
        usuario = cursor.execute(
            'SELECT username, nome_completo, bloqueado FROM usuarios WHERE username = ?',
            (username,)
        ).fetchone()
        
        if not usuario:
            print(f"\n❌ Usuário '{username}' não encontrado!")
            conn.close()
            return
        
        if usuario["bloqueado"] == 1:
            print(f"\n⚠️ O usuário '{username}' já está bloqueado!")
            conn.close()
            return
        
        print(f"\n👤 Usuário selecionado: {usuario['username']} ({usuario['nome_completo']})")
        
        confirma = input("❓ Tem certeza que deseja bloquear este usuário? (S/N): ").strip().upper()
        
        if confirma == 'S':
            cursor.execute(
                'UPDATE usuarios SET bloqueado = 1 WHERE username = ?',
                (username,)
            )
            conn.commit()
            print("\n" + "="*70)
            print(f"⛔ Usuário '{username}' bloqueado com sucesso!")
            print("="*70)
        else:
            print("\n❌ Operação cancelada!")
        
        conn.close()
        
    except Exception as e:
        print(f"\n❌ Erro ao bloquear usuário: {e}")

def menu_principal():
    """Menu principal do bloqueador"""
    while True:
        print("\n" + "="*70)
        print("🚫 SISTEMA DE BLOQUEIO DE USUÁRIOS - SANJU")
        print("="*70)
        print("\n📋 OPÇÕES:")
        print("   1️⃣  - Bloquear usuário por nome")
        print("   2️⃣  - Listar usuários")
        print("   0️⃣  - Sair")
        print("="*70)
        
        opcao = input("\n➡️  Digite sua opção: ").strip()
        
        if opcao == "1":
            bloquear_usuario()
        elif opcao == "2":
            listar_usuarios()
        elif opcao == "0":
            print("\n👋 Encerrando... Até logo!")
            sys.exit(0)
        else:
            print("\n❌ Opção inválida! Tente novamente.")
        
        input("\n⏸️  Pressione ENTER para continuar...")

if __name__ == "__main__":
    print("\n🔧 Verificando banco de dados...")
    
    try:
        conn = sqlite3.connect(DATABASE)
        conn.close()
        print("✅ Banco de dados encontrado!")
    except Exception:
        print(f"❌ ERRO: Não foi possível conectar ao banco de dados!")
        sys.exit(1)
    
    menu_principal()
