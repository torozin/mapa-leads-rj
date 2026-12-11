import os
import re
import io
import gc
import json
import time
import hmac
import hashlib
from datetime import datetime, date
import urllib.request
import urllib.parse
import duckdb
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import folium
from streamlit_folium import st_folium
from huggingface_hub import HfApi, hf_hub_download

st.set_page_config(page_title="Prospecção de Leads - RJ", layout="wide")

st.markdown("""
<style>
    /* Fundo geral suave */
    .stApp {
        background-color: #F0F4F8;
    }

    /* Cartões de métricas */
    div[data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #DCE3EC;
        border-left: 4px solid #0F62FE;
        padding: 12px 16px;
        border-radius: 8px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }

    /* Cartões com borda (filtros e resumo do cliente) */
    div[data-testid="stVerticalBlockBorderWrapper"] > div {
        background-color: #FFFFFF;
        border-radius: 10px;
    }

    /* Barra de Abas com maior destaque visual */
    div[data-baseweb="tab-list"] {
        background-color: #FFFFFF;
        padding: 8px;
        border-radius: 10px;
        border: 1px solid #CBD5E1;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.06);
        gap: 8px;
        margin-bottom: 12px;
    }
    button[data-baseweb="tab"] {
        background-color: #F1F5F9 !important;
        color: #334155 !important;
        border-radius: 8px !important;
        padding: 12px 20px !important;
        font-size: 15px !important;
        font-weight: 600 !important;
        border: 1px solid transparent !important;
        transition: all 0.15s ease-in-out;
    }
    button[data-baseweb="tab"]:hover {
        background-color: #E2E8F0 !important;
        color: #0F172A !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        background-color: #0F62FE !important;
        color: #FFFFFF !important;
        box-shadow: 0 2px 6px rgba(15, 98, 254, 0.35) !important;
    }
    div[data-baseweb="tab-highlight"] {
        display: none !important;
    }

    /* Botões nativos principais */
    div.stButton > button, div.stFormSubmitButton > button {
        background-color: #0F62FE;
        color: #FFFFFF;
        border: none;
        border-radius: 6px;
        font-weight: 600;
    }
    div.stButton > button:hover, div.stFormSubmitButton > button:hover {
        background-color: #0353E9;
        color: #FFFFFF;
    }

    /* Botões customizados WhatsApp e Google Maps com ícones oficiais SVG */
    .acoes-grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 10px;
        margin-top: 12px;
    }
    .btn-acao-wpp {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        background-color: #25D366;
        color: #FFFFFF !important;
        text-decoration: none !important;
        padding: 10px 14px;
        border-radius: 7px;
        font-weight: 600;
        font-size: 14px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.12);
        transition: background-color 0.15s;
    }
    .btn-acao-wpp:hover {
        background-color: #1EBE5D;
        color: #FFFFFF !important;
    }
    .btn-acao-wpp-disabled {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        background-color: #CBD5E1;
        color: #64748B !important;
        padding: 10px 14px;
        border-radius: 7px;
        font-weight: 600;
        font-size: 14px;
        cursor: not-allowed;
    }
    .btn-acao-maps {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        background-color: #FFFFFF;
        color: #1A73E8 !important;
        border: 1.5px solid #1A73E8;
        text-decoration: none !important;
        padding: 9px 14px;
        border-radius: 7px;
        font-weight: 600;
        font-size: 14px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.06);
        transition: background-color 0.15s;
    }
    .btn-acao-maps:hover {
        background-color: #EFF6FF;
        color: #1557B0 !important;
    }
    .lead-info-row {
        display: flex;
        align-items: flex-start;
        gap: 8px;
        margin-bottom: 6px;
        font-size: 14px;
        color: #1E293B;
        line-height: 1.4;
    }
    .lead-info-icon {
        flex-shrink: 0;
        margin-top: 2px;
        color: #475569;
    }
</style>
""", unsafe_allow_html=True)

USUARIOS_PERMITIDOS = st.secrets.get("usuarios", {
    "admin": "1234",
    "vendedor1": "rj2026"
})

CHAVE_SESSAO = st.secrets.get("HF_TOKEN", "chave-interna-leads-rj-2026")
TEMPO_SESSAO_SEGUNDOS = 20 * 60

def gerar_token_sessao(usuario: str) -> str:
    expira_em = int(time.time()) + TEMPO_SESSAO_SEGUNDOS
    payload = f"{usuario}:{expira_em}"
    assinatura = hmac.new(CHAVE_SESSAO.encode(), payload.encode(), hashlib.sha256).hexdigest()[:24]
    return f"{usuario}.{expira_em}.{assinatura}"

def validar_token_sessao(token: str):
    if not token or token.count(".") != 2:
        return None
    usuario, expira_str, assinatura = token.split(".")
    if usuario not in USUARIOS_PERMITIDOS:
        return None
    try:
        expira_em = int(expira_str)
    except ValueError:
        return None
    if time.time() > expira_em:
        return None
    payload = f"{usuario}:{expira_em}"
    assinatura_esperada = hmac.new(CHAVE_SESSAO.encode(), payload.encode(), hashlib.sha256).hexdigest()[:24]
    if hmac.compare_digest(assinatura, assinatura_esperada):
        return usuario
    return None

if "logado" not in st.session_state:
    st.session_state["logado"] = False
if "usuario_atual" not in st.session_state:
    st.session_state["usuario_atual"] = ""
if "ponto_clicado" not in st.session_state:
    st.session_state["ponto_clicado"] = None
if "cnpj_selecionado_tabela" not in st.session_state:
    st.session_state["cnpj_selecionado_tabela"] = None
if "gps_lat" not in st.session_state:
    st.session_state["gps_lat"] = None
if "gps_lon" not in st.session_state:
    st.session_state["gps_lon"] = None

if "gps_lat" in st.query_params and "gps_lon" in st.query_params:
    try:
        st.session_state["gps_lat"] = round(float(st.query_params["gps_lat"]), 6)
        st.session_state["gps_lon"] = round(float(st.query_params["gps_lon"]), 6)
    except ValueError:
        pass

token_url = st.query_params.get("sessao", "")
usuario_valido = validar_token_sessao(token_url)

if usuario_valido:
    st.session_state["logado"] = True
    st.session_state["usuario_atual"] = usuario_valido
    st.query_params["sessao"] = gerar_token_sessao(usuario_valido)
elif st.session_state["logado"] and st.session_state["usuario_atual"]:
    st.query_params["sessao"] = gerar_token_sessao(st.session_state["usuario_atual"])
else:
    st.session_state["logado"] = False
    st.session_state["usuario_atual"] = ""
    if "sessao" in st.query_params:
        del st.query_params["sessao"]

if not st.session_state["logado"]:
    st.title("Acesso Restrito - Prospecção de Leads")
    with st.form("login_form"):
        usuario = st.text_input("Usuário")
        senha = st.text_input("Senha", type="password")
        submit = st.form_submit_button("Entrar", use_container_width=True)

        if submit:
            if usuario in USUARIOS_PERMITIDOS and USUARIOS_PERMITIDOS[usuario] == senha:
                st.session_state["logado"] = True
                st.session_state["usuario_atual"] = usuario
                st.query_params["sessao"] = gerar_token_sessao(usuario)
                st.rerun()
            else:
                st.error("Usuário ou senha incorretos.")
    st.stop()

col_titulo, col_user, col_sair = st.columns([5, 1.8, 1])
with col_titulo:
    st.title("Monitoramento de Leads Ativos - RJ")
with col_user:
    st.caption(f"Usuário: **{st.session_state['usuario_atual']}** | Sessão ativa")
with col_sair:
    if st.button("Sair", icon=":material/logout:", use_container_width=True):
        st.session_state["logado"] = False
        st.session_state["usuario_atual"] = ""
        if "sessao" in st.query_params:
            del st.query_params["sessao"]
        st.rerun()

ARQUIVO_PARQUET = "leads_rj_completo.parquet"
ARQUIVO_CONTATOS = "contatos_leads.csv"
ARQUIVO_CONFIG_WPP = "config_whatsapp.json"
HF_REPO_ID = st.secrets.get("HF_REPO_ID", "torozin/base-cnpj-rj")
HF_TOKEN = st.secrets.get("HF_TOKEN", "")

