import os
import io
import gc
import time
import hmac
import hashlib
from datetime import datetime
import urllib.request
import duckdb
import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
from huggingface_hub import HfApi, hf_hub_download

st.set_page_config(page_title="Mapa de Leads - RJ", layout="wide")

USUARIOS_PERMITIDOS = st.secrets.get("usuarios", {
    "admin": "1234",
    "vendedor1": "rj2026"
})

CHAVE_SESSAO = st.secrets.get("HF_TOKEN", "chave-interna-leads-rj-2026")
TEMPO_SESSAO_SEGUNDOS = 20 * 60  # Mantém logado por 20 minutos mesmo se o navegador recarregar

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

# Restaura e renova a sessão automaticamente se houver token válido na URL (evita queda no celular/inatividade)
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

col_titulo, col_user, col_sair = st.columns([5, 1.5, 1])
with col_titulo:
    st.title("Monitoramento de Leads Ativos - RJ")
with col_user:
    st.caption(f"Usuário: **{st.session_state['usuario_atual']}** (Sessão ativa)")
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
COLUNAS_CONTATOS = ["cnpj", "empresa", "status", "observacao", "usuario", "data_contato"]

def carregar_contatos():
    if "df_contatos" in st.session_state:
        return st.session_state["df_contatos"]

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

    st.session_state["df_contatos"] = df_c
    return df_c

def salvar_contato(cnpj, empresa, status, observacao, usuario):
    df_c = carregar_contatos().copy()
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    df_c = df_c[df_c["cnpj"] != str(cnpj)]

    if status != "Remover Marcação (Pendente)":
        novo = pd.DataFrame([{
            "cnpj": str(cnpj),
            "empresa": str(empresa),
            "status": str(status),
            "observacao": str(observacao).strip(),
            "usuario": str(usuario),
            "data_contato": agora
        }])
        df_c = pd.concat([novo, df_c], ignore_index=True)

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

# --- FILTROS RESPONSIVOS ---
with st.expander("Filtros de Segmentação", expanded=True):
    col1, col2, col_st = st.columns([2, 2, 1.5])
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
            ["Todos", "Apenas Não Contatados", "Apenas Já Contatados"]
        )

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
    natureza_selecionada, idade_selecionada, capital_selecionado, atividade_selecionada, filtro_contato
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

cnpjs_contatados_lista = df_contatos["cnpj"].dropna().unique().tolist()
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

m1, m2, m3 = st.columns(3)
m1.metric("Empresas Filtradas", f"{total_filtrado:,}".replace(",", "."))
m2.metric("Locais no Mapa", f"{len(pontos_unicos):,}".replace(",", "."))
m3.metric("Total Já Contatados (Geral)", f"{len(df_contatos):,}".replace(",", "."))

st.caption("Cada ponto agrupa as empresas daquela coordenada. **Clique em um ponto no mapa** para filtrar apenas os CNPJs daquele local na planilha abaixo.")

if not pontos_unicos.empty:
    lat_centro = float(pontos_unicos['lat_grp'].median())
    lon_centro = float(pontos_unicos['lon_grp'].median())
    zoom_inicial = 14 if bairro_selecionado != "Todos" else 11
elif centro_bairro_fallback:
    lat_centro, lon_centro, zoom_inicial = centro_bairro_fallback[0], centro_bairro_fallback[1], 14
else:
    lat_centro, lon_centro, zoom_inicial = -22.9068, -43.1729, 10

mapa = folium.Map(location=[lat_centro, lon_centro], zoom_start=zoom_inicial, tiles="OpenStreetMap")

for _, row in pontos_unicos.iterrows():
    qtd = int(row['qtd_empresas'])
    raio = 7 if qtd == 1 else (9 if qtd <= 5 else (11 if qtd <= 20 else 14))
    cor = "#ff4b4b" if qtd == 1 else "#d9534f"
    texto_tooltip = (
        f"1 empresa: {row['exemplo_empresa']} (Clique para filtrar)"
        if qtd == 1 else
        f"{qtd} empresas neste ponto (Ex: {row['exemplo_empresa']}) — Clique para filtrar"
    )
    folium.CircleMarker(
        location=[row['lat_grp'], row['lon_grp']],
        radius=raio,
        color="#8a1c19",
        weight=1.5,
        fill=True,
        fill_color=cor,
        fill_opacity=0.85,
        tooltip=texto_tooltip
    ).add_to(mapa)

retorno_mapa = st_folium(
    mapa,
    use_container_width=True,
    height=440,
    returned_objects=["last_object_clicked"]
)

if retorno_mapa and retorno_mapa.get("last_object_clicked"):
    clicado = retorno_mapa["last_object_clicked"]
    novo_ponto = (round(clicado["lat"], 5), round(clicado["lng"], 5))
    if st.session_state["ponto_clicado"] != novo_ponto:
        st.session_state["ponto_clicado"] = novo_ponto
        st.session_state["cnpj_selecionado_tabela"] = None
        st.rerun()

# --- TABELA INTERATIVA COM DATA DE CONTATO EM DESTAQUE ---
st.divider()
ponto_ativo = st.session_state["ponto_clicado"]

if ponto_ativo:
    lat_c, lon_c = ponto_ativo
    col_aviso, col_limpar = st.columns([4, 1])
    with col_aviso:
        st.info(f"📍 **Planilha filtrada pelo ponto selecionado no mapa** (Lat: {lat_c}, Lon: {lon_c})")
    with col_limpar:
        if st.button("Mostrar todos do bairro", use_container_width=True):
            st.session_state["ponto_clicado"] = None
            st.session_state["cnpj_selecionado_tabela"] = None
            st.rerun()

    clausula_tabela = f"{clausula_where} AND ABS(({expr_lat}) - {lat_c}) < 0.00015 AND ABS(({expr_lon}) - {lon_c}) < 0.00015"
