"""
Base de Dados - Modelos e Gestão
Suporta multi-tenant (múltiplas empresas)
"""
import sqlite3
import hashlib
import os
DB_MULTI_PATH = os.getenv("DB_MULTI_PATH", "geocoding_multi.db")
DB_GEO_PATH = os.getenv("DB_GEO_PATH", "geocoding.db")


from datetime import datetime
from contextlib import contextmanager

DB_FILE = DB_MULTI_PATH


def get_db_connection():
    db_dir = os.path.dirname(os.path.abspath(DB_FILE))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    """Criar conexão com a base de dados"""
    conn = sqlite3.connect(DB_FILE, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


@contextmanager
def get_db():
    """Context manager para base de dados"""
    conn = get_db_connection()
    try:
        yield conn
    finally:
        conn.close()


def get_geo_db_connection(db_path: str = None):
    """Criar conexão centralizada com a base de dados de georreferenciação (geocoding.db)."""
    path = db_path or DB_GEO_PATH
    if not os.path.isabs(path) and not os.path.exists(path):
        root_candidate = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
        if os.path.exists(root_candidate):
            path = root_candidate
        elif os.path.exists("/app/data/geocoding.db"):
            path = "/app/data/geocoding.db"
    conn = sqlite3.connect(path, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


@contextmanager
def get_geo_db(db_path: str = None):
    """Context manager para base de dados de georreferenciação."""
    conn = get_geo_db_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


def init_database():
    """Inicializar schema da base de dados e aplicar auto-migrações seguras."""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Tabela de Empresas
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS empresas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                plano TEXT DEFAULT 'starter',
                limite_entregas INTEGER DEFAULT 100,
                limite_utilizadores INTEGER DEFAULT 1,
                api_key_google TEXT,
                data_validade TEXT DEFAULT '2099-12-31',
                programas TEXT DEFAULT 'site,app',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        """)
        
        # Tabela de Utilizadores
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS utilizadores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa_id INTEGER NOT NULL,
                nome TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                is_admin BOOLEAN DEFAULT 0,
                is_superadmin BOOLEAN DEFAULT 0,
                data_validade TEXT DEFAULT '2099-12-31',
                programas TEXT DEFAULT 'site,app',
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (empresa_id) REFERENCES empresas (id)
            )
        """)
        
        # Tabela de Projetos
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projetos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa_id INTEGER NOT NULL,
                nome TEXT NOT NULL,
                descricao TEXT,
                data_distribuicao TEXT,
                status TEXT DEFAULT 'draft',
                is_active BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (empresa_id) REFERENCES empresas (id)
            )
        """)
        
        # Tabela de Consumos Google
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS consumos_google (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa_id INTEGER,
                projeto_id INTEGER,
                servico TEXT DEFAULT 'routes_traffic',
                num_pedidos INTEGER DEFAULT 1,
                custo_estimado REAL DEFAULT 0.01,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (empresa_id) REFERENCES empresas (id),
                FOREIGN KEY (projeto_id) REFERENCES projetos (id)
            )
        """)

        # Tabela de Geocoding Cache
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS geocoding_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                morada_normalizada TEXT UNIQUE NOT NULL,
                morada_original TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                fonte TEXT DEFAULT 'cache',
                confidence REAL DEFAULT 1.0,
                dados_extra TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

                # Tabela de Entregas
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS entregas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                projeto_id INTEGER NOT NULL,
                codigo_cliente TEXT,
                nome_cliente TEXT DEFAULT '',
                morada TEXT NOT NULL,
                codigo_postal TEXT,
                _concelho TEXT,
                peso_kg REAL DEFAULT 50.0,
                volume_m3 REAL DEFAULT 0.1,
                prioridade INTEGER DEFAULT 2,
                janela_inicio TEXT DEFAULT '08:00',
                janela_fim TEXT DEFAULT '18:00',
                tempo_descarga_min INTEGER DEFAULT 10,
                valor_cobrar REAL DEFAULT 0.0,
                observacoes TEXT DEFAULT '',
                telefone TEXT DEFAULT '',
                vendedor TEXT DEFAULT '',
                armazem TEXT DEFAULT 'Armazém Principal',
                latitude REAL DEFAULT 0.0,
                longitude REAL DEFAULT 0.0,
                nivel_qualidade INTEGER DEFAULT 99,
                fonte_match TEXT DEFAULT 'PENDENTE',
                morada_encontrada TEXT DEFAULT '',
                rota TEXT DEFAULT '',
                ordem INTEGER DEFAULT 0,
                ordem_paragem INTEGER DEFAULT 0,
                regras TEXT DEFAULT '',
                tipo_operacao TEXT DEFAULT 'D',
                par_id TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (projeto_id) REFERENCES projetos (id)
            )
        """)

        # Tabela de Frota
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS frota (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                projeto_id INTEGER NOT NULL,
                veiculo TEXT,
                capacidade_kg REAL DEFAULT 1000.0,
                capacidade_volume REAL DEFAULT 10.0,
                custo_km REAL DEFAULT 0.5,
                velocidade_media REAL DEFAULT 40.0,
                horario_inicio TEXT DEFAULT '08:00',
                horario_fim TEXT DEFAULT '18:00',
                armazem TEXT DEFAULT '',
                regras TEXT DEFAULT '',
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (projeto_id) REFERENCES projetos (id)
            )
        """)

        # Tabela de Rotas
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rotas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                projeto_id INTEGER NOT NULL,
                veiculo TEXT,
                ordem INTEGER DEFAULT 0,
                entrega_id INTEGER,
                distancia_km REAL DEFAULT 0.0,
                tempo_minutos REAL DEFAULT 0.0,
                custo_estimado REAL DEFAULT 0.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (projeto_id) REFERENCES projetos (id)
            )
        """)

        # Tabela de Snapshots
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                projeto_id INTEGER NOT NULL,
                utilizador_id INTEGER,
                fase_atual INTEGER DEFAULT 1,
                nome_snapshot TEXT,
                payload_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (projeto_id) REFERENCES projetos (id)
            )
        """)

        # Tabela de Logs de Uso
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa_id INTEGER,
                acao TEXT,
                detalhes TEXT,
                ip_address TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (empresa_id) REFERENCES empresas (id)
            )
        """)

        # Tabela de Metricas do Projeto
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS metricas_projeto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                projeto_id INTEGER NOT NULL,
                data DATE DEFAULT CURRENT_DATE,
                total_entregas INTEGER DEFAULT 0,
                entregas_sucesso INTEGER DEFAULT 0,
                entregas_falha INTEGER DEFAULT 0,
                distancia_total_km REAL DEFAULT 0.0,
                custo_total REAL DEFAULT 0.0,
                tempo_total_minutos REAL DEFAULT 0.0,
                FOREIGN KEY (projeto_id) REFERENCES projetos (id)
            )
        """)

        # Tabela de Configurações
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT,
                description TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Tabela de Matriz Histórica e Preditiva de Trânsito 24h (Low-Cost)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS predictive_traffic_matrix (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                origem_cp4 TEXT NOT NULL,
                destino_cp4 TEXT NOT NULL,
                dia_semana INTEGER NOT NULL, -- 0=Segunda ... 6=Domingo
                faixa_horaria INTEGER NOT NULL, -- 0 a 23 (hora do dia)
                velocidade_kmh REAL NOT NULL,
                amostras INTEGER DEFAULT 1,
                tempo_medio_segundos INTEGER,
                distancia_media_km REAL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(origem_cp4, destino_cp4, dia_semana, faixa_horaria)
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_traffic_cp_time 
            ON predictive_traffic_matrix (origem_cp4, destino_cp4, dia_semana, faixa_horaria)
        """)
        
        # Auto-Migrações para bases de dados SQLite já existentes no VPS/Produção
        def add_column_if_missing(table, col, col_type):
            try:
                cursor.execute(f"PRAGMA table_info({table})")
                cols = [info[1] for info in cursor.fetchall()]
                if col not in cols:
                    cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
            except Exception:
                pass

        add_column_if_missing("empresas", "data_validade", "TEXT DEFAULT '2099-12-31'")
        add_column_if_missing("empresas", "programas", "TEXT DEFAULT 'site,app'")
        add_column_if_missing("empresas", "driver_password", "TEXT DEFAULT ''")
        add_column_if_missing("projetos", "is_active", "BOOLEAN DEFAULT 0")
        add_column_if_missing("projetos", "status", "TEXT DEFAULT 'draft'")
        add_column_if_missing("projetos", "data_distribuicao", "TEXT")
        add_column_if_missing("projetos", "archived_at", "TIMESTAMP")
        add_column_if_missing("projetos", "archive_file_path", "TEXT")
        add_column_if_missing("empresas", "api_key_google", "TEXT DEFAULT ''")
        
        add_column_if_missing("utilizadores", "is_superadmin", "BOOLEAN DEFAULT 0")
        add_column_if_missing("utilizadores", "data_validade", "TEXT DEFAULT '2099-12-31'")
        add_column_if_missing("utilizadores", "programas", "TEXT DEFAULT 'site,app'")
        add_column_if_missing("utilizadores", "driver_password", "TEXT DEFAULT ''")
        try:
            cursor.execute("PRAGMA table_info(utilizadores)")
            u_cols = [c[1] for c in cursor.fetchall()]
            if "password_plain" in u_cols:
                try:
                    cursor.execute("ALTER TABLE utilizadores DROP COLUMN password_plain")
                except Exception:
                    cursor.execute("UPDATE utilizadores SET password_plain = NULL WHERE password_plain IS NOT NULL")
        except Exception:
            pass
        
        add_column_if_missing("frota", "capacidade_volume", "REAL DEFAULT 10.0")
        add_column_if_missing("frota", "armazem", "TEXT DEFAULT ''")
        add_column_if_missing("frota", "regras", "TEXT DEFAULT ''")
        add_column_if_missing("frota", "max_entregas", "INTEGER DEFAULT 30")
        add_column_if_missing("frota", "motorista_nome", "TEXT DEFAULT ''")
        add_column_if_missing("frota", "motorista_telemovel", "TEXT DEFAULT ''")
        add_column_if_missing("frota", "is_active", "BOOLEAN DEFAULT 1")
        add_column_if_missing("frota", "segunda_volta", "TEXT DEFAULT 'Não'")
        
        add_column_if_missing("entregas", "armazem", "TEXT DEFAULT 'Armazém Principal'")
        add_column_if_missing("entregas", "nome_cliente", "TEXT DEFAULT ''")
        add_column_if_missing("entregas", "telefone", "TEXT DEFAULT ''")
        add_column_if_missing("entregas", "observacoes", "TEXT DEFAULT ''")
        add_column_if_missing("entregas", "vendedor", "TEXT DEFAULT ''")
        add_column_if_missing("entregas", "volume_m3", "REAL DEFAULT 0.1")
        add_column_if_missing("entregas", "rota", "TEXT DEFAULT ''")
        add_column_if_missing("entregas", "ordem", "INTEGER DEFAULT 0")
        add_column_if_missing("entregas", "ordem_paragem", "INTEGER DEFAULT 0")
        add_column_if_missing("entregas", "regras", "TEXT DEFAULT ''")
        
        # Garantir privilégios SuperAdmin ao Paulo Batista se existir
                # Garantir empresa e conta SuperAdmin principal ativa
        cursor.execute("SELECT id FROM empresas WHERE id = 1")
        if not cursor.fetchone():
            cursor.execute("INSERT OR IGNORE INTO empresas (id, nome, email, data_validade, programas, is_active) VALUES (1, 'Administracao', 'pauloalexbatista@gmail.com', '2099-12-31', 'site,app', 1)")

        cursor.execute("SELECT id FROM utilizadores WHERE email = 'pauloalexbatista@gmail.com'")
        u_p = cursor.fetchone()
        if not u_p:
            cursor.execute("""
                INSERT INTO utilizadores (empresa_id, nome, email, password_hash, is_admin, is_superadmin, is_active, data_validade, programas)
                VALUES (1, 'Paulo Batista', 'pauloalexbatista@gmail.com', '$2b$12$kMRcnb7b/nDt.INV/HPHjON8rrwzvspP05t0CRzTktS.AhC/DMSGm', 1, 1, 1, '2099-12-31', 'site,app')
            """)
        else:
            cursor.execute("""
                UPDATE utilizadores 
                SET is_superadmin = 1, is_admin = 1, is_active = 1, data_validade = '2099-12-31', programas = 'site,app'
                WHERE email = 'pauloalexbatista@gmail.com'
            """)

        cursor.execute("""
            UPDATE utilizadores 
            SET is_superadmin = 1, is_admin = 1, is_active = 1, data_validade = '2099-12-31', programas = 'site,app'
            WHERE email = 'paulo.batista@ttm.pt'
        """)

        cursor.execute("UPDATE utilizadores SET is_superadmin = 0 WHERE email NOT IN ('pauloalexbatista@gmail.com', 'paulo.batista@ttm.pt')")

        conn.commit()
        print("[DB] Base de dados inicializada e auto-migrada com sucesso!")


def hash_password(password):
    """Hash de password com salt"""
    if password.startswith('$2b$') or password.startswith('$2a$') or password.startswith('$2y$'):
        return password
    salt = "georoute2024"  # Em produção, usar salt único por utilizador
    return hashlib.sha256((password + salt).encode()).hexdigest()


def verify_password(password, password_hash):
    """Verificar password"""
    # 1. Tenta hash legacy SHA-256
    if hash_password(password) == password_hash:
        return True
    # 2. Tenta bcrypt
    try:
        import bcrypt
        return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
    except Exception:
        return False


# ============ EMPRESAS ============

def criar_empresa(nome, email, plano='starter'):
    """Criar nova empresa"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO empresas (nome, email, plano)
            VALUES (?, ?, ?)
        """, (nome, email, plano))
        conn.commit()
        return cursor.lastrowid


def get_empresa(empresa_id):
    """Obter empresa por ID"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM empresas WHERE id = ?", (empresa_id,))
        return cursor.fetchone()


