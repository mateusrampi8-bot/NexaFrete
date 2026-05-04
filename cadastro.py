import sqlite3
import hashlib
import sys

DATABASE = 'transporte.db'

def hash_password(password):
    """Cria um hash SHA256 da senha"""
    return hashlib.sha256(password.encode()).hexdigest()

def listar_usuarios():
    """Lista todos os usuários cadastrados"""
    try:
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        usuarios = cursor.execute('''
            SELECT id, username, nome_completo, data_criacao 
            FROM usuarios 
            ORDER BY id
        ''').fetchall()
        
        if len(usuarios) == 0:
            print("\n❌ Nenhum usuário cadastrado ainda!")
        else:
            print("\n" + "="*70)
            print("👥 USUÁRIOS CADASTRADOS NO SISTEMA")
            print("="*70)
            for user in usuarios:
                print(f"ID: {user['id']} | Usuário: {user['username']} | Nome: {user['nome_completo']}")
            print("="*70)
        
        conn.close()
    except Exception as e:
        print(f"\n❌ Erro ao listar usuários: {e}")

def cadastrar_usuario():
    """Cadastra um novo usuário no sistema"""
    print("\n" + "="*70)
    print("➕ CADASTRO DE NOVO USUÁRIO")
    print("="*70)
    
    try:
        # Solicitar dados
        username = input("\n👤 Digite o nome de usuário (login): ").strip()
        if not username:
            print("❌ Nome de usuário não pode ser vazio!")
            return
        
        senha = input("🔒 Digite a senha: ").strip()
        if not senha:
            print("❌ Senha não pode ser vazia!")
            return
        
        nome_completo = input("📝 Digite o nome completo: ").strip()
        if not nome_completo:
            print("❌ Nome completo não pode ser vazio!")
            return
        
        # Conectar ao banco
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Verificar se usuário já existe
        existe = cursor.execute(
            'SELECT id FROM usuarios WHERE username = ?', 
            (username,)
        ).fetchone()
        
        if existe:
            print(f"\n❌ ERRO: O usuário '{username}' já existe no sistema!")
            conn.close()
            return
        
        # Inserir novo usuário
        cursor.execute('''
            INSERT INTO usuarios (username, password, nome_completo)
            VALUES (?, ?, ?)
        ''', (username, hash_password(senha), nome_completo))
        
        conn.commit()
        conn.close()
        
        print("\n" + "="*70)
        print("✅ USUÁRIO CADASTRADO COM SUCESSO!")
        print("="*70)
        print(f"👤 Usuário: {username}")
        print(f"🔒 Senha: {senha}")
        print(f"📝 Nome: {nome_completo}")
        print("="*70)
        print("\n💡 Use estas credenciais para fazer login no sistema!")
        
    except sqlite3.IntegrityError:
        print(f"\n❌ ERRO: O usuário '{username}' já existe no sistema!")
    except Exception as e:
        print(f"\n❌ Erro ao cadastrar usuário: {e}")

def excluir_usuario():
    """Exclui um usuário do sistema"""
    listar_usuarios()
    
    print("\n" + "="*70)
    print("🗑️  EXCLUIR USUÁRIO")
    print("="*70)
    
    try:
        user_id = input("\n🔢 Digite o ID do usuário que deseja excluir (ou 0 para cancelar): ").strip()
        
        if user_id == "0":
            print("❌ Operação cancelada!")
            return
        
        user_id = int(user_id)
        
        # Conectar ao banco
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Buscar usuário
        usuario = cursor.execute(
            'SELECT username, nome_completo FROM usuarios WHERE id = ?',
            (user_id,)
        ).fetchone()
        
        if not usuario:
            print(f"\n❌ Usuário com ID {user_id} não encontrado!")
            conn.close()
            return
        
        # Confirmar exclusão
        print(f"\n⚠️  Você está prestes a excluir:")
        print(f"   Usuário: {usuario['username']}")
        print(f"   Nome: {usuario['nome_completo']}")
        
        confirma = input("\n❓ Tem certeza? (S/N): ").strip().upper()
        
        if confirma == 'S':
            cursor.execute('DELETE FROM usuarios WHERE id = ?', (user_id,))
            conn.commit()
            print(f"\n✅ Usuário excluído com sucesso!")
        else:
            print("\n❌ Operação cancelada!")
        
        conn.close()
        
    except ValueError:
        print("\n❌ ID inválido! Digite apenas números.")
    except Exception as e:
        print(f"\n❌ Erro ao excluir usuário: {e}")

def alterar_senha():
    """Altera a senha de um usuário"""
    listar_usuarios()
    
    print("\n" + "="*70)
    print("🔑 ALTERAR SENHA DE USUÁRIO")
    print("="*70)
    
    try:
        user_id = input("\n🔢 Digite o ID do usuário que deseja alterar a senha (ou 0 para cancelar): ").strip()
        
        if user_id == "0":
            print("❌ Operação cancelada!")
            return
        
        user_id = int(user_id)
        
        # Conectar ao banco
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Buscar usuário
        usuario = cursor.execute(
            'SELECT username, nome_completo FROM usuarios WHERE id = ?',
            (user_id,)
        ).fetchone()
        
        if not usuario:
            print(f"\n❌ Usuário com ID {user_id} não encontrado!")
            conn.close()
            return
        
        print(f"\n👤 Usuário selecionado: {usuario['username']} ({usuario['nome_completo']})")
        
        nova_senha = input("🔒 Digite a nova senha: ").strip()
        if not nova_senha:
            print("❌ Senha não pode ser vazia!")
            conn.close()
            return
        
        # Atualizar senha
        cursor.execute(
            'UPDATE usuarios SET password = ? WHERE id = ?',
            (hash_password(nova_senha), user_id)
        )
        conn.commit()
        conn.close()
        
        print("\n" + "="*70)
        print("✅ SENHA ALTERADA COM SUCESSO!")
        print("="*70)
        print(f"👤 Usuário: {usuario['username']}")
        print(f"🔒 Nova senha: {nova_senha}")
        print("="*70)
        
    except ValueError:
        print("\n❌ ID inválido! Digite apenas números.")
    except Exception as e:
        print(f"\n❌ Erro ao alterar senha: {e}")

def menu_principal():
    """Menu principal do sistema de cadastro"""
    while True:
        print("\n" + "="*70)
        print("🚀 SISTEMA DE CADASTRO DE USUÁRIOS - SANJU")
        print("="*70)
        print("\n📋 OPÇÕES:")
        print("   1️⃣  - Cadastrar novo usuário")
        print("   2️⃣  - Listar usuários cadastrados")
        print("   3️⃣  - Alterar senha de usuário")
        print("   4️⃣  - Excluir usuário")
        print("   0️⃣  - Sair")
        print("="*70)
        
        opcao = input("\n➡️  Digite sua opção: ").strip()
        
        if opcao == "1":
            cadastrar_usuario()
        elif opcao == "2":
            listar_usuarios()
        elif opcao == "3":
            alterar_senha()
        elif opcao == "4":
            excluir_usuario()
        elif opcao == "0":
            print("\n👋 Encerrando sistema de cadastro... Até logo!")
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
    except Exception as e:
        print(f"❌ ERRO: Não foi possível conectar ao banco de dados!")
        print(f"   Certifique-se de que o arquivo '{DATABASE}' existe.")
        print(f"   Execute o sistema principal primeiro para criar o banco.")
        sys.exit(1)
    
    menu_principal()