else:
    clausula_tabela = clausula_where

total_tabela = con.execute(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}", params).fetchone()[0]
st.subheader(f"Base de Leads Filtrados ({total_tabela:,} registros)".replace(",", "."))
st.caption("👆 **Toque ou clique em qualquer cliente na tabela abaixo** para preencher automaticamente o formulário de contato logo em seguida.")

df_previa = con.execute(f"""
    SELECT
        cnpj AS "CNPJ",
        nome_exibicao AS "Empresa",
        socio_administrador AS "Sócio-Administrador",
        telefone_contato AS "Telefone",
        atividade_principal AS "Atividade Principal",
        classificacao AS "Porte / Regime",
        natureza_juridica AS "Natureza Jurídica",
        data_abertura AS "Data de Abertura",
        capital_social AS "Capital Social",
        bairro AS "Bairro",
        cidade AS "Município",
        endereco AS "Endereço Completo"
    FROM '{ARQUIVO_PARQUET}'
    WHERE {clausula_tabela}
    LIMIT 1000
""", params).df()

if not df_previa.empty:
    mapa_status = {}
    mapa_data = {}
    mapa_obs = {}
    for _, c_row in df_contatos.iterrows():
        mapa_status[c_row["cnpj"]] = f"✅ {c_row['status']} ({c_row['usuario']})"
        mapa_data[c_row["cnpj"]] = c_row["data_contato"]
        mapa_obs[c_row["cnpj"]] = c_row["observacao"]

    df_previa.insert(0, "Status Contato", df_previa["CNPJ"].map(mapa_status).fillna("⏳ Pendente"))
    df_previa.insert(1, "Data Contato", df_previa["CNPJ"].map(mapa_data).fillna("-"))
    df_previa.insert(2, "Obs. Contato", df_previa["CNPJ"].map(mapa_obs).fillna(""))

evento_tabela = st.dataframe(
    df_previa,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="tabela_leads"
)

linhas_selecionadas = evento_tabela.selection.rows if evento_tabela and hasattr(evento_tabela, "selection") else []
if linhas_selecionadas and not df_previa.empty:
    idx_sel = linhas_selecionadas[0]
    if idx_sel < len(df_previa):
        st.session_state["cnpj_selecionado_tabela"] = df_previa.iloc[idx_sel]["CNPJ"]

# --- FORMULÁRIO SINCRONIZADO COM A TABELA ---
st.divider()
st.subheader("Registrar Contato Realizado")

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
        "Cliente selecionado (clique na tabela acima ou escolha na lista):",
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
    info_ultimo_contato = "Nenhum contato registrado ainda."
    reg_existente = df_contatos[df_contatos["cnpj"] == cnpj_atual_form]
    if not reg_existente.empty:
        st_salvo = reg_existente.iloc[0]["status"]
        obs_anterior = reg_existente.iloc[0]["observacao"]
        dt_salva = reg_existente.iloc[0]["data_contato"]
        usr_salvo = reg_existente.iloc[0]["usuario"]
        info_ultimo_contato = f"📅 **Último contato:** {dt_salva} por **{usr_salvo}** ({st_salvo})"
        if st_salvo in status_opcoes:
            idx_status_padrao = status_opcoes.index(st_salvo)

    with st.container(border=True):
        st.markdown(f"**🏢 {linha_cliente['Empresa']}** (`{linha_cliente['CNPJ']}`)")
        st.caption(info_ultimo_contato)
        c_info1, c_info2 = st.columns(2)
        with c_info1:
            st.markdown(f"👤 **Sócio:** {linha_cliente['Sócio-Administrador']}")
            st.markdown(f"📞 **Telefone:** {linha_cliente['Telefone']}")
        with c_info2:
            st.markdown(f"🏷️ **Porte:** {linha_cliente['Porte / Regime']}")
            st.markdown(f"📍 **Endereço:** {linha_cliente['Endereço Completo']}")

    with st.form(key=f"form_contato_{cnpj_atual_form}"):
        status_escolhido = st.selectbox(
            "Resultado do Contato",
            options=status_opcoes,
            index=idx_status_padrao
        )
        obs_texto = st.text_input(
            "Observação (ex.: Nome de quem atendeu, retorno agendado, proposta enviada)",
            value=obs_anterior
        )
        btn_salvar = st.form_submit_button("💾 Salvar Registro de Contato", use_container_width=True)

        if btn_salvar:
            with st.spinner("Salvando registro na nuvem..."):
                salvar_contato(
                    cnpj=cnpj_atual_form,
                    empresa=linha_cliente["Empresa"],
                    status=status_escolhido,
                    observacao=obs_texto,
                    usuario=st.session_state["usuario_atual"]
                )
            st.success(f"Contato com **{linha_cliente['Empresa']}** salvo com sucesso!")
            st.rerun()

# --- EXPORTAÇÃO LEVE SOB DEMANDA ---
st.divider()
LIMITE_EXPORTACAO = 50000
if total_tabela > LIMITE_EXPORTACAO:
    st.warning(f"O filtro atual possui {total_tabela:,} registros. Refine por Bairro, Atividade ou clique em um ponto no mapa para liberar a exportação (limite de 50.000 linhas na nuvem).".replace(",", "."))
else:
    col_b1, col_b2, _ = st.columns([1, 1, 3])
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
            """, params).df()
            if not df_contatos.empty:
                df_exp = df_exp.merge(
                    df_contatos[["cnpj", "status", "data_contato", "observacao", "usuario"]],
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
                """, params).df()
                if not df_contatos.empty:
                    df_exp = df_exp.merge(
                        df_contatos[["cnpj", "status", "data_contato", "observacao", "usuario"]],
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

gc.collect()