def get_empresa_por_email(email):
    """Obter empresa por email"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM empresas WHERE email = ?", (email,))
        return cursor.fetchone()


# ============ UTILIZADORES ============

def criar_utilizador(empresa_id, nome, email, password, is_admin=False):
    """Criar novo utilizador"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO utilizadores (empresa_id, nome, email, password_hash, is_admin)
            VALUES (?, ?, ?, ?, ?)
        """, (empresa_id, nome, email, hash_password(password), is_admin))
        conn.commit()
        return cursor.lastrowid


def get_utilizador(email):
    """Obter utilizador por email ou alias de login"""
    clean_val = str(email or '').strip().lower()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM utilizadores WHERE LOWER(email) = ?", (clean_val,))
        row = cursor.fetchone()
        if not row and clean_val in ['admin', 'administrador', 'admin@georoute.com', 'admin@georoute.pt', 'paulo', 'paulo batista']:
            cursor.execute("SELECT * FROM utilizadores WHERE email = 'pauloalexbatista@gmail.com'")
            row = cursor.fetchone()
        return row


def get_utilizador_por_id(utilizador_id):
    """Obter utilizador por ID"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM utilizadores WHERE id = ?", (utilizador_id,))
        return cursor.fetchone()


def autenticar(email, password):
    """Autenticar utilizador"""
    user = get_utilizador(email)
    if user and user['is_active']:
        if verify_password(password, user['password_hash']):
            return user
    return None