if not os.path.exists(ARQUIVO_PARQUET):
    url_parquet = st.secrets.get("PARQUET_URL", "")
    if url_parquet:
        with st.spinner("Sincronizando base de dados do Estado do RJ..."):
            req = urllib.request.Request(url_parquet)
            if HF_TOKEN:
                req.add_header("Authorization", f"Bearer {HF_TOKEN}")
            with urllib.request.urlopen(req) as resp, open(ARQUIVO_PARQUET, "wb") as out_file:
                while True:
                    bloco = resp.read(1024 * 1024)
                    if not bloco:
                        break
                    out_file.write(bloco)
    else:
        st.error("Base de dados não encontrada e 'PARQUET_URL' não configurado.")
        st.stop()

# --- PERSISTÊNCIA DE CONTATOS (HUGGING FACE + LOCAL) ---
COLUNAS_CONTATOS = ["cnpj", "empresa", "status", "data_retorno", "observacao", "usuario", "data_contato"]

def garantir_colunas_contatos(df_c: pd.DataFrame) -> pd.DataFrame:
    for col in COLUNAS_CONTATOS:
        if col not in df_c.columns:
            df_c[col] = ""
    return df_c[COLUNAS_CONTATOS].fillna("")

def carregar_contatos():
    if "df_contatos" in st.session_state:
        return garantir_colunas_contatos(st.session_state["df_contatos"])

    df_c = pd.DataFrame(columns=COLUNAS_CONTATOS)
    try:
        if HF_TOKEN:
            caminho_baixado = hf_hub_download(
                repo_id=HF_REPO_ID,
                filename=ARQUIVO_CONTATOS,
                repo_type="dataset",
                token=HF_TOKEN,
                force_download=True
            )
            df_c = pd.read_csv(caminho_baixado, dtype=str).fillna("")
        elif os.path.exists(ARQUIVO_CONTATOS):
            df_c = pd.read_csv(ARQUIVO_CONTATOS, dtype=str).fillna("")
    except Exception:
        if os.path.exists(ARQUIVO_CONTATOS):
            df_c = pd.read_csv(ARQUIVO_CONTATOS, dtype=str).fillna("")

    df_c = garantir_colunas_contatos(df_c)
    st.session_state["df_contatos"] = df_c
    return df_c

def salvar_contato(cnpj, empresa, status, data_retorno, observacao, usuario):
    df_c = carregar_contatos().copy()
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    df_c = df_c[df_c["cnpj"] != str(cnpj)]

    if status != "Remover Marcação (Pendente)":
        novo = pd.DataFrame([{
            "cnpj": str(cnpj),
            "empresa": str(empresa),
            "status": str(status),
            "data_retorno": str(data_retorno).strip(),
            "observacao": str(observacao).strip(),
            "usuario": str(usuario),
            "data_contato": agora
        }])
        df_c = pd.concat([novo, df_c], ignore_index=True)

    df_c = garantir_colunas_contatos(df_c)
    df_c.to_csv(ARQUIVO_CONTATOS, index=False, encoding="utf-8-sig")
    st.session_state["df_contatos"] = df_c

    if HF_TOKEN:
        api = HfApi(token=HF_TOKEN)
        api.upload_file(
            path_or_fileobj=ARQUIVO_CONTATOS,
            path_in_repo=ARQUIVO_CONTATOS,
            repo_id=HF_REPO_ID,
            repo_type="dataset",
            commit_message=f"Contato registrado: {cnpj} ({usuario})"
        )

# --- PERSISTÊNCIA DA MENSAGEM PADRÃO DO WHATSAPP ---
MENSAGEM_WPP_PADRAO = "Olá {socio}, tudo bem? Gostaria de falar com o responsável pela empresa {empresa}."

def carregar_config_whatsapp() -> dict:
    if "config_wpp" in st.session_state:
        return st.session_state["config_wpp"]

    cfg = {"habilitado": True, "template": MENSAGEM_WPP_PADRAO}
    try:
        if HF_TOKEN:
            caminho_cfg = hf_hub_download(
                repo_id=HF_REPO_ID,
                filename=ARQUIVO_CONFIG_WPP,
                repo_type="dataset",
                token=HF_TOKEN,
                force_download=True
            )
            with open(caminho_cfg, "r", encoding="utf-8") as f:
                dados = json.load(f)
                cfg["habilitado"] = bool(dados.get("habilitado", True))
                cfg["template"] = str(dados.get("template", MENSAGEM_WPP_PADRAO))
        elif os.path.exists(ARQUIVO_CONFIG_WPP):
            with open(ARQUIVO_CONFIG_WPP, "r", encoding="utf-8") as f:
                dados = json.load(f)
                cfg["habilitado"] = bool(dados.get("habilitado", True))
                cfg["template"] = str(dados.get("template", MENSAGEM_WPP_PADRAO))
    except Exception:
        if os.path.exists(ARQUIVO_CONFIG_WPP):
            with open(ARQUIVO_CONFIG_WPP, "r", encoding="utf-8") as f:
                dados = json.load(f)
                cfg["habilitado"] = bool(dados.get("habilitado", True))
                cfg["template"] = str(dados.get("template", MENSAGEM_WPP_PADRAO))

    st.session_state["config_wpp"] = cfg
    return cfg

