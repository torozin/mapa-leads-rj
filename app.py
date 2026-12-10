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
    con.execute("SET threads=2;")
    return con

con = get_conexao()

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
    df_mun = con.execute(f"""
        SELECT cidade, COUNT(*) AS qtd
        FROM '{ARQUIVO_PARQUET}'
        WHERE cidade IS NOT NULL
        GROUP BY cidade
        ORDER BY qtd DESC
    """).df()
    lista = list(zip(df_mun['cidade'], df_mun['qtd']))
    rj = [item for item in lista if item[0] == "RIO DE JANEIRO"]
    outros = [item for item in lista if item[0] != "RIO DE JANEIRO"]
    return rj + outros

@st.cache_data(ttl=3600)
def listar_bairros(cidade):
    df_b = con.execute(f"""
        SELECT bairro, COUNT(*) AS qtd
        FROM '{ARQUIVO_PARQUET}'
        WHERE cidade = ? AND bairro IS NOT NULL
        GROUP BY bairro
        ORDER BY qtd DESC
    """, [cidade]).df()
    return list(zip(df_b['bairro'], df_b['qtd']))

@st.cache_data(ttl=3600)
def listar_opcoes_distintas(coluna, cidade, bairro):
    where_bairro = "AND bairro = ?" if bairro != "Todos" else ""
    params = [cidade, bairro] if bairro != "Todos" else [cidade]
    df_op = con.execute(f"""
        SELECT DISTINCT {coluna} AS val
        FROM '{ARQUIVO_PARQUET}'
        WHERE cidade = ? {where_bairro} AND {coluna} IS NOT NULL
        ORDER BY 1
    """, params).df()
    return df_op['val'].tolist()

# --- BARRA DE FILTROS COMPACTA (PC E CELULAR) ---
with st.container(border=True):
    col1, col2, col_st = st.columns([2, 2, 1.6])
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

    with st.expander("Filtros Avançados (Porte, Natureza, Idade, Capital e CNAE)", expanded=False):
        col3, col4 = st.columns(2)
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

chave_filtro_atual = (
    cidade_selecionada, bairro_selecionado, classificacao_selecionada,
    natureza_selecionada, idade_selecionada, capital_selecionado,
    atividade_selecionada, filtro_contato, busca_logradouro, busca_texto
)
if st.session_state.get("ultimo_filtro") != chave_filtro_atual:
    st.session_state["ponto_clicado"] = None
    st.session_state["cnpj_selecionado_tabela"] = None
    st.session_state["ultimo_filtro"] = chave_filtro_atual

condicoes = ["cidade = ?"]
params = [cidade_selecionada]

if bairro_selecionado != "Todos":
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

# Lógica de filtro de contatos e follow-ups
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

clausula_where = " AND ".join(condicoes)
filtro_geo_rj = "latitude BETWEEN -23.5 AND -20.7 AND longitude BETWEEN -45.0 AND -40.9"

centro_bairro_fallback = CENTROIDES_BAIRROS_RJ.get(bairro_selecionado)
if cidade_selecionada == "RIO DE JANEIRO" and bairro_selecionado != "Todos" and bairro_selecionado != "CENTRO" and centro_bairro_fallback:
    lat_fb, lon_fb = centro_bairro_fallback
    expr_lat = f"""
        CASE
            WHEN ABS(latitude - (-22.9068)) < 0.015 AND ABS(longitude - (-43.1729)) < 0.015
            THEN {lat_fb} + ((CAST(HASH(SUBSTR(endereco, 1, 25)) % 1000 AS INTEGER) - 500) * 0.000025)
            ELSE ROUND(latitude, 5)
        END
    """
    expr_lon = f"""
        CASE
            WHEN ABS(latitude - (-22.9068)) < 0.015 AND ABS(longitude - (-43.1729)) < 0.015
            THEN {lon_fb} + ((CAST(HASH(SUBSTR(endereco, 1, 25) || 'y') % 1000 AS INTEGER) - 500) * 0.000025)
            ELSE ROUND(longitude, 5)
        END
    """
else:
    expr_lat = "ROUND(latitude, 5)"
    expr_lon = "ROUND(longitude, 5)"

total_filtrado = con.execute(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_where}", params).fetchone()[0]

m1, m2, m3, m4 = st.columns(4)
m1.metric("Empresas Filtradas", f"{total_filtrado:,}".replace(",", "."))
m2.metric("Total Já Contatados", f"{len(df_contatos):,}".replace(",", "."))
m3.metric("Retornos Hoje/Atrasados", f"{len(cnpjs_retorno_pendente):,}".replace(",", "."))
m4.metric("Fechados / Clientes", f"{int((df_contatos['status'] == 'Fechado / Cliente').sum()):,}".replace(",", "."))