# ============ PROJETOS ============

def criar_projeto(empresa_id, nome, descricao='', data_distribuicao=None):
    """Criar novo projeto com data de distribuição associada"""
    if not data_distribuicao:
        data_distribuicao = datetime.now().strftime("%Y-%m-%d")
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO projetos (empresa_id, nome, descricao, data_distribuicao, status)
            VALUES (?, ?, ?, ?, 'draft')
        """, (empresa_id, nome, descricao, data_distribuicao))
        conn.commit()
        return cursor.lastrowid


def get_projetos(empresa_id):
    """Listar projetos da empresa"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM projetos 
            WHERE empresa_id = ? 
            ORDER BY updated_at DESC
        """, (empresa_id,))
        return cursor.fetchall()


def eliminar_projeto(projeto_id):
    """Elimina um projeto e todos os seus dados dependentes"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM entregas WHERE projeto_id = ?", (projeto_id,))
        cursor.execute("DELETE FROM snapshots WHERE projeto_id = ?", (projeto_id,))
        cursor.execute("DELETE FROM frota WHERE projeto_id = ?", (projeto_id,))
        cursor.execute("DELETE FROM metricas_projeto WHERE projeto_id = ?", (projeto_id,))
        try:
            cursor.execute("DELETE FROM mapeamentos_zonas WHERE projeto_id = ?", (projeto_id,))
            cursor.execute("DELETE FROM mapas_guardados WHERE projeto_id = ?", (projeto_id,))
        except Exception:
            pass
        cursor.execute("DELETE FROM projetos WHERE id = ?", (projeto_id,))
        conn.commit()


