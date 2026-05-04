import os

DATABASE = os.environ.get('DATABASE', 'transporte.db')

CNPJ_FIXO = "10.598.826/0001-58"
CEP_FIXO = "88811-850"

SECRET_KEY = os.environ.get('SECRET_KEY', 'sua_chave_secreta_super_segura_aqui_2024')

ESTADOS = [
    ('AC', 'Acre'), ('AL', 'Alagoas'), ('AP', 'Amapá'), ('AM', 'Amazonas'),
    ('BA', 'Bahia'), ('CE', 'Ceará'), ('DF', 'Distrito Federal'), ('ES', 'Espírito Santo'),
    ('GO', 'Goiás'), ('MA', 'Maranhão'), ('MT', 'Mato Grosso'), ('MS', 'Mato Grosso do Sul'),
    ('MG', 'Minas Gerais'), ('PA', 'Pará'), ('PB', 'Paraíba'), ('PR', 'Paraná'),
    ('PE', 'Pernambuco'), ('PI', 'Piauí'), ('RJ', 'Rio de Janeiro'), ('RN', 'Rio Grande do Norte'),
    ('RS', 'Rio Grande do Sul'), ('RO', 'Rondônia'), ('RR', 'Roraima'), ('SC', 'Santa Catarina'),
    ('SP', 'São Paulo'), ('SE', 'Sergipe'), ('TO', 'Tocantins')
]

DEFAULT_USERS = [
    ('admin', 'admin123', 'Administrador'),
    ('usuario2', 'senha123', 'Usuário 2'),
    ('mateus', 'mateus1044', 'Mateus Guollo')
]
