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

# --- FILTROS RESPONSIVOS NO CORPO DA PÁGINA (FUNCIONA NO CELULAR E NO PC) ---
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

total_filtrado, total_com_coords = con.execute(f"""
    SELECT
        COUNT(*),
        COUNT(CASE WHEN {filtro_geo_rj} THEN 1 END)
    FROM '{ARQUIVO_PARQUET}'
    WHERE {clausula_where}
""", params).fetchone()

m1, m2 = st.columns(2)
m1.metric("Total de Empresas Filtradas", f"{total_filtrado:,}".replace(",", "."))
m2.metric("Mapeadas no Estado do RJ", f"{total_com_coords:,}".replace(",", "."))

# Busca até 500 pontos no mapa com micro-deslocamento determinístico para CEPs iguais não se sobreporem
LIMITE_MAPA = 500
leads_para_plotar = con.execute(f"""
    SELECT
        cnpj, nome_exibicao, socio_administrador, telefone_contato,
        atividade_principal, classificacao, natureza_juridica,
        data_abertura, faixa_idade, capital_social, endereco,
        latitude + ((CAST(HASH(cnpj) % 1000 AS INTEGER) - 500) * 0.0000004) AS lat_plot,
         longitude + ((CAST(HASH(cnpj || 'x') % 1000 AS INTEGER) - 500) * 0.0000004) AS lon_plot
    FROM '{ARQUIVO_PARQUET}'
    WHERE {clausula_where} AND {filtro_geo_rj}
    LIMIT {LIMITE_MAPA}
""", params).df()

if total_com_coords > LIMITE_MAPA:
    st.caption(
        f"Exibindo amostra de **{LIMITE_MAPA:,}** pontos no mapa para estabilidade na nuvem. "
        f"Filtre por Bairro ou CNAE para visualizar locais específicos."
    )

# --- CONSTRUÇÃO DO MAPA ---
if not leads_para_plotar.empty:
    lat_centro = float(leads_para_plotar['lat_plot'].median())
    lon_centro = float(leads_para_plotar['lon_plot'].median())
    zoom_inicial = 14 if bairro_selecionado != "Todos" else 11
else:
    lat_centro, lon_centro, zoom_inicial = -22.9068, -43.1729, 10

mapa = folium.Map(location=[lat_centro, lon_centro], zoom_start=zoom_inicial, tiles="OpenStreetMap")

for _, row in leads_para_plotar.iterrows():
    info_popup = (
        f"<div style='font-family: Arial, sans-serif; font-size: 13px; line-height: 1.4;'>"
        f"<b style='font-size: 14px; color: #1f77b4;'>{row['nome_exibicao']}</b><br>"
        f"<span style='color: #555;'>CNPJ: {row['cnpj']}</span><hr style='margin: 6px 0;'>"
        f"<b>Sócio-Administrador:</b> {row['socio_administrador']}<br>"
        f"<b>Telefone:</b> {row['telefone_contato']}<br>"
        f"<b>Atividade:</b> {row['atividade_principal']}<br>"
        f"<b>Porte/Regime:</b> {row['classificacao']}<br>"
        f"<b>Natureza Jurídica:</b> {row['natureza_juridica']}<br>"
        f"<b>Abertura:</b> {row['data_abertura']} ({row['faixa_idade']})<br>"
        f"<b>Capital Social:</b> {row['capital_social']}<br>"
        f"<b>Endereço:</b> {row['endereco']}"
        f"</div>"
    )
    
    folium.CircleMarker(
        location=[row['lat_plot'], row['lon_plot']],
        radius=6,
        color="#b52b27",
        weight=1.5,
        fill=True,
        fill_color="#ff4b4b",
        fill_opacity=0.85,
        popup=folium.Popup(info_popup, max_width=320),
        tooltip=f"{row['nome_exibicao']} | {row['socio_administrador']}"
    ).add_to(mapa)

st_folium(mapa, use_container_width=True, height=480, returned_objects=[])

# --- TABELA E EXPORTAÇÃO LEVE (SOB DEMANDA PARA NÃO ESTOURAR RAM) ---
st.divider()
st.subheader("Base de Leads Filtrados")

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
    WHERE {clausula_where}
    LIMIT 1000
""", params).df()

st.dataframe(df_previa, use_container_width=True, hide_index=True)

if total_filtrado > LIMITE_EXPORTACAO:
    st.warning(f"O filtro atual possui {total_filtrado:,} registros. Refine por Bairro ou Atividade para liberar a exportação (limite de 50.000 linhas na nuvem).".replace(",", "."))
else:
    col_b1, col_b2, _ = st.columns([1, 1, 3])
    with col_b1:
        if st.button(f"Preparar CSV ({total_filtrado:,} linhas)".replace(",", "."), use_container_width=True):
            df_exp = con.execute(f"""
                SELECT
                    cnpj AS "CNPJ", nome_exibicao AS "Empresa", socio_administrador AS "Sócio-Administrador",
                    telefone_contato AS "Telefone", atividade_principal AS "Atividade Principal",
                    classificacao AS "Porte / Regime", natureza_juridica AS "Natureza Jurídica",
                    data_abertura AS "Data de Abertura", capital_social AS "Capital Social",
                    bairro AS "Bairro", cidade AS "Município", endereco AS "Endereço Completo"
                FROM '{ARQUIVO_PARQUET}' WHERE {clausula_where}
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
        if total_filtrado <= 15000:
            if st.button(f"Preparar Excel ({total_filtrado:,} linhas)".replace(",", "."), use_container_width=True):
                df_exp = con.execute(f"""
                    SELECT
                        cnpj AS "CNPJ", nome_exibicao AS "Empresa", socio_administrador AS "Sócio-Administrador",
                        telefone_contato AS "Telefone", atividade_principal AS "Atividade Principal",
                        classificacao AS "Porte / Regime", natureza_juridica AS "Natureza Jurídica",
                        data_abertura AS "Data de Abertura", capital_social AS "Capital Social",
                        bairro AS "Bairro", cidade AS "Município", endereco AS "Endereço Completo"
                    FROM '{ARQUIVO_PARQUET}' WHERE {clausula_where}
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