def limpar_projetos_expirados(empresa_id=None, dias=10):
    """Executa a auto-limpeza e arquivo de salvaguarda de projetos que atingiram o limite de dias."""
    try:
        from utils.lifecycle_manager import process_project_lifecycle
        return process_project_lifecycle(empresa_id)
    except Exception as e:
        print(f"[DB Notice] Erro ao executar lifecycle de projetos: {e}")
        return 0


def ativar_projeto(projeto_id, empresa_id):
    """Ativa o projeto como distribuicao ativa na rua e desativa outros da empresa."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE projetos SET is_active = 0, status = 'completed' WHERE empresa_id = ?", (empresa_id,))
        cursor.execute("UPDATE projetos SET is_active = 1, status = 'active', updated_at = CURRENT_TIMESTAMP WHERE id = ?", (projeto_id,))
        conn.commit()
        return True

def desativar_projeto(projeto_id):
    """Desativa o projeto (concluido/fechado)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE projetos SET is_active = 0, status = 'completed', updated_at = CURRENT_TIMESTAMP WHERE id = ?", (projeto_id,))
        conn.commit()
        return True

def get_projeto_ativo(empresa_id):
    """Retorna o projeto atualmente ativo na rua para a empresa."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM projetos WHERE empresa_id = ? AND is_active = 1 ORDER BY updated_at DESC LIMIT 1", (empresa_id,))
        return cursor.fetchone()

def get_empresa_por_driver_password(driver_password: str):
    """Localiza a empresa pela Chave da Empresa (driver_password)."""
    cleaned = str(driver_password or '').strip().upper()
    if not cleaned:
        return None
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT e.* FROM empresas e 
            WHERE UPPER(TRIM(COALESCE(e.driver_password, ''))) = ? AND e.is_active = 1
            LIMIT 1
        """, (cleaned,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        cursor.execute("""
            SELECT e.* FROM empresas e
            JOIN utilizadores u ON u.empresa_id = e.id
            WHERE UPPER(TRIM(COALESCE(u.driver_password, ''))) = ? AND e.is_active = 1
            LIMIT 1
        """, (cleaned,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_projeto(projeto_id):
    """Obter projeto por ID"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM projetos WHERE id = ?", (projeto_id,))
        return cursor.fetchone()


# ============ ENTREGAS ============

def save_entregas_projeto(projeto_id, entregas_data):
    """Guardar entregas de um projeto"""
    ensure_entregas_columns()
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Apagar entregas existentes
        cursor.execute("DELETE FROM entregas WHERE projeto_id = ?", (projeto_id,))
        
        for e in entregas_data:
            cursor.execute("""
                INSERT INTO entregas (
                    projeto_id, codigo_cliente, nome_cliente, morada, codigo_postal, 
                    _concelho, peso_kg, volume_m3, prioridade, janela_inicio, 
                    janela_fim, observacoes, telefone, armazem, vendedor, latitude, longitude,
                    nivel_qualidade, fonte_match, morada_encontrada, rota, ordem, ordem_paragem, regras
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                projeto_id, e.get('codigo_cliente'), e.get('nome_cliente', e.get('codigo_cliente')), e.get('morada'),
                e.get('codigo_postal'), e.get('concelho'), e.get('peso_kg'),
                e.get('volume_m3', 0.0), e.get('prioridade'), e.get('janela_inicio'),
                e.get('janela_fim'), e.get('observacoes', ''), e.get('telefone', ''),
                e.get('armazem', 'Armazém Principal'), e.get('vendedor', ''),
                e.get('latitude'), e.get('longitude'), e.get('nivel_qualidade'),
                e.get('fonte_match'), e.get('morada_encontrada'),
                e.get('rota', ''), int(e.get('ordem') or 0), int(e.get('ordem_paragem') or 0),
                str(e.get('regras') or e.get('Regras') or '')
            ))
        
        # Atualizar timestamp do projeto
        cursor.execute("""
            UPDATE projetos SET updated_at = CURRENT_TIMESTAMP WHERE id = ?
        """, (projeto_id,))
        
        conn.commit()


def get_entregas_projeto(projeto_id):
    """Obter entregas de um projeto"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM entregas WHERE projeto_id = ?", (projeto_id,))
        return cursor.fetchall()


# ============ FROTA ============

def save_frota_projeto(projeto_id, frota_data):
    """Guardar frota de um projeto"""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Apagar frota existente
        cursor.execute("DELETE FROM frota WHERE projeto_id = ?", (projeto_id,))
        
        for f in frota_data:
            cursor.execute("""
                INSERT INTO frota (
                    projeto_id, veiculo, capacidade_kg, capacidade_volume, custo_km,
                    velocidade_media, horario_inicio, horario_fim, armazem, regras,
                    max_entregas, motorista_nome, motorista_telemovel, is_active,
                    codigo_veiculo, codigo_motorista, segunda_volta,
                    cap_cx_ambiente, cap_cx_frio, cap_cx_congelado, cap_cx_total
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                projeto_id, f.get('veiculo'), float(f.get('capacidade_kg') or 1000.0),
                float(f.get('capacidade_volume') or f.get('capacidade_vol') or 5.0), float(f.get('custo_km') or 0.5),
                float(f.get('velocidade_media') or 40.0), str(f.get('horario_inicio') or '08:00'), str(f.get('horario_fim') or '18:00'),
                str(f.get('armazem') or ''), str(f.get('regras') or f.get('Regras') or ''),
                int(f.get('max_entregas') or f.get('Max_Entregas') or 30),
                str(f.get('motorista_nome') or f.get('Motorista_Nome') or f.get('motorista') or ''),
                str(f.get('motorista_telemovel') or f.get('Motorista_Telemovel') or ''),
                int(f.get('is_active', 1) if f.get('is_active') is not None else 1),
                str(f.get('codigo_veiculo') or ''),
                str(f.get('codigo_motorista') or ''),
                str(f.get('segunda_volta') or 'Não'),
                int(f.get('cap_cx_ambiente', 0) or 0),
                int(f.get('cap_cx_frio', 0) or 0),
                int(f.get('cap_cx_congelado', 0) or 0),
                int(f.get('cap_cx_total', 0) or 0)
            ))
        
        conn.commit()


def get_frota_projeto(projeto_id):
    """Obter frota de um projeto"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM frota WHERE projeto_id = ? AND is_active = 1", (projeto_id,))
        return cursor.fetchall()


# ============ LOGS ============

def log_action(empresa_id, acao, detalhes=''):
    """Registar ação do utilizador"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO usage_logs (empresa_id, acao, detalhes)
            VALUES (?, ?, ?)
        """, (empresa_id, acao, detalhes))
        conn.commit()


def get_usage_stats(empresa_id):
    """Obter estatísticas de uso"""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Total de entregas processadas
        cursor.execute("""
            SELECT COUNT(*) as total FROM entregas e
            JOIN projetos p ON e.projeto_id = p.id
            WHERE p.empresa_id = ?
        """, (empresa_id,))
        total_entregas = cursor.fetchone()['total']
        
        # Total de projetos
        cursor.execute("""
            SELECT COUNT(*) as total FROM projetos WHERE empresa_id = ?
        """, (empresa_id,))
        total_projetos = cursor.fetchone()['total']
        
        # Atividade recente
        cursor.execute("""
            SELECT * FROM usage_logs 
            WHERE empresa_id = ?
            ORDER BY created_at DESC LIMIT 10
        """, (empresa_id,))
        atividade = cursor.fetchall()
        
        return {
            'total_entregas': total_entregas,
            'total_projetos': total_projetos,
            'atividade': atividade
        }


# ============ MÉTRICAS ============

def save_metricas_projeto(projeto_id, total_entregas, sucesso, falha, distancia_km, custo, tempo_min):
    """Guardar métricas de um projeto"""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Verificar se já existem métricas hoje
        cursor.execute("""
            SELECT id FROM metricas_projeto 
            WHERE projeto_id = ? AND data = date('now')
        """, (projeto_id,))
        
        existing = cursor.fetchone()
        
        if existing:
            # Atualizar
            cursor.execute("""
                UPDATE metricas_projeto SET
                    total_entregas = ?,
                    entregas_sucesso = ?,
                    entregas_falha = ?,
                    distancia_total_km = ?,
                    custo_total = ?,
                    tempo_total_minutos = ?
                WHERE id = ?
            """, (total_entregas, sucesso, falha, distancia_km, custo, tempo_min, existing['id']))
        else:
            # Inserir
            cursor.execute("""
                INSERT INTO metricas_projeto (
                    projeto_id, total_entregas, entregas_sucesso, entregas_falha,
                    distancia_total_km, custo_total, tempo_total_minutos
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (projeto_id, total_entregas, sucesso, falha, distancia_km, custo, tempo_min))
        
        conn.commit()


def get_metricas_projeto(projeto_id, dias=30):
    """Obter métricas de um projeto"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM metricas_projeto
            WHERE projeto_id = ?
            ORDER BY data DESC
            LIMIT ?
        """, (projeto_id, dias))
        return cursor.fetchall()


