import os
import re
import io
import gc
import time
import hmac
import hashlib
from datetime import datetime, date
import urllib.request
import urllib.parse
import duckdb
import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
from huggingface_hub import HfApi, hf_hub_download

st.set_page_config(page_title="Prospecção de Leads - RJ", layout="wide")

st.markdown("""
<style>
    /* Fundo geral suave e cabeçalho estilizado */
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
    /* Abas mais destacadas */
    button[data-baseweb="tab"] {
        background-color: #E2E8F0;
        border-radius: 8px 8px 0 0;
        padding: 8px 16px;
        margin-right: 4px;
        font-weight: 600;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        background-color: #0F62FE !important;
        color: #FFFFFF !important;
    }
    /* Botões principais */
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
    if st.button("Sair", use_container_width=True):
        st.session_state["logado"] = False
        st.session_state["usuario_atual"] = ""
        if "sessao" in st.query_params:
            del st.query_params["sessao"]
        st.rerun()

ARQUIVO_PARQUET = "leads_rj_completo.parquet"
ARQUIVO_CONTATOS = "contatos_leads.csv"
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

df_contatos = carregar_contatos()

def montar_link_whatsapp(telefone_str: str, empresa: str, socio: str) -> str:
    digitos = re.sub(r"\D", "", str(telefone_str))
    if len(digitos) in (10, 11):
        digitos = "55" + digitos
    if len(digitos) < 12:
        return ""
    primeiro_nome = str(socio).replace(".", "").strip().split(" ")[0].title() if socio and "não" not in str(socio).lower() else ""
    saudacao = f"Olá {primeiro_nome}, tudo bem?" if primeiro_nome else "Olá, tudo bem?"
    msg = urllib.parse.quote(f"{saudacao} Gostaria de falar com o responsável pela {empresa}.")
    return f"https://wa.me/{digitos}?text={msg}"

def montar_link_maps(endereco: str, bairro: str, cidade: str) -> str:
    busca = urllib.parse.quote(f"{endereco}, {bairro}, {cidade} - RJ")
    return f"https://www.google.com/maps/search/?api=1&query={busca}"

@st.cache_resource
def get_conexao():
    con = duckdb.connect(database=":memory:")
    con.execute("SET memory_limit='450MB';")
    con.execute("SET threads=2