# --- NAVEGAÇÃO EM ABAS PARA UX RÁPIDA NO CELULAR E NO PC ---
aba_operacao, aba_mapa, aba_relatorios = st.tabs([
    "📋 Lista & Atendimento",
    "🗺️ Mapa Geográfico",
    "📥 Exportação & Desempenho"
])

# ==============================================================================
# ABA 2: MAPA GEOGRÁFICO (PROCESSADO ANTES PARA REFLETIR CLIQUE NA TABELA)
# ==============================================================================
with aba_mapa:
    LIMITE_PONTOS_MAPA = 500
    pontos_unicos = con.execute(f"""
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
    """, params).df()

    st.caption(f"Exibindo **{len(pontos_unicos):,}** locais distintos. **Clique em um ponto no mapa** para filtrar os CNPJs daquele local na aba Lista & Atendimento.".replace(",", "."))

    if not pontos_unicos.empty:
        lat_centro = float(pontos_unicos['lat_grp'].median())
        lon_centro = float(pontos_unicos['lon_grp'].median())
        zoom_inicial = 15 if busca_logradouro else (14 if bairro_selecionado != "Todos" else 11)
    elif centro_bairro_fallback:
        lat_centro, lon_centro, zoom_inicial = centro_bairro_fallback[0], centro_bairro_fallback[1], 14
    else:
        lat_centro, lon_centro, zoom_inicial = -22.9068, -43.1729, 10

    mapa = folium.Map(location=[lat_centro, lon_centro], zoom_start=zoom_inicial, tiles="OpenStreetMap")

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
            st.info(f"📍 **Lista filtrada pelo ponto clicado no mapa** (Lat: {lat_c}, Lon: {lon_c})")
        with col_limpar:
            if st.button("Limpar filtro do mapa", use_container_width=True):
                st.session_state["ponto_clicado"] = None
                st.session_state["cnpj_selecionado_tabela"] = None
                st.rerun()

        clausula_tabela = f"{clausula_where} AND ABS(({expr_lat}) - {lat_c}) < 0.00015 AND ABS(({expr_lon}) - {lon_c}) < 0.00015"
    else:
        clausula_tabela = clausula_where

    total_tabela = con.execute(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}", params).fetchone()[0]

    df_previa = con.execute(f"""
        SELECT
            cnpj AS "CNPJ",
            nome_exibicao AS "Empresa",
            socio_administrador AS "Sócio-Administrador",
            telefone_contato AS "Telefone",
            endereco AS "Endereço Completo",
            atividade_principal AS "Atividade Principal",
            classificacao AS "Porte / Regime",
            natureza_juridica AS "Natureza Jurídica",
            data_abertura AS "Data de Abertura",
            capital_social AS "Capital Social",
            bairro AS "Bairro",
            cidade AS "Município"
        FROM '{ARQUIVO_PARQUET}'
        WHERE {clausula_tabela}
        ORDER BY endereco, nome_exibicao
        LIMIT 1000
    """, params).df()

    if not df_previa.empty:
        mapa_status = {}
        mapa_data = {}
        mapa_retorno = {}
        mapa_obs = {}
        for _, c_row in df_contatos.iterrows():
            mapa_status[c_row["cnpj"]] = f"✅ {c_row['status']} ({c_row['usuario']})"
            mapa_data[c_row["cnpj"]] = c_row["data_contato"]
            mapa_retorno[c_row["cnpj"]] = c_row["data_retorno"] if c_row["data_retorno"] else "-"
            mapa_obs[c_row["cnpj"]] = c_row["observacao"]

        df_previa.insert(0, "Status Contato", df_previa["CNPJ"].map(mapa_status).fillna("⏳ Pendente"))
        df_previa.insert(1, "Data Contato", df_previa["CNPJ"].map(mapa_data).fillna("-"))
        df_previa.insert(2, "Retorno", df_previa["CNPJ"].map(mapa_retorno).fillna("-"))
        df_previa.insert(3, "Obs. Contato", df_previa["CNPJ"].map(mapa_obs).fillna(""))

    col_tabela, col_atendimento = st.columns([1.45, 1])

    with col_tabela:
        st.subheader(f"Leads ({total_tabela:,})".replace(",", "."))
        st.caption("👆 Toque/clique na caixa à esquerda da linha para abrir o atendimento ao lado (deslize para os lados para ver mais colunas).")

        evento_tabela = st.dataframe(
            df_previa,
            use_container_width=True,
            height=400,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="tabela_leads",
            column_config={
                "Empresa": st.column_config.TextColumn("Empresa", width="medium"),
                "Status Contato": st.column_config.TextColumn("Status", width="medium"),
                "Data Contato": st.column_config.TextColumn("Data Contato", width="small"),
                "Retorno": st.column_config.TextColumn("Retorno", width="small"),
                "Telefone": st.column_config.TextColumn("Telefone", width="medium"),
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
                info_ultimo_contato = f"📅 **Último contato:** {dt_salva} por **{usr_salvo}**"
                if st_salvo in status_opcoes:
                    idx_status_padrao = status_opcoes.index(st_salvo)
                if ret_salvo:
                    try:
                        retorno_anterior_date = datetime.strptime(ret_salvo, "%d/%m/%Y").date()
                    except ValueError:
                        retorno_anterior_date = None

            # Cartão de ação rápida (WhatsApp + Maps + Dados do Lead)
            with st.container(border=True):
                st.markdown(f"**🏢 {linha_cliente['Empresa']}**")
                st.caption(f"CNPJ: `{linha_cliente['CNPJ']}` | {info_ultimo_contato}")
                st.markdown(f"👤 **Sócio:** {linha_cliente['Sócio-Administrador']}")
                st.markdown(f"📞 **Telefone:** {linha_cliente['Telefone']}")
                st.markdown(f"🏷️ **Atividade:** {linha_cliente['Atividade Principal']}")
                st.markdown(f"📍 **Endereço:** {linha_cliente['Endereço Completo']}")

                link_wpp = montar_link_whatsapp(
                    linha_cliente["Telefone"],
                    linha_cliente["Empresa"],
                    linha_cliente["Sócio-Administrador"]
                )
                link_maps = montar_link_maps(
                    linha_cliente["Endereço Completo"],
                    linha_cliente["Bairro"],
                    linha_cliente["Município"]
                )

                btn_c1, btn_c2 = st.columns(2)
                with btn_c1:
                    if link_wpp:
                        st.link_button("💬 Chamar no WhatsApp", link_wpp, use_container_width=True)
                    else:
                        st.button("Sem WhatsApp válido", disabled=True, use_container_width=True)
                with btn_c2:
                    st.link_button("📍 Abrir no Maps", link_maps, use_container_width=True)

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
                btn_salvar = st.form_submit_button("💾 Salvar Registro", use_container_width=True)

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
# ABA 3: EXPORTAÇÃO & DESEMPENHO DO TIME
# ==============================================================================
with aba_relatorios:
    st.subheader("Exportação da Base Filtrada")
    LIMITE_EXPORTACAO = 50000
    if total_tabela > LIMITE_EXPORTACAO:
        st.warning(f"O filtro atual possui {total_tabela:,} registros. Refine por Bairro, Rua ou Atividade para liberar a exportação (limite de 50.000 linhas na nuvem).".replace(",", "."))
    else:
        col_b1, col_b2, _ = st.columns([1.2, 1.2, 2.6])
        with col_b1:
            if st.button(f"Preparar CSV ({total_tabela:,} linhas)".replace(",", "."), use_container_width=True):
                df_exp = con.execute(f"""
                    SELECT
                        cnpj AS "CNPJ", nome_exibicao AS "Empresa", socio_administrador AS "Sócio-Administrador",
                        telefone_contato AS "Telefone", atividade_principal AS "Atividade Principal",
                        classificacao AS "Porte / Regime", natureza_juridica AS "Natureza Jurídica",
                        data_abertura AS "Data de Abertura", capital_social AS "Capital Social",
                        bairro AS "Bairro", cidade AS "Município", endereco AS "Endereço Completo"
                    FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}
                    ORDER BY endereco, nome_exibicao
                """, params).df()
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
                    use_container_width=True
                )

        with col_b2:
            if total_tabela <= 15000:
                if st.button(f"Preparar Excel ({total_tabela:,} linhas)".replace(",", "."), use_container_width=True):
                    df_exp = con.execute(f"""
                        SELECT
                            cnpj AS "CNPJ", nome_exibicao AS "Empresa", socio_administrador AS "Sócio-Administrador",
                            telefone_contato AS "Telefone", atividade_principal AS "Atividade Principal",
                            classificacao AS "Porte / Regime", natureza_juridica AS "Natureza Jurídica",
                            data_abertura AS "Data de Abertura", capital_social AS "Capital Social",
                            bairro AS "Bairro", cidade AS "Município", endereco AS "Endereço Completo"
                        FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}
                        ORDER BY endereco, nome_exibicao
                    """, params).df()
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