def get_metricas_empresa(empresa_id, dias=30):
    """Obter métricas agregadas de uma empresa"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                SUM(m.total_entregas) as total_entregas,
                SUM(m.entregas_sucesso) as entregas_sucesso,
                SUM(m.entregas_falha) as entregas_falha,
                SUM(m.distancia_total_km) as distancia_total,
                SUM(m.custo_total) as custo_total,
                SUM(m.tempo_total_minutos) as tempo_total
            FROM metricas_projeto m
            JOIN projetos p ON m.projeto_id = p.id
            WHERE p.empresa_id = ?
            AND m.data >= date('now', '-' || ? || ' days')
        """, (empresa_id, dias))
        return cursor.fetchone()


# ============ GOOGLE API CENTRALIZADA ============

def get_google_api_key():
    """Obter API key do Google (configuração global)"""
    return get_config('google_api_key', '')


def set_google_api_key(api_key):
    """Definir API key do Google (só admin)"""
    set_config('google_api_key', api_key, 'API Key do Google Maps para geocoding')


# ============ CONFIGURAÇÕES ============

def get_config(key, default=None):
    """Obter configuração global"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM config WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row['value'] if row else default


def set_config(key, value, description=''):
    """Definir configuração global"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO config (key, value, description, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        """, (key, value, description))
        conn.commit()


# ============ PLANOS E LIMITES ============

PLANOS = {
    'starter': {
        'nome': 'Starter',
        'limite_entregas_mes': 100,
        'limite_utilizadores': 1,
        'limite_projetos': 3,
        'preco': 29,
        'funcionalidades': ['geocoding', 'otimizacao', 'export_excel']
    },
    'pro': {
        'nome': 'Pro',
        'limite_entregas_mes': 1000,
        'limite_utilizadores': 5,
        'limite_projetos': 20,
        'preco': 79,
        'funcionalidades': ['geocoding', 'otimizacao', 'export_excel', 'export_pdf', 'mapas_interativos']
    },
    'enterprise': {
        'nome': 'Enterprise',
        'limite_entregas_mes': 10000,
        'limite_utilizadores': 999,
        'limite_projetos': 999,
        'preco': 199,
        'funcionalidades': ['geocoding', 'otimizacao', 'export_excel', 'export_pdf', 'mapas_interativos', 'api', 'suporte']
    }
}