def salvar_config_whatsapp(habilitado: bool, template: str):
    cfg = {"habilitado": bool(habilitado), "template": str(template).strip()}
    with open(ARQUIVO_CONFIG_WPP, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    st.session_state["config_wpp"] = cfg

    if HF_TOKEN:
        api = HfApi(token=HF_TOKEN)
        api.upload_file(
            path_or_fileobj=ARQUIVO_CONFIG_WPP,
            path_in_repo=ARQUIVO_CONFIG_WPP,
            repo_id=HF_REPO_ID,
            repo_type="dataset",
            commit_message="Atualização de mensagem padrão WhatsApp"
        )

df_contatos = carregar_contatos()
config_wpp = carregar_config_whatsapp()

def formatar_mensagem_whatsapp(template: str, empresa: str, socio: str, bairro: str, cidade: str) -> str:
    primeiro_nome = (
        str(socio).replace(".", "").strip().split(" ")[0].title()
        if socio and "não" not in str(socio).lower()
        else ""
    )
    texto = template.replace("{empresa}", str(empresa).strip())
    texto = texto.replace("{socio}", primeiro_nome)
    texto = texto.replace("{bairro}", str(bairro).strip())
    texto = texto.replace("{cidade}", str(cidade).strip())
    texto = re.sub(r"\s+,", ",", texto)
    texto = re.sub(r"\s{2,}", " ", texto).strip()
    return texto

def montar_link_whatsapp(telefone_str: str, empresa: str, socio: str, bairro: str, cidade: str) -> str:
    digitos = re.sub(r"\D", "", str(telefone_str))
    if len(digitos) in (10, 11):
        digitos = "55" + digitos
    if len(digitos) < 12:
        return ""
    if config_wpp.get("habilitado", True) and config_wpp.get("template", "").strip():
        msg_final = formatar_mensagem_whatsapp(
            config_wpp["template"], empresa, socio, bairro, cidade
        )
        return f"https://wa.me/{digitos}?text={urllib.parse.quote(msg_final)}"
    return f"https://wa.me/{digitos}"

def montar_link_maps(endereco: str, bairro: str, cidade: str) -> str:
    busca = urllib.parse.quote(f"{endereco}, {bairro}, {cidade} - RJ")
    return f"https://www.google.com/maps/search/?api=1&query={busca}"

SVG_WHATSAPP = """<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="M12.031 6.172c-3.181 0-5.767 2.586-5.768 5.766-.001 1.298.38 2.27 1.019 3.287l-.582 2.128 2.182-.573c.978.58 1.911.928 3.145.929 3.178 0 5.767-2.587 5.768-5.766.001-3.187-2.575-5.77-5.764-5.771zm3.392 8.244c-.144.405-.837.774-1.17.824-.299.045-.677.063-1.092-.069-.252-.08-.575-.187-.988-.365-1.739-.751-2.874-2.502-2.961-2.617-.087-.116-.708-.94-.708-1.793s.448-1.273.607-1.446c.159-.173.346-.217.462-.217l.332.006c.106.005.249-.04.39.298.144.347.491 1.2.534 1.287.043.087.072.188.014.304-.058.116-.087.188-.173.289l-.26.304c-.087.086-.177.18-.076.354.101.174.449.741.964 1.201.662.591 1.221.774 1.394.86s.274.072.376-.043c.101-.116.433-.506.549-.68.116-.173.231-.145.39-.087s1.011.477 1.184.564.289.13.332.202c.045.072.045.419-.1.824zM12 2C6.477 2 2 6.477 2 12c0 1.89.525 3.66 1.438 5.168L2 22l4.978-1.418A9.955 9.955 0 0012 22c5.523 0 10-4.477 10-10S17.523 2 12 2z"/></svg>"""
SVG_MAPS = """<svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z" fill="#EA4335"/><circle cx="12" cy="9" r="2.6" fill="#FFFFFF"/></svg>"""
SVG_EMPRESA = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="2" width="16" height="20" rx="2"/><path d="M9 22v-4h6v4M8 6h.01M16 6h.01M12 6h.01M12 10h.01M12 14h.01M16 10h.01M16 14h.01M8 10h.01M8 14h.01"/></svg>"""
SVG_USER = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>"""
SVG_PHONE = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>"""
SVG_BRIEFCASE = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/></svg>"""
SVG_PIN = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>"""

def query_df(sql: str, params=None) -> pd.DataFrame:
    with duckdb.connect(database=":memory:") as con_local:
        con_local.execute("SET memory_limit='450MB';")
        con_local.execute("SET threads=2;")
        if params:
            return con_local.execute(sql, params).df()
        return con_local.execute(sql).df()

def query_scalar(sql: str, params=None):
    with duckdb.connect(database=":memory:") as con_local:
        con_local.execute("SET memory_limit='450MB';")
        con_local.execute("SET threads=2;")
        if params:
            return con_local.execute(sql, params).fetchone()[0]
        return con_local.execute(sql).fetchone()[0]

CENTROIDES_BAIRROS_RJ = {
    "SANTA CRUZ": (-22.9197, -43.6852),
    "CAMPO GRANDE": (-22.9035, -43.5591),
    "BANGU": (-22.8758, -43.4658),
    "REALENGO": (-22.8772, -43.4314),
    "PADRE MIGUEL": (-22.8756, -43.4481),
    "PACIENCIA": (-22.9225, -43.6331),
    "SEPETIBA": (-22.9694, -43.7042),
    "GUARATIBA": (-22.9897, -43.5975),
    "PEDRA DE GUARATIBA": (-23.0031, -43.6386),
    "RECREIO DOS BANDEIRANTES": (-23.0211, -43.4683),
    "BARRA DA TIJUCA": (-23.0004, -43.3659),
    "JACAREPAGUA": (-22.9469, -43.3608),
    "TAQUARA": (-22.9231, -43.3742),
    "FREGUESIA (JACAREPAGUA)": (-22.9419, -43.3392),
    "MADUREIRA": (-22.8753, -43.3375),
    "IRAJA": (-22.8339, -43.3264),
    "PENHA": (-22.8422, -43.2775),
    "BONSUCESSO": (-22.8639, -43.2553),
    "MEIER": (-22.9019, -43.2797),
    "TIJUCA": (-22.9289, -43.2361),
    "VILA ISABEL": (-22.9161, -43.2469),
    "COPACABANA": (-22.9711, -43.1822),
    "BOTAFOGO": (-22.9511, -43.1808),
    "FLAMENGO": (-22.9333, -43.1753),
    "IPANEMA": (-22.9836, -43.2044),
    "LEBLON": (-22.9844, -43.2231),
    "ILHA DO GOVERNADOR": (-22.8117, -43.2094),
}

@st.cache_data(ttl=3600)
def listar_municipios():
    df_mun = query_df(f"""
        SELECT cidade, COUNT(*) AS qtd
        FROM '{ARQUIVO_PARQUET}'
        WHERE cidade IS NOT NULL
        GROUP BY cidade
        ORDER BY qtd DESC
    """)
    lista = list(zip(df_mun['cidade'], df_mun['qtd']))
    rj = [item for item in lista if item[0] == "RIO DE JANEIRO"]
    outros = [item for item in lista if item[0] != "RIO DE JANEIRO"]
    return rj + outros

@st.cache_data(ttl=3600)
def listar_bairros(cidade):
    df_b = query_df(f"""
        SELECT bairro, COUNT(*) AS qtd
        FROM '{ARQUIVO_PARQUET}'
        WHERE cidade = ? AND bairro IS NOT NULL
        GROUP BY bairro
        ORDER BY qtd DESC
    """, [cidade])
    return list(zip(df_b['bairro'], df_b['qtd']))

@st.cache_data(ttl=3600)
def listar_opcoes_distintas(coluna, cidade, bairro):
    where_bairro = "AND bairro = ?" if bairro != "Todos" else ""
    params = [cidade, bairro] if bairro != "Todos" else [cidade]
    df_op = query_df(f"""
        SELECT DISTINCT {coluna} AS val
        FROM '{ARQUIVO_PARQUET}'
        WHERE cidade = ? {where_bairro} AND {coluna} IS NOT NULL
        ORDER BY 1
    """, params)
    return df_op['val'].tolist()

# --- BARRA DE FILTROS COMPACTA (PC E CELULAR) ---
with st.container(border=True):
    col1, col2, col_st, col_rec = st.columns([1.8, 1.8, 1.5, 1.5])
    with col1:
        municipios_qtd = listar_municipios()
        opcoes_cidades = [f"{c} ({q:,})".replace(",", ".") for c, q in municipios_qtd]
        cidade_label = st.selectbox("Município", options=opcoes_cidades)
        cidade_selecionada = cidade_label.rsplit(" (", 1)[0]
    with col2:
        bairros_qtd = listar_bairros(cidade_selecionada)
        opcoes_bairros = ["Todos"] + [f"{b} ({q:,})".replace(",", ".") for b, q in bairros_qtd]
        bairro_label = st.selectbox("Bairro", options=opcoes_bairros)
        bairro_selecionado = bairro_label.rsplit(" (", 1)[0] if bairro_label != "Todos" else "Todos"
    with col_st:
        filtro_contato = st.selectbox(
            "Status de Contato",
            [
                "Todos",
                "Apenas Não Contatados",
                "Retornos Pendentes (Hoje/Atrasados)",
                "Apenas Já Contatados"
            ]
        )
    with col_rec:
        filtro_abertura = st.selectbox(
            "Recém-Abertas",
            [
                "Todas as Datas",
                "Últimos 30 dias",
                "Últimos 60 dias",
                "Últimos 90 dias",
                "Últimos 6 meses",
                "Abertas este ano"
            ]
        )

    col_rua, col_busca = st.columns(2)
    with col_rua:
        busca_logradouro = st.text_input(
            "Filtrar por Rua / Logradouro (ex.: Felipe Cardoso, Av Brasil)",
            placeholder="Digite o nome da rua para atuação em campo..."
        ).strip()
    with col_busca:
        busca_texto = st.text_input(
            "Busca Rápida (Empresa, Sócio ou CNPJ)",
            placeholder="Digite nome, sócio ou número de CNPJ..."
        ).strip()

    col_chk1, col_chk2, col_raio, col_ord = st.columns([1.5, 1.6, 1.4, 1.5])
    with col_chk1:
        somente_celular = st.checkbox("Somente Celular / WhatsApp", value=False)
    with col_chk2:
        somente_com_socio = st.checkbox("Somente com Sócio Identificado", value=False)
    with col_raio:
        raio_km_label = st.selectbox(
            "Perto de Mim (Raio)",
            ["Desativado", "0.5 km (500m)", "1 km", "2 km", "5 km", "10 km"]
        )
    with col_ord:
        ordenacao_escolhida = st.selectbox(
            "Ordenar lista por",
            ["Maior Score (Potencial)", "Endereço / Rua (A-Z)", "Mais Recentes Primeiro", "Mais Próximos (GPS)"]
        )

    # Painel de Localização GPS quando o filtro "Perto de Mim" está ativo
    raio_km_valor = None
    if raio_km_label != "Desativado":
        raio_km_valor = float(raio_km_label.split(" ")[0])
        c_gps1, c_gps2, c_gps3 = st.columns([1.5, 1.2, 1.2])
        with c_gps1:
            st.caption("Clique abaixo para capturar o GPS do seu celular/navegador ou informe as coordenadas:")
            components.html("""
                <button onclick="capturarGPS()" style="
                    background-color:#0F62FE; color:white; border:none; padding:8px 14px;
                    border-radius:6px; font-weight:600; font-size:13px; cursor:pointer; width:100%;
                ">📍 Usar Minha Localização Atual (GPS)</button>
                <script>
                function capturarGPS() {
                    if (!navigator.geolocation) {
                        alert("Seu navegador não suporta geolocalização.");
                        return;
                    }
                    navigator.geolocation.getCurrentPosition(
                        function(pos) {
                            const url = new URL(window.parent.location.href);
                            url.searchParams.set("gps_lat", pos.coords.latitude.toFixed(6));
                            url.searchParams.set("gps_lon", pos.coords.longitude.toFixed(6));
                            window.parent.location.href = url.toString();
                        },
                        function(err) {
                            alert("Permita o acesso à localização no navegador para buscar empresas perto de você.");
                        },
                        { enableHighAccuracy: true, timeout: 10000 }
                    );
                }
                </script>
            """, height=44)
        with c_gps2:
            lat_ref_padrao = (
                st.session_state["gps_lat"]
                if st.session_state["gps_lat"] is not None
                else (CENTROIDES_BAIRROS_RJ.get(bairro_selecionado, (-22.9197, -43.6852))[0])
            )
            lat_usuario_input = st.number_input("Latitude de Referência", value=float(lat_ref_padrao), format="%.6f")
        with c_gps3:
            lon_ref_padrao = (
                st.session_state["gps_lon"]
                if st.session_state["gps_lon"] is not None
                else (CENTROIDES_BAIRROS_RJ.get(bairro_selecionado, (-22.9197, -43.6852))[1])
            )
            lon_usuario_input = st.number_input("Longitude de Referência", value=float(lon_ref_padrao), format="%.6f")

    with st.expander("Filtros Avançados (Grupo Econômico, Sócio Multi-CNPJ, Porte, Natureza, Idade, Capital e CNAE)", expanded=False):
        col_grp_adv, col3, col4 = st.columns([1.4, 1, 1])
        with col_grp_adv:
            filtro_grupo_economico = st.selectbox(
                "Grupo Econômico / Multi-CNPJ",
                [
                    "Todas as empresas",
                    "Grupo Econômico (Matriz / Filiais - Raiz CNPJ)",
                    "Sócio-Administrador com 2+ Empresas (Multi-CNPJ)",
                    "Ambos (Raiz CNPJ ou Sócio Multi-CNPJ)"
                ]
            )
        with col3:
            classificacao_selecionada = st.selectbox(
                "Porte / Regime",
                ["Todas"] + listar_opcoes_distintas("classificacao", cidade_selecionada, bairro_selecionado)
            )
        with col4:
            natureza_selecionada = st.selectbox(
                "Natureza Jurídica",
                ["Todas"] + listar_opcoes_distintas("natureza_juridica", cidade_selecionada, bairro_selecionado)
            )

        col5, col6, col7 = st.columns(3)
        with col5:
            idade_selecionada = st.selectbox(
                "Idade da Empresa",
                ["Todas"] + listar_opcoes_distintas("faixa_idade", cidade_selecionada, bairro_selecionado)
            )
        with col6:
            capital_selecionado = st.selectbox(
                "Faixa de Capital Social",
                ["Todas"] + listar_opcoes_distintas("faixa_capital", cidade_selecionada, bairro_selecionado)
            )
        with col7:
            atividade_selecionada = st.selectbox(
                "Atividade Principal (CNAE)",
                ["Todas"] + listar_opcoes_distintas("atividade_principal", cidade_selecionada, bairro_selecionado)
            )

# Alerta explicativo sempre que o filtro por Sócio Multi-CNPJ estiver ativo
if "Sócio" in filtro_grupo_economico:
    st.warning(
        "**Nota sobre identificação por Sócio-Administrador:** Como os dados públicos da Receita Federal não exibem o CPF completo, "
        "o vínculo por sócio é feito pelo **nome exato**. Nomes comuns podem incluir **homônimos** (pessoas diferentes com o mesmo nome). "
        "Para vínculo societário 100% comprovado, utilize a opção **Grupo Econômico (Matriz / Filiais - Raiz CNPJ)**."
    )

chave_filtro_atual = (
    cidade_selecionada, bairro_selecionado, classificacao_selecionada,
    natureza_selecionada, idade_selecionada, capital_selecionado,
    atividade_selecionada, filtro_contato, busca_logradouro, busca_texto,
    filtro_abertura, somente_celular, somente_com_socio, raio_km_label,
    ordenacao_escolhida, filtro_grupo_economico
)
if st.session_state.get("ultimo_filtro") != chave_filtro_atual:
    st.session_state["ponto_clicado"] = None
    st.session_state["cnpj_selecionado_tabela"] = None
    st.session_state["ultimo_filtro"] = chave_filtro_atual

condicoes = ["cidade = ?"]
params = [cidade_selecionada]

if bairro_selecionado != "Todos" and raio_km_valor is None:
    condicoes.append("bairro = ?")
    params.append(bairro_selecionado)
if busca_logradouro:
    condicoes.append("endereco ILIKE ?")
    params.append(f"%{busca_logradouro}%")
if busca_texto:
    condicoes.append("(nome_exibicao ILIKE ? OR socio_administrador ILIKE ? OR cnpj ILIKE ?)")
    termo_like = f"%{busca_texto}%"
    params.extend([termo_like, termo_like, termo_like])
if classificacao_selecionada != "Todas":
    condicoes.append("classificacao = ?")
    params.append(classificacao_selecionada)
if natureza_selecionada != "Todas":
    condicoes.append("natureza_juridica = ?")
    params.append(natureza_selecionada)
if idade_selecionada != "Todas":
    condicoes.append("faixa_idade = ?")
    params.append(idade_selecionada)
if capital_selecionado != "Todas":
    condicoes.append("faixa_capital = ?")
    params.append(capital_selecionado)
if atividade_selecionada != "Todas":
    condicoes.append("atividade_principal = ?")
    params.append(atividade_selecionada)

if filtro_abertura != "Todas as Datas":
    mapa_dias_abertura = {
        "Últimos 30 dias": "CURRENT_DATE - INTERVAL 30 DAY",
        "Últimos 60 dias": "CURRENT_DATE - INTERVAL 60 DAY",
        "Últimos 90 dias": "CURRENT_DATE - INTERVAL 90 DAY",
        "Últimos 6 meses": "CURRENT_DATE - INTERVAL 180 DAY",
        "Abertas este ano": f"DATE '{date.today().year}-01-01'",
    }
    limite_dt_sql = mapa_dias_abertura[filtro_abertura]
    condicoes.append(f"TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') >= {limite_dt_sql}")

if somente_celular:
    condicoes.append("REGEXP_MATCHES(REGEXP_REPLACE(CAST(telefone_contato AS VARCHAR), '[^0-9]', '', 'g'), '^[0-9]{2}9[0-9]{8}$')")

if somente_com_socio:
    condicoes.append("socio_administrador IS NOT NULL AND TRIM(socio_administrador) != '' AND LOWER(socio_administrador) NOT LIKE '%não%'")

# Filtro avançado de Grupo Econômico (Raiz CNPJ) e/ou Sócio Multi-CNPJ
cond_raiz_multi = f"""
    SPLIT_PART(cnpj, '/', 1) IN (
        SELECT SPLIT_PART(cnpj, '/', 1)
        FROM '{ARQUIVO_PARQUET}'
        WHERE LENGTH(SPLIT_PART(cnpj, '/', 1)) >= 8
        GROUP BY 1
        HAVING COUNT(*) >= 2
    )
"""
cond_socio_multi = f"""
    (
        socio_administrador IS NOT NULL
        AND TRIM(socio_administrador) != ''
        AND LOWER(socio_administrador) NOT LIKE '%não%'
        AND REPLACE(socio_administrador, '.', '') IN (
            SELECT REPLACE(socio_administrador, '.', '')
            FROM '{ARQUIVO_PARQUET}'
            WHERE socio_administrador IS NOT NULL
              AND TRIM(socio_administrador) != ''
              AND LOWER(socio_administrador) NOT LIKE '%não%'
            GROUP BY 1
            HAVING COUNT(*) >= 2
        )
    )
"""

if filtro_grupo_economico == "Grupo Econômico (Matriz / Filiais - Raiz CNPJ)":
    condicoes.append(cond_raiz_multi)
elif filtro_grupo_economico == "Sócio-Administrador com 2+ Empresas (Multi-CNPJ)":
    condicoes.append(cond_socio_multi)
elif filtro_grupo_economico == "Ambos (Raiz CNPJ ou Sócio Multi-CNPJ)":
    condicoes.append(f"({cond_raiz_multi} OR {cond_socio_multi})")

cnpjs_contatados_lista = df_contatos["cnpj"].dropna().unique().tolist()
hoje_date = date.today()

def retorno_vencido_ou_hoje(dt_str: str) -> bool:
    if not dt_str or str(dt_str).strip() in ("", "-"):
        return False
    try:
        d = datetime.strptime(str(dt_str).strip(), "%d/%m/%Y").date()
        return d <= hoje_date
    except ValueError:
        return False

cnpjs_retorno_pendente = df_contatos[
    df_contatos["data_retorno"].apply(retorno_vencido_ou_hoje)
]["cnpj"].dropna().unique().tolist()

if filtro_contato == "Apenas Já Contatados":
    if cnpjs_contatados_lista:
        placeholders = ",".join(["?"] * len(cnpjs_contatados_lista))
        condicoes.append(f"cnpj IN ({placeholders})")
        params.extend(cnpjs_contatados_lista)
    else:
        condicoes.append("1 = 0")
elif filtro_contato == "Apenas Não Contatados" and cnpjs_contatados_lista:
    placeholders = ",".join(["?"] * len(cnpjs_contatados_lista))
    condicoes.append(f"cnpj NOT IN ({placeholders})")
    params.extend(cnpjs_contatados_lista)
elif filtro_contato == "Retornos Pendentes (Hoje/Atrasados)":
    if cnpjs_retorno_pendente:
        placeholders = ",".join(["?"] * len(cnpjs_retorno_pendente))
        condicoes.append(f"cnpj IN ({placeholders})")
        params.extend(cnpjs_retorno_pendente)
    else:
        condicoes.append("1 = 0")

if raio_km_valor is not None:
    expr_distancia_km = f"""
        (6371.0 * ACOS(LEAST(1.0, GREATEST(-1.0,
            COS(RADIANS({lat_usuario_input})) * COS(RADIANS(latitude)) *
            COS(RADIANS(longitude) - RADIANS({lon_usuario_input})) +
            SIN(RADIANS({lat_usuario_input})) * SIN(RADIANS(latitude))
        ))))
    """
    condicoes.append(f"latitude IS NOT NULL AND longitude IS NOT NULL AND {expr_distancia_km} <= {raio_km_valor}")
else:
    expr_distancia_km = "NULL"

expr_score_sql = """
    (
        CASE WHEN REGEXP_MATCHES(REGEXP_REPLACE(CAST(telefone_contato AS VARCHAR), '[^0-9]', '', 'g'), '^[0-9]{2}9[0-9]{8}$') THEN 35 ELSE 0 END +
        CASE
            WHEN TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') >= CURRENT_DATE - INTERVAL 90 DAY THEN 25
            WHEN TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') >= CURRENT_DATE - INTERVAL 365 DAY THEN 15
            ELSE 5
        END +
        CASE
            WHEN classificacao ILIKE '%EPP%' OR classificacao ILIKE '%Pequeno Porte%' THEN 25
            WHEN classificacao ILIKE '%ME%' OR classificacao ILIKE '%Microempresa%' THEN 20
            WHEN classificacao ILIKE '%MEI%' THEN 10
            ELSE 15
        END +
        CASE WHEN socio_administrador IS NOT NULL AND TRIM(socio_administrador) != '' AND LOWER(socio_administrador) NOT LIKE '%não%' THEN 15 ELSE 0 END
    )
"""

if ordenacao_escolhida == "Mais Recentes Primeiro":
    clausula_order = "TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') DESC NULLS LAST, nome_exibicao"
elif ordenacao_escolhida == "Mais Próximos (GPS)" and raio_km_valor is not None:
    clausula_order = "distancia_km ASC NULLS LAST, score_pts DESC"
elif ordenacao_escolhida == "Endereço / Rua (A-Z)":
    clausula_order = "endereco, nome_exibicao"
else:
    clausula_order = "score_pts DESC, nome_exibicao"

clausula_where = " AND ".join(condicoes)
filtro_geo_rj = "latitude BETWEEN -23.5 AND -20.7 AND longitude BETWEEN -45.0 AND -40.9"
expr_lat = "ROUND(latitude, 5)"
expr_lon = "ROUND(longitude, 5)"

total_filtrado = query_scalar(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_where}", params)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Empresas Filtradas", f"{total_filtrado:,}".replace(",", "."))
m2.metric("Total Já Contatados", f"{len(df_contatos):,}".replace(",", "."))
m3.metric("Retornos Hoje/Atrasados", f"{len(cnpjs_retorno_pendente):,}".replace(",", "."))
m4.metric("Fechados / Clientes", f"{int((df_contatos['status'] == 'Fechado / Cliente').sum()):,}".replace(",", "."))

# --- NAVEGAÇÃO EM ABAS COM DESTAQUE VISUAL E ÍCONES MATERIAL ---
aba_operacao, aba_mapa, aba_whatsapp, aba_relatorios = st.tabs([
    ":material/list_alt: Lista & Atendimento",
    ":material/map: Mapa Geográfico",
    ":material/chat: Mensagem WhatsApp",
    ":material/analytics: Exportação & Desempenho"
])

# ==============================================================================
# ABA 2: MAPA GEOGRÁFICO
# ==============================================================================
with aba_mapa:
    LIMITE_PONTOS_MAPA = 500
    pontos_unicos = query_df(f"""
        SELECT
            {expr_lat} AS lat_grp,
            {expr_lon} AS lon_grp,
            COUNT(*) AS qtd_empresas,
            MIN(nome_exibicao) AS exemplo_empresa
        FROM '{ARQUIVO_PARQUET}'
        WHERE {clausula_where} AND {filtro_geo_rj}
        GROUP BY lat_grp, lon_grp
        ORDER BY qtd_empresas DESC
        LIMIT {LIMITE_PONTOS_MAPA}
    """, params)

    st.caption(f"Exibindo **{len(pontos_unicos):,}** locais distintos. Clique em um marcador no mapa para filtrar os CNPJs daquele local na aba Lista & Atendimento.".replace(",", "."))

    if raio_km_valor is not None:
        lat_centro, lon_centro, zoom_inicial = lat_usuario_input, lon_usuario_input, 15
    elif not pontos_unicos.empty:
        lat_centro = float(pontos_unicos['lat_grp'].median())
        lon_centro = float(pontos_unicos['lon_grp'].median())
        zoom_inicial = 15 if busca_logradouro else (14 if bairro_selecionado != "Todos" else 11)
    else:
        lat_centro, lon_centro, zoom_inicial = -22.9068, -43.1729, 10

    mapa = folium.Map(location=[lat_centro, lon_centro], zoom_start=zoom_inicial, tiles="OpenStreetMap")

    if raio_km_valor is not None:
        folium.Marker(
            location=[lat_usuario_input, lon_usuario_input],
            tooltip="Sua posição de referência",
            icon=folium.Icon(color="green", icon="user", prefix="fa")
        ).add_to(mapa)
        folium.Circle(
            location=[lat_usuario_input, lon_usuario_input],
            radius=raio_km_valor * 1000,
            color="#0F62FE",
            fill=True,
            fill_opacity=0.08
        ).add_to(mapa)

    for _, row in pontos_unicos.iterrows():
        qtd = int(row['qtd_empresas'])
        raio = 7 if qtd == 1 else (9 if qtd <= 5 else (11 if qtd <= 20 else 14))
        cor = "#0F62FE" if qtd == 1 else "#d9534f"
        texto_tooltip = (
            f"1 empresa: {row['exemplo_empresa']} (Clique para filtrar)"
            if qtd == 1 else
            f"{qtd} empresas neste ponto (Ex: {row['exemplo_empresa']}) — Clique para filtrar"
        )
        folium.CircleMarker(
            location=[row['lat_grp'], row['lon_grp']],
            radius=raio,
            color="#161616",
            weight=1.2,
            fill=True,
            fill_color=cor,
            fill_opacity=0.85,
            tooltip=texto_tooltip
        ).add_to(mapa)

    retorno_mapa = st_folium(
        mapa,
        use_container_width=True,
        height=520,
        returned_objects=["last_object_clicked"]
    )

    if retorno_mapa and retorno_mapa.get("last_object_clicked"):
        clicado = retorno_mapa["last_object_clicked"]
        novo_ponto = (round(clicado["lat"], 5), round(clicado["lng"], 5))
        if st.session_state["ponto_clicado"] != novo_ponto:
            st.session_state["ponto_clicado"] = novo_ponto
            st.session_state["cnpj_selecionado_tabela"] = None
            st.rerun()

# ==============================================================================
# ABA 1: LISTA DE LEADS & ATENDIMENTO LADO A LADO
# ==============================================================================
with aba_operacao:
    ponto_ativo = st.session_state["ponto_clicado"]

    if ponto_ativo:
        lat_c, lon_c = ponto_ativo
        col_aviso, col_limpar = st.columns([4, 1.2])
        with col_aviso:
            st.info(f"Lista filtrada pelo ponto selecionado no mapa (Lat: {lat_c}, Lon: {lon_c})")
        with col_limpar:
            if st.button("Limpar filtro do mapa", icon=":material/filter_alt_off:", use_container_width=True):
                st.session_state["ponto_clicado"] = None
                st.session_state["cnpj_selecionado_tabela"] = None
                st.rerun()

        clausula_tabela = f"{clausula_where} AND ABS(({expr_lat}) - {lat_c}) < 0.00015 AND ABS(({expr_lon}) - {lon_c}) < 0.00015"
    else:
        clausula_tabela = clausula_where

    total_tabela = query_scalar(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}", params)

    df_previa = query_df(f"""
        SELECT
            cnpj AS "CNPJ",
            nome_exibicao AS "Empresa",
            {expr_score_sql} AS score_pts,
            {expr_distancia_km} AS distancia_km,
            socio_administrador AS "Sócio-Administrador",
            telefone_contato AS "Telefone",
            endereco AS "Endereço Completo",
            data_abertura AS "Abertura",
            atividade_principal AS "Atividade Principal",
            classificacao AS "Porte / Regime",
            natureza_juridica AS "Natureza Jurídica",
            capital_social AS "Capital Social",
            bairro AS "Bairro",
            cidade AS "Município"
        FROM '{ARQUIVO_PARQUET}'
        WHERE {clausula_tabela}
        ORDER BY {clausula_order}
        LIMIT 1000
    """, params)

    if not df_previa.empty:
        nomes_curtos_status = {
            "Contatado - Em Negociação": "Negociação",
            "Contatado - Retornar Depois": "Retornar",
            "Contatado - Sem Interesse": "Sem Interesse",
            "Contatado - Número Inexistente": "Núm. Inválido",
            "Fechado / Cliente": "Fechado",
        }
        mapa_status = {}
        mapa_data = {}
        mapa_retorno = {}
        mapa_obs = {}
        for _, c_row in df_contatos.iterrows():
            st_curto = nomes_curtos_status.get(c_row["status"], c_row["status"])
            mapa_status[c_row["cnpj"]] = st_curto
            dt_bruta = str(c_row["data_contato"]).split(" ")[0]
            mapa_data[c_row["cnpj"]] = dt_bruta[:6] + dt_bruta[8:10] if len(dt_bruta) == 10 else dt_bruta
            ret_bruta = str(c_row["data_retorno"]).strip()
            mapa_retorno[c_row["cnpj"]] = ret_bruta[:6] + ret_bruta[8:10] if len(ret_bruta) == 10 else "-"
            mapa_obs[c_row["cnpj"]] = c_row["observacao"]

        df_previa.insert(2, "Score", df_previa["score_pts"].apply(lambda x: f"{int(x)} pts"))
        df_previa.insert(3, "Status", df_previa["CNPJ"].map(mapa_status).fillna("Pendente"))
        df_previa.insert(4, "Contato", df_previa["CNPJ"].map(mapa_data).fillna("-"))
        df_previa.insert(5, "Retorno", df_previa["CNPJ"].map(mapa_retorno).fillna("-"))
        df_previa.insert(6, "Obs.", df_previa["CNPJ"].map(mapa_obs).fillna(""))

        if raio_km_valor is not None:
            df_previa.insert(7, "Dist.", df_previa["distancia_km"].apply(lambda d: f"{d:.2f} km".replace(".", ",") if pd.notna(d) else "-"))

        df_previa.drop(columns=["score_pts", "distancia_km"], inplace=True)
        col_cnpj = df_previa.pop("CNPJ")
        df_previa.insert(len(df_previa.columns) - 2, "CNPJ", col_cnpj)

    col_tabela, col_atendimento = st.columns([1.45, 1])

    with col_tabela:
        st.subheader(f"Leads ({total_tabela:,})".replace(",", "."))
        st.caption("Selecione a caixa à esquerda de uma linha para abrir o atendimento ao lado.")

        evento_tabela = st.dataframe(
            df_previa,
            use_container_width=True,
            height=420,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="tabela_leads",
            column_config={
                "Empresa": st.column_config.TextColumn("Empresa", width="medium"),
                "Score": st.column_config.TextColumn("Score", width="small"),
                "Status": st.column_config.TextColumn("Status", width="small"),
                "Contato": st.column_config.TextColumn("Contato", width="small"),
                "Retorno": st.column_config.TextColumn("Retorno", width="small"),
                "Obs.": st.column_config.TextColumn("Obs.", width="small"),
                "Dist.": st.column_config.TextColumn("Dist.", width="small"),
                "Sócio-Administrador": st.column_config.TextColumn("Sócio", width="medium"),
                "Telefone": st.column_config.TextColumn("Telefone", width="small"),
                "Endereço Completo": st.column_config.TextColumn("Endereço", width="large"),
                "Abertura": st.column_config.TextColumn("Abertura", width="small"),
            }
        )

        linhas_selecionadas = evento_tabela.selection.rows if evento_tabela and hasattr(evento_tabela, "selection") else []
        if linhas_selecionadas and not df_previa.empty:
            idx_sel = linhas_selecionadas[0]
            if idx_sel < len(df_previa):
                st.session_state["cnpj_selecionado_tabela"] = df_previa.iloc[idx_sel]["CNPJ"]

    with col_atendimento:
        st.subheader("Atendimento & Registro")

        if not df_previa.empty:
            opcoes_leads = [
                f"{row['CNPJ']} | {row['Empresa']} ({row['Telefone']})"
                for _, row in df_previa.iterrows()
            ]

            indice_padrao = 0
            cnpj_alvo = st.session_state.get("cnpj_selecionado_tabela")
            if cnpj_alvo:
                matches = df_previa.index[df_previa["CNPJ"] == cnpj_alvo].tolist()
                if matches:
                    indice_padrao = int(matches[0])

            if st.session_state.get("ultimo_cnpj_sincronizado") != cnpj_alvo:
                st.session_state["select_lead_form"] = opcoes_leads[indice_padrao]
                st.session_state["ultimo_cnpj_sincronizado"] = cnpj_alvo

            lead_escolhido = st.selectbox(
                "Lead ativo:",
                options=opcoes_leads,
                index=indice_padrao,
                key="select_lead_form"
            )

            cnpj_atual_form = lead_escolhido.split(" | ", 1)[0].strip()
            linha_cliente = df_previa[df_previa["CNPJ"] == cnpj_atual_form].iloc[0]

            status_opcoes = [
                "Contatado - Em Negociação",
                "Contatado - Retornar Depois",
                "Contatado - Sem Interesse",
                "Contatado - Número Inexistente",
                "Fechado / Cliente",
                "Remover Marcação (Pendente)"
            ]
            idx_status_padrao = 0
            obs_anterior = ""
            retorno_anterior_date = None
            info_ultimo_contato = "Nenhum contato registrado ainda."

            reg_existente = df_contatos[df_contatos["cnpj"] == cnpj_atual_form]
            if not reg_existente.empty:
                st_salvo = reg_existente.iloc[0]["status"]
                obs_anterior = reg_existente.iloc[0]["observacao"]
                dt_salva = reg_existente.iloc[0]["data_contato"]
                usr_salvo = reg_existente.iloc[0]["usuario"]
                ret_salvo = reg_existente.iloc[0]["data_retorno"]
                info_ultimo_contato = f"Último contato: {dt_salva} por {usr_salvo}"
                if st_salvo in status_opcoes:
                    idx_status_padrao = status_opcoes.index(st_salvo)
                if ret_salvo:
                    try:
                        retorno_anterior_date = datetime.strptime(ret_salvo, "%d/%m/%Y").date()
                    except ValueError:
                        retorno_anterior_date = None

            with st.container(border=True):
                link_wpp = montar_link_whatsapp(
                    linha_cliente["Telefone"],
                    linha_cliente["Empresa"],
                    linha_cliente["Sócio-Administrador"],
                    linha_cliente["Bairro"],
                    linha_cliente["Município"]
                )
                link_maps = montar_link_maps(
                    linha_cliente["Endereço Completo"],
                    linha_cliente["Bairro"],
                    linha_cliente["Município"]
                )

                botao_wpp_html = (
                    f'<a href="{link_wpp}" target="_blank" rel="noopener noreferrer" class="btn-acao-wpp">{SVG_WHATSAPP}<span>WhatsApp</span></a>'
                    if link_wpp else
                    f'<div class="btn-acao-wpp-disabled">{SVG_WHATSAPP}<span>Sem WhatsApp</span></div>'
                )
                botao_maps_html = (
                    f'<a href="{link_maps}" target="_blank" rel="noopener noreferrer" class="btn-acao-maps">{SVG_MAPS}<span>Google Maps</span></a>'
                )

                cartao_html = f"""
                <div style="font-family: sans-serif;">
                    <div class="lead-info-row" style="font-size: 16px; font-weight: 700; color: #0F172A; margin-bottom: 2px;">
                        {SVG_EMPRESA}
                        <span>{linha_cliente['Empresa']}</span>
                    </div>
                    <div style="font-size: 12px; color: #64748B; margin-bottom: 10px; padding-left: 24px;">
                        CNPJ: <b>{linha_cliente['CNPJ']}</b> &nbsp;|&nbsp; Abertura: <b>{linha_cliente['Abertura']}</b> &nbsp;|&nbsp; Score: <b>{linha_cliente['Score']}</b><br>
                        {info_ultimo_contato}
                    </div>
                    <div class="lead-info-row">
                        {SVG_USER}
                        <span><b>Sócio:</b> {linha_cliente['Sócio-Administrador']}</span>
                    </div>
                    <div class="lead-info-row">
                        {SVG_PHONE}
                        <span><b>Telefone:</b> {linha_cliente['Telefone']}</span>
                    </div>
                    <div class="lead-info-row">
                        {SVG_BRIEFCASE}
                        <span><b>Atividade:</b> {linha_cliente['Atividade Principal']}</span>
                    </div>
                    <div class="lead-info-row">
                        {SVG_PIN}
                        <span><b>Endereço:</b> {linha_cliente['Endereço Completo']}</span>
                    </div>
                    <div class="acoes-grid">
                        {botao_wpp_html}
                        {botao_maps_html}
                    </div>
                </div>
                """
                st.markdown(cartao_html, unsafe_allow_html=True)

            # --- RADAR DE SÓCIO-ADMINISTRADOR / GRUPO ECONÔMICO ---
            socio_limpo = str(linha_cliente["Sócio-Administrador"]).replace(".", "").strip()
            raiz_cnpj = str(cnpj_atual_form).split("/")[0].strip()

            cond_grupo = []
            params_grupo = []
            if len(raiz_cnpj) >= 8:
                cond_grupo.append("SPLIT_PART(cnpj, '/', 1) = ?")
                params_grupo.append(raiz_cnpj)
            if socio_limpo and "não" not in socio_limpo.lower() and len(socio_limpo) >= 5:
                cond_grupo.append("REPLACE(socio_administrador, '.', '') = ?")
                params_grupo.append(socio_limpo)

            if cond_grupo:
                expr_tipo_vinculo = (
                    f"CASE WHEN SPLIT_PART(cnpj, '/', 1) = '{raiz_cnpj}' THEN 'Mesma Raiz CNPJ (Matriz/Filial)' ELSE 'Mesmo Nome de Sócio' END"
                    if len(raiz_cnpj) >= 8 else
                    "'Mesmo Nome de Sócio'"
                )
                df_grupo = query_df(f"""
                    SELECT
                        {expr_tipo_vinculo} AS "Vínculo",
                        cnpj AS "CNPJ",
                        nome_exibicao AS "Empresa",
                        bairro AS "Bairro",
                        cidade AS "Município",
                        telefone_contato AS "Telefone",
                        classificacao AS "Porte"
                    FROM '{ARQUIVO_PARQUET}'
                    WHERE cnpj != ? AND ({' OR '.join(cond_grupo)})
                    LIMIT 25
                """, [cnpj_atual_form] + params_grupo)

                if not df_grupo.empty:
                    tem_vinculo_por_nome = (df_grupo["Vínculo"] == "Mesmo Nome de Sócio").any()
                    with st.expander(f"Grupo Econômico / Sócio: +{len(df_grupo)} empresa(s) no RJ", expanded=True):
                        if tem_vinculo_por_nome:
                            st.warning(
                                "Atenção: empresas marcadas como **Mesmo Nome de Sócio** foram localizadas pelo nome exato do sócio-administrador "
                                "(sem CPF na base pública) e podem incluir homônimos. Confira bairro, atividade ou telefone antes de abordar."
                            )
                        st.dataframe(df_grupo, use_container_width=True, hide_index=True)
                        opcoes_grupo = [f"{r['CNPJ']} | {r['Empresa']}" for _, r in df_grupo.iterrows()]
                        emp_grupo_sel = st.selectbox("Selecionar empresa do grupo:", options=opcoes_grupo, key=f"sel_grp_{cnpj_atual_form}")
                        if st.button("Abrir esta empresa no atendimento", key=f"btn_grp_{cnpj_atual_form}", use_container_width=True):
                            cnpj_novo_grp = emp_grupo_sel.split(" | ", 1)[0].strip()
                            st.session_state["cnpj_selecionado_tabela"] = cnpj_novo_grp
                            st.rerun()

            with st.form(key=f"form_contato_{cnpj_atual_form}"):
                status_escolhido = st.selectbox(
                    "Resultado do Contato",
                    options=status_opcoes,
                    index=idx_status_padrao
                )
                agendar_retorno = st.checkbox(
                    "Agendar data de retorno (follow-up)",
                    value=(retorno_anterior_date is not None)
                )
                data_ret_input = st.date_input(
                    "Data do próximo retorno",
                    value=retorno_anterior_date if retorno_anterior_date else date.today(),
                    format="DD/MM/YYYY"
                )
                obs_texto = st.text_area(
                    "Observação",
                    value=obs_anterior,
                    height=80,
                    placeholder="Ex.: Falado com sócio, retornar na quinta-feira..."
                )
                btn_salvar = st.form_submit_button("Salvar Registro", icon=":material/save:", use_container_width=True)

                if btn_salvar:
                    data_ret_str = data_ret_input.strftime("%d/%m/%Y") if agendar_retorno else ""
                    with st.spinner("Salvando na nuvem..."):
                        salvar_contato(
                            cnpj=cnpj_atual_form,
                            empresa=linha_cliente["Empresa"],
                            status=status_escolhido,
                            data_retorno=data_ret_str,
                            observacao=obs_texto,
                            usuario=st.session_state["usuario_atual"]
                        )
                    st.success("Contato registrado com sucesso!")
                    st.rerun()
        else:
            st.info("Nenhum lead encontrado para os filtros selecionados.")

# ==============================================================================
# ABA 3: PARAMETRIZAÇÃO DA MENSAGEM PADRÃO DO WHATSAPP
# ==============================================================================
with aba_whatsapp:
    st.subheader("Configuração de Mensagem Inicial no WhatsApp")
    st.caption("Defina o texto padrão que será preenchido automaticamente ao clicar no botão WhatsApp do atendimento.")

    with st.container(border=True):
        wpp_habilitado_ui = st.toggle(
            "Habilitar mensagem inicial automática ao abrir o WhatsApp",
            value=config_wpp.get("habilitado", True)
        )

        wpp_template_ui = st.text_area(
            "Texto da mensagem inicial",
            value=config_wpp.get("template", MENSAGEM_WPP_PADRAO),
            height=130,
            disabled=not wpp_habilitado_ui,
            help="Use as variáveis {empresa}, {socio}, {bairro} e {cidade} para personalizar cada envio automaticamente."
        )

        st.markdown(
            "**Variáveis disponíveis:** `{empresa}` (Nome da empresa), `{socio}` (Primeiro nome do sócio), "
            "`{bairro}` (Bairro do lead), `{cidade}` (Município do lead)."
        )

        if not df_previa.empty:
            ex_emp = linha_cliente["Empresa"]
            ex_soc = linha_cliente["Sócio-Administrador"]
            ex_bai = linha_cliente["Bairro"]
            ex_cid = linha_cliente["Município"]
        else:
            ex_emp, ex_soc, ex_bai, ex_cid = "PADARIA CENTRAL LTDA", "CARLOS SILVA", "SANTA CRUZ", "RIO DE JANEIRO"

        if wpp_habilitado_ui and wpp_template_ui.strip():
            previa_msg = formatar_mensagem_whatsapp(wpp_template_ui, ex_emp, ex_soc, ex_bai, ex_cid)
            st.info(f"**Prévia da mensagem para {ex_emp}:**\n\n{previa_msg}")
        else:
            st.warning("Função desabilitada: ao clicar em WhatsApp, a conversa abrirá sem texto preenchido.")

        if st.button("Salvar Parametrização do WhatsApp", icon=":material/save:", use_container_width=True):
            with st.spinner("Salvando configuração na nuvem..."):
                salvar_config_whatsapp(wpp_habilitado_ui, wpp_template_ui)
            st.success("Configuração do WhatsApp atualizada e aplicada para toda a equipe!")
            st.rerun()

# ==============================================================================
# ABA 4: EXPORTAÇÃO & DESEMPENHO DO TIME
# ==============================================================================
with aba_relatorios:
    st.subheader("Exportação da Base Filtrada")
    LIMITE_EXPORTACAO = 50000
    if total_tabela > LIMITE_EXPORTACAO:
        st.warning(f"O filtro atual possui {total_tabela:,} registros. Refine por Bairro, Rua ou Atividade para liberar a exportação (limite de 50.000 linhas na nuvem).".replace(",", "."))
    else:
        col_b1, col_b2, _ = st.columns([1.2, 1.2, 2.6])
        with col_b1:
            if st.button(f"Preparar CSV ({total_tabela:,} linhas)".replace(",", "."), icon=":material/table_view:", use_container_width=True):
                df_exp = query_df(f"""
                    SELECT
                        cnpj AS "CNPJ", nome_exibicao AS "Empresa", {expr_score_sql} AS "Score",
                        socio_administrador AS "Sócio-Administrador",
                        telefone_contato AS "Telefone", atividade_principal AS "Atividade Principal",
                        classificacao AS "Porte / Regime", natureza_juridica AS "Natureza Jurídica",
                        data_abertura AS "Data de Abertura", capital_social AS "Capital Social",
                        bairro AS "Bairro", cidade AS "Município", endereco AS "Endereço Completo"
                    FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}
                    ORDER BY {clausula_order}
                """, params)
                if not df_contatos.empty:
                    df_exp = df_exp.merge(
                        df_contatos[["cnpj", "status", "data_contato", "data_retorno", "observacao", "usuario"]],
                        left_on="CNPJ", right_on="cnpj", how="left"
                    ).drop(columns=["cnpj"])
                csv_data = df_exp.to_csv(index=False, sep=';', encoding='utf-8-sig').encode('utf-8-sig')
                del df_exp
                gc.collect()
                st.download_button(
                    label="Baixar Arquivo CSV",
                    data=csv_data,
                    file_name=f"leads_{cidade_selecionada.lower().replace(' ', '_')}.csv",
                    mime="text/csv",
                    icon=":material/download:",
                    use_container_width=True
                )

        with col_b2:
            if total_tabela <= 15000:
                if st.button(f"Preparar Excel ({total_tabela:,} linhas)".replace(",", "."), icon=":material/description:", use_container_width=True):
                    df_exp = query_df(f"""
                        SELECT
                            cnpj AS "CNPJ", nome_exibicao AS "Empresa", {expr_score_sql} AS "Score",
                            socio_administrador AS "Sócio-Administrador",
                            telefone_contato AS "Telefone", atividade_principal AS "Atividade Principal",
                            classificacao AS "Porte / Regime", natureza_juridica AS "Natureza Jurídica",
                            data_abertura AS "Data de Abertura", capital_social AS "Capital Social",
                            bairro AS "Bairro", cidade AS "Município", endereco AS "Endereço Completo"
                        FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}
                        ORDER BY {clausula_order}
                    """, params)
                    if not df_contatos.empty:
                        df_exp = df_exp.merge(
                            df_contatos[["cnpj", "status", "data_contato", "data_retorno", "observacao", "usuario"]],
                            left_on="CNPJ", right_on="cnpj", how="left"
                        ).drop(columns=["cnpj"])
                    buf = io.BytesIO()
                    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
                        df_exp.to_excel(writer, index=False, sheet_name='Leads')
                    del df_exp
                    gc.collect()
                    st.download_button(
                        label="Baixar Arquivo Excel",
                        data=buf.getvalue(),
                        file_name=f"leads_{cidade_selecionada.lower().replace(' ', '_')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        icon=":material/download:",
                        use_container_width=True
                    )
            else:
                st.caption("Excel liberado até 15 mil linhas (use CSV acima disso).")

    st.divider()
    st.subheader("Desempenho da Equipe & Histórico de Contatos")
    if df_contatos.empty:
        st.info("Ainda não há contatos registrados na base.")
    else:
        c_res1, c_res2 = st.columns(2)
        with c_res1:
            st.markdown("**Contatos por Status**")
            df_st_grp = df_contatos["status"].value_counts().reset_index()
            df_st_grp.columns = ["Status", "Quantidade"]
            st.dataframe(df_st_grp, use_container_width=True, hide_index=True)
        with c_res2:
            st.markdown("**Produtividade por Usuário**")
            df_usr_grp = df_contatos["usuario"].value_counts().reset_index()
            df_usr_grp.columns = ["Usuário", "Contatos Realizados"]
            st.dataframe(df_usr_grp, use_container_width=True, hide_index=True)

        st.markdown("**Últimos Contatos Registrados**")
        st.dataframe(
            df_contatos.rename(columns={
                "cnpj": "CNPJ",
                "empresa": "Empresa",
                "status": "Status",
                "data_retorno": "Retorno Agendado",
                "observacao": "Observação",
                "usuario": "Usuário",
                "data_contato": "Data do Contato"
            }),
            use_container_width=True,
            hide_index=True
        )

gc.collect()
