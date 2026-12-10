import os
import io
import gc
import urllib.request
import duckdb
import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium

st.set_page_config(page_title="Mapa de Leads - RJ", layout="wide")

USUARIOS_PERMITIDOS = st.secrets.get("usuarios", {
    "admin": "1234",
    "vendedor1": "rj2026"
})

if "logado" not in st.session_state:
    st.session_state["logado"] = False
if "ponto_clicado" not in st.session_state:
    st.session_state["ponto_clicado"] = None

if not st.session_state["logado"]:
    st.title("Acesso Restrito - Prospecção de Leads")
    with st.form("login_form"):
        usuario = st.text_input("Usuário")
        senha = st.text_input("Senha", type="password")
        submit = st.form_submit_button("Entrar", use_container_width=True)
        
        if submit:
            if usuario in USUARIOS_PERMITIDOS and USUARIOS_PERMITIDOS[usuario] == senha:
                st.session_state["logado"] = True
                st.rerun()
            else:
                st.error("Usuário ou senha incorretos.")
    st.stop()

col_titulo, col_sair = st.columns([6, 1])
with col_titulo:
    st.title("Monitoramento de Leads Ativos - RJ")
with col_sair:
    if st.button("Sair", use_container_width=True):
        st.session_state["logado"] = False
        st.rerun()

ARQUIVO_PARQUET = "leads_rj_completo.parquet"

if not os.path.exists(ARQUIVO_PARQUET):
    url_parquet = st.secrets.get("PARQUET_URL", "")
    hf_token = st.secrets.get("HF_TOKEN", "")
    if url_parquet:
        with st.spinner("Sincronizando base de dados do Estado do RJ..."):
            req = urllib.request.Request(url_parquet)
            if hf_token:
                req.add_header("Authorization", f"Bearer {hf_token}")
            with urllib.request.urlopen(req) as resp, open(ARQUIVO_PARQUET, "wb") as out_file:
                while True:
                    bloco = resp.read(1024 * 1024)
                    if not bloco:
                        break
                    out_file.write(bloco)
    else:
        st.error("Base de dados não encontrada e 'PARQUET_URL' não configurado.")
        st.stop()

@st.cache_resource
def get_conexao():
    con = duckdb.connect(database=":memory:")
    con.execute("SET memory_limit='450MB';")
    con.execute("SET threads=2;")
    return con

con = get_conexao()

# Coordenadas de referência para bairros da capital quando a API devolve o centroide genérico do Centro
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

# --- FILTROS RESPONSIVOS NO CORPO DA PÁGINA ---
with st.expander("Filtros de Segmentação", expanded=True):
    col1, col2 = st.columns(2)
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

# Reseta ponto clicado se os filtros mudarem
chave_filtro_atual = (
    cidade_selecionada, bairro_selecionado, classificacao_selecionada,
    natureza_selecionada, idade_selecionada, capital_selecionado, atividade_selecionada
)
if st.session_state.get("ultimo_filtro") != chave_filtro_atual:
    st.session_state["ponto_clicado"] = None
    st.session_state["ultimo_filtro"] = chave_filtro_atual

# Monta consulta SQL dinâmica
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

clausula_where = " AND ".join(condicoes)
filtro_geo_rj = "latitude BETWEEN -23.5 AND -20.7 AND longitude BETWEEN -45.0 AND -40.9"

# Expressão SQL que corrige coordenadas genéricas do Centro do RJ usando o centroide real do bairro quando necessário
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

# --- AGRUPA POR COORDENADA ÚNICA (1 PINO POR LOCAL DISTINTO) ---
LIMITE_PONTOS_MAPA = 500
pontos_unicos = con.execute(f"""
    SELECT
        {expr_lat} AS lat_grp,
        {expr_lon} AS lon_grp,
        COUNT(*) AS qtd_empresas,
        MIN(nome_exibicao) AS exemplo_empresa,
        MIN(endereco) AS exemplo_endereco
    FROM '{ARQUIVO_PARQUET}'
    WHERE {clausula_where} AND {filtro_geo_rj}
    GROUP BY lat_grp, lon_grp
    ORDER BY qtd_empresas DESC
    LIMIT {LIMITE_PONTOS_MAPA}
""", params).df()

m1, m2 = st.columns(2)
m1.metric("Total de Empresas Filtradas", f"{total_filtrado:,}".replace(",", "."))
m2.metric("Locais Distintos no Mapa", f"{len(pontos_unicos):,}".replace(",", "."))

st.caption("Cada ponto no mapa agrupa todas as empresas daquela coordenada. **Clique em um ponto no mapa** para filtrar apenas os CNPJs daquele local na planilha abaixo.")

# --- CONSTRUÇÃO DO MAPA INTERATIVO ---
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

# Captura o clique no pino do mapa
retorno_mapa = st_folium(
    mapa,
    use_container_width=True,
    height=480,
    returned_objects=["last_object_clicked"]
)

if retorno_mapa and retorno_mapa.get("last_object_clicked"):
    clicado = retorno_mapa["last_object_clicked"]
    novo_ponto = (round(clicado["lat"], 5), round(clicado["lng"], 5))
    if st.session_state["ponto_clicado"] != novo_ponto:
        st.session_state["ponto_clicado"] = novo_ponto
        st.rerun()

# --- FILTRA A PLANILHA PELO PONTO CLICADO NO MAPA (SE HOUVER) ---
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
            st.rerun()

    clausula_tabela = f"{clausula_where} AND ABS(({expr_lat}) - {lat_c}) < 0.00015 AND ABS(({expr_lon}) - {lon_c}) < 0.00015"
else:
    clausula_tabela = clausula_where

total_tabela = con.execute(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}", params).fetchone()[0]
st.subheader(f"Base de Leads Filtrados ({total_tabela:,} registros)".replace(",", "."))

LIMITE_EXPORTACAO = 50000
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

st.dataframe(df_previa, use_container_width=True, hide_index=True)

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