def check_plano_limites(empresa_id, acao='entregas'):
    """Verificar se a empresa pode executar a ação (dentro dos limites)"""
    empresa = get_empresa(empresa_id)
    if not empresa:
        return False, "Empresa não encontrada"
    
    plano = empresa['plano']
    config = PLANOS.get(plano, PLANOS['starter'])
    
    # Obter uso atual no mês
    metricas = get_metricas_empresa(empresa_id, dias=30)
    entregas_usadas = metricas['total_entregas'] or 0
    
    if acao == 'entregas':
        limite = config['limite_entregas_mes']
        if entregas_usadas >= limite:
            return False, f"Limite de {limite} entregas/mês atingido no plano {config['nome']}"
    
    return True, "OK"


def get_plano_info(plano):
    """Obter informações de um plano"""
    return PLANOS.get(plano, PLANOS['starter'])


# ============ ADMIN ============

def get_all_empresas():
    """Listar todas as empresas (admin)"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM empresas ORDER BY created_at DESC")
        return cursor.fetchall()


def get_all_utilizadores():
    """Listar todos os utilizadores (admin)"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT u.*, e.nome as empresa_nome 
            FROM utilizadores u
            JOIN empresas e ON u.empresa_id = e.id
            ORDER BY u.created_at DESC
        """)
        return cursor.fetchall()


def update_empresa_plano(empresa_id, plano):
    """Atualizar plano da empresa"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE empresas SET plano = ? WHERE id = ?", (plano, empresa_id))
        conn.commit()


# ============ SEED DATA ============

def create_demo_account():
    """Criar conta demonstração"""
    # Criar empresa demo
    empresa_id = criar_empresa("Empresa Demo", "demo@georoute.pt", "starter")
    
    # Criar utilizador admin
    criar_utilizador(empresa_id, "Admin Demo", "demo@georoute.pt", "demo123", is_admin=True)
    
    # Criar projeto demo
    projeto_id = criar_projeto(empresa_id, "Projeto Demo", "Projeto de demonstração")
    
    print(f"[DEMO] Empresa criada: demo@georoute.pt / demo123")
    return empresa_id, projeto_id


if __name__ == "__main__":
    # Inicializar base de dados
    init_database()
    
    # Criar conta demo se não existir
    empresa = get_empresa_por_email("demo@georoute.pt")
    if not empresa:
        create_demo_account()
    else:
        print("[DEMO] Conta demo já existe")



# ==========================================
# GESTÃO DE ACESSOS E UTILIZADORES (SUPERADMIN)
# ==========================================

def listar_todos_utilizadores_admin():
    """Retorna todos os utilizadores com detalhes da empresa, validade e programas."""
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("ALTER TABLE utilizadores ADD COLUMN driver_password TEXT DEFAULT ''")
        except Exception:
            pass
        try:
            cursor.execute("ALTER TABLE empresas ADD COLUMN driver_password TEXT DEFAULT ''")
        except Exception:
            pass
        conn.commit()
        
        cursor.execute("""
            SELECT 
                u.id,
                u.empresa_id,
                COALESCE(e.nome, 'Sem Empresa') as empresa_nome,
                u.nome as responsavel,
                u.email,
                u.is_admin,
                u.is_superadmin,
                u.is_active,
                COALESCE(u.data_validade, e.data_validade, '2099-12-31') as data_validade,
                COALESCE(u.programas, e.programas, 'site,app') as programas,
                COALESCE(u.driver_password, e.driver_password, '') as driver_password,
                u.created_at
            FROM utilizadores u
            LEFT JOIN empresas e ON u.empresa_id = e.id
            ORDER BY u.is_superadmin DESC, u.id ASC
        """)
        rows = cursor.fetchall()
        return [dict(r) for r in rows]

def criar_utilizador_admin(empresa_nome, responsavel, email, password_plain, password_hash, data_validade="2027-12-31", programas="site,app", is_admin=False, driver_password=""): 
    """Cria uma nova empresa (se não existir) e o respetivo utilizador com validade e programas."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM empresas WHERE LOWER(nome) = LOWER(?)", (empresa_nome.strip(),))
        emp_row = cursor.fetchone()
        if emp_row:
            empresa_id = emp_row["id"]
        else:
            cursor.execute("""
                INSERT INTO empresas (nome, email, plano, data_validade, programas, driver_password, is_active)
                VALUES (?, ?, 'pro', ?, ?, ?, 1)
            """, (empresa_nome.strip(), email.strip(), data_validade, programas, str(driver_password or "").strip()))
            empresa_id = cursor.lastrowid
        
        cursor.execute("""
            INSERT INTO utilizadores (empresa_id, nome, email, password_hash, driver_password, is_admin, is_superadmin, is_active, data_validade, programas)
            VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?, ?)
        """, (empresa_id, responsavel.strip(), email.strip(), password_hash, str(driver_password or "").strip(), 1 if is_admin else 0, data_validade, programas))
        user_id = cursor.lastrowid
        conn.commit()
        return user_id

def atualizar_utilizador_admin(user_id, empresa_nome, responsavel, email, password_plain=None, password_hash=None, data_validade="2027-12-31", programas="site,app", is_active=1, driver_password=""): 
    """Atualiza dados do utilizador, empresa, password, validade e programas."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT empresa_id, is_superadmin FROM utilizadores WHERE id = ?", (user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            raise ValueError("Utilizador não encontrado")
        
        empresa_id = user_row["empresa_id"]
        is_sup = bool(user_row["is_superadmin"])
        
        # Se for superadmin, manter sempre ativo e válido
        if is_sup:
            is_active = 1
            data_validade = "2099-12-31"

        cursor.execute("UPDATE empresas SET nome = ?, data_validade = ?, programas = ?, driver_password = ?, is_active = ? WHERE id = ?",
                       (empresa_nome.strip(), data_validade, programas, str(driver_password or "").strip(), is_active, empresa_id))
        
        if password_hash:
            cursor.execute("""
                UPDATE utilizadores 
                SET nome = ?, email = ?, password_hash = ?, driver_password = ?, data_validade = ?, programas = ?, is_active = ?
                WHERE id = ?
            """, (responsavel.strip(), email.strip(), password_hash, str(driver_password or "").strip(), data_validade, programas, is_active, user_id))
        else:
            cursor.execute("""
                UPDATE utilizadores 
                SET nome = ?, email = ?, driver_password = ?, data_validade = ?, programas = ?, is_active = ?
                WHERE id = ?
            """, (responsavel.strip(), email.strip(), str(driver_password or "").strip(), data_validade, programas, is_active, user_id))
            
        conn.commit()
        return True

def eliminar_utilizador_admin(user_id):
    """Elimina um utilizador e a respetiva empresa se não houver mais utilizadores."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, empresa_id, email, is_superadmin FROM utilizadores WHERE id = ?", (user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            return False
        user_email = (user_row["email"] or "").lower()
        if user_email in ("pauloalexbatista@gmail.com", "paulo.batista@ttm.pt") or bool(user_row["is_superadmin"]):
            raise ValueError("Não é permitido eliminar a conta de Administrador Principal.")
            
        empresa_id = user_row["empresa_id"]
        cursor.execute("DELETE FROM utilizadores WHERE id = ?", (user_id,))
        
        if empresa_id:
            cursor.execute("SELECT COUNT(*) as count FROM utilizadores WHERE empresa_id = ?", (empresa_id,))
            count_row = cursor.fetchone()
            if count_row and count_row["count"] == 0:
                cursor.execute("SELECT id FROM projetos WHERE empresa_id = ?", (empresa_id,))
                proj_rows = cursor.fetchall()
                for pr in proj_rows:
                    pid = pr["id"]
                    cursor.execute("DELETE FROM entregas WHERE projeto_id = ?", (pid,))
                    cursor.execute("DELETE FROM snapshots WHERE projeto_id = ?", (pid,))
                    cursor.execute("DELETE FROM frota WHERE projeto_id = ?", (pid,))
                    cursor.execute("DELETE FROM metricas_projeto WHERE projeto_id = ?", (pid,))
                    try:
                        cursor.execute("DELETE FROM mapeamentos_zonas WHERE projeto_id = ?", (pid,))
                        cursor.execute("DELETE FROM mapas_guardados WHERE projeto_id = ?", (pid,))
                    except Exception:
                        pass
                cursor.execute("DELETE FROM projetos WHERE empresa_id = ?", (empresa_id,))
                cursor.execute("DELETE FROM empresas WHERE id = ?", (empresa_id,))
                try:
                    cursor.execute("DELETE FROM consumos_google WHERE empresa_id = ?", (empresa_id,))
                except Exception:
                    pass
            
        conn.commit()
        return True

def toggle_utilizador_status_admin(user_id):
    """Alterna o estado ativo/bloqueado de um utilizador."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT is_active, is_superadmin, email FROM utilizadores WHERE id = ?", (user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            return None
        user_email = (user_row["email"] or "").lower()
        if user_email in ("pauloalexbatista@gmail.com", "paulo.batista@ttm.pt") or bool(user_row["is_superadmin"]):
            raise ValueError("Não é permitido desativar o Administrador Principal")
            
        new_status = 0 if user_row["is_active"] else 1
        cursor.execute("UPDATE utilizadores SET is_active = ? WHERE id = ?", (new_status, user_id))
        conn.commit()
        return bool(new_status)


def registar_consumo_google(empresa_id, projeto_id, servico="routes_traffic", num_pedidos=1, custo_estimado=0.01):
    """Registar consumo de API Google por empresa"""
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO consumos_google (empresa_id, projeto_id, servico, num_pedidos, custo_estimado)
                VALUES (?, ?, ?, ?, ?)
            """, (empresa_id, projeto_id, servico, num_pedidos, custo_estimado))
            conn.commit()
    except Exception as e:
        print(f"Erro ao registar consumo Google: {e}")

def obter_resumo_consumos_admin():
    """Obter resumo global e por empresa de consumos Google"""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Consumos do mês corrente
        cursor.execute("""
            SELECT 
                COALESCE(SUM(num_pedidos), 0) as total_pedidos_mes,
                COALESCE(SUM(custo_estimado), 0.0) as total_custo_mes
            FROM consumos_google
            WHERE strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')
        """)
        mes_row = cursor.fetchone()
        total_pedidos_mes = mes_row['total_pedidos_mes']
        total_custo_mes = mes_row['total_custo_mes']
        
        # Breakdown por Empresa
        cursor.execute("""
            SELECT 
                e.id as empresa_id,
                e.nome as empresa_nome,
                e.plano,
                COALESCE(SUM(cg.num_pedidos), 0) as total_pedidos,
                COALESCE(SUM(cg.custo_estimado), 0.0) as total_custo,
                MAX(cg.created_at) as ultimo_consumo
            FROM empresas e
            LEFT JOIN consumos_google cg ON e.id = cg.empresa_id
            GROUP BY e.id, e.nome, e.plano
            ORDER BY total_pedidos DESC, e.nome ASC
        """)
        empresas_breakdown = [dict(r) for r in cursor.fetchall()]
        
        # Últimas 20 transações
        cursor.execute("""
            SELECT 
                cg.id,
                cg.created_at,
                e.nome as empresa_nome,
                p.nome as projeto_nome,
                cg.servico,
                cg.num_pedidos,
                cg.custo_estimado
            FROM consumos_google cg
            LEFT JOIN empresas e ON cg.empresa_id = e.id
            LEFT JOIN projetos p ON cg.projeto_id = p.id
            ORDER BY cg.id DESC
            LIMIT 20
        """)
        ultimas_transacoes = [dict(r) for r in cursor.fetchall()]
        
        return {
            "total_pedidos_mes": total_pedidos_mes,
            "total_custo_mes": round(total_custo_mes, 2),
            "empresas": empresas_breakdown,
            "transacoes": ultimas_transacoes
        }


def ensure_entregas_columns():
    """Garante que todas as colunas necessarias existem na tabela entregas e frota (auto-migracao sob demanda)."""
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(entregas)")
            cols = [info[1] for info in cursor.fetchall()]
            for col, col_type in [
                ("armazem", "TEXT DEFAULT 'Armazém Principal'"),
                ("codigo_cliente", "TEXT DEFAULT ''"),
                ("nome_cliente", "TEXT DEFAULT ''"),
                ("morada", "TEXT DEFAULT ''"),
                ("codigo_postal", "TEXT DEFAULT ''"),
                ("_concelho", "TEXT DEFAULT ''"),
                ("telefone", "TEXT DEFAULT ''"),
                ("observacoes", "TEXT DEFAULT ''"),
                ("vendedor", "TEXT DEFAULT ''"),
                ("peso_kg", "REAL DEFAULT 0.0"),
                ("volume_m3", "REAL DEFAULT 0.1"),
                ("prioridade", "INTEGER DEFAULT 2"),
                ("janela_inicio", "TEXT DEFAULT '08:00'"),
                ("janela_fim", "TEXT DEFAULT '18:00'"),
                ("tempo_descarga_min", "INTEGER DEFAULT 10"),
                ("valor_cobrar", "REAL DEFAULT 0.0"),
                ("latitude", "REAL DEFAULT 0.0"),
                ("longitude", "REAL DEFAULT 0.0"),
                ("nivel_qualidade", "INTEGER DEFAULT 99"),
                ("fonte_match", "TEXT DEFAULT 'PENDENTE'"),
                ("morada_encontrada", "TEXT DEFAULT ''"),
                ("rota", "TEXT DEFAULT ''"),
                ("ordem", "INTEGER DEFAULT 0"),
                ("ordem_paragem", "INTEGER DEFAULT 0"),
                ("regras", "TEXT DEFAULT ''"),
                ("tipo_operacao", "TEXT DEFAULT 'D'"),
                ("par_id", "TEXT DEFAULT ''"),
                ("is_active", "INTEGER DEFAULT 1"),
                ("hora_inicio_servico", "TEXT DEFAULT ''"),
                ("hora_fim_servico", "TEXT DEFAULT ''"),
                ("cx_ambiente", "INTEGER DEFAULT 0"),
                ("cx_frio", "INTEGER DEFAULT 0"),
                ("cx_congelado", "INTEGER DEFAULT 0"),
                ("total_cx", "INTEGER DEFAULT 0"),
                ("estado_planeamento", "TEXT DEFAULT 'Pendente'"),
                ("motivo_pendencia", "TEXT DEFAULT ''")
            ]:
                if col not in cols:
                    try:
                        cursor.execute(f"ALTER TABLE entregas ADD COLUMN {col} {col_type}")
                    except Exception as ce:
                        pass
                        
            cursor.execute("PRAGMA table_info(frota)")
            cols_f = [info[1] for info in cursor.fetchall()]
            for col, col_type in [
                ("capacidade_kg", "REAL DEFAULT 1000.0"),
                ("capacidade_volume", "REAL DEFAULT 10.0"),
                ("custo_km", "REAL DEFAULT 0.5"),
                ("velocidade_media", "REAL DEFAULT 40.0"),
                ("horario_inicio", "TEXT DEFAULT '08:00'"),
                ("horario_fim", "TEXT DEFAULT '18:00'"),
                ("armazem", "TEXT DEFAULT ''"),
                ("regras", "TEXT DEFAULT ''"),
                ("max_entregas", "INTEGER DEFAULT 30"),
                ("motorista_nome", "TEXT DEFAULT ''"),
                ("motorista_telemovel", "TEXT DEFAULT ''"),
                ("codigo_veiculo", "TEXT DEFAULT ''"),
                ("codigo_motorista", "TEXT DEFAULT ''"),
                ("is_active", "BOOLEAN DEFAULT 1"),
                ("cap_cx_ambiente", "INTEGER DEFAULT 0"),
                ("cap_cx_frio", "INTEGER DEFAULT 0"),
                ("cap_cx_congelado", "INTEGER DEFAULT 0"),
                ("cap_cx_total", "INTEGER DEFAULT 0")
            ]:
                if col not in cols_f:
                    try:
                        cursor.execute(f"ALTER TABLE frota ADD COLUMN {col} {col_type}")
                    except Exception as ce:
                        pass
                        
            conn.commit()
    except Exception as e:
        print(f"[DB Notice] ensure_entregas_columns: {e}")
