import os
import io
import urllib.request
import duckdb
import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium

st.set_page_config(page_title="Mapa de Leads - RJ", layout="wide")

# Lê senhas e configurações dos Secrets da nuvem (com fallback local)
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
        submit = st.form_submit_button("Entrar")

        if submit:
            if usuario in USUARIOS_PERMITIDOS and USUARIOS_PERMITIDOS[usuario] == senha:
                st.session_state["logado"] = True
                st.rerun()
            else:
                st.error("Usuário ou senha incorretos.")
    st.stop()

st.sidebar.button("Sair", on_click=lambda: st.session_state.update({"logado": False}))
st.title("Monitoramento de Leads Ativos - Estado do Rio de Janeiro")

ARQUIVO_PARQUET = "leads_rj_completo.parquet"

# Baixa o Parquet do Hugging Face automaticamente se não existir no servidor
if not os.path.exists(ARQUIVO_PARQUET):
    url_parquet = st.secrets.get("PARQUET_URL", "")
    hf_token = st.secrets.get("HF_TOKEN", "")

    if url_parquet:
        with st.spinner("Sincronizando base de dados do Estado do RJ com o servidor (primeira inicialização)..."):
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
        st.error(f"Arquivo '{ARQUIVO_PARQUET}' não encontrado e 'PARQUET_URL' não configurado nos Secrets.")
        st.stop()


@st.cache_resource
def get_conexao():
    return duckdb.connect(database=":memory:")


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


# --- FILTROS NA BARRA LATERAL ---
st.sidebar.header("Filtros de Segmentação")

municipios_qtd = listar_municipios()
opcoes_cidades = [f"{c} ({q:,})".replace(",", ".") for c, q in municipios_qtd]
cidade_label = st.sidebar.selectbox("Município", options=opcoes_cidades)
cidade_selecionada = cidade_label.rsplit(" (", 1)[0]

bairros_qtd = listar_bairros(cidade_selecionada)
opcoes_bairros = ["Todos"] + [f"{b} ({q:,})".replace(",", ".") for b, q in bairros_qtd]
bairro_label = st.sidebar.selectbox("Bairro", options=opcoes_bairros)
bairro_selecionado = bairro_label.rsplit(" (", 1)[0] if bairro_label != "Todos" else "Todos"

classificacao_selecionada = st.sidebar.selectbox(
    "Porte / Regime",
    ["Todas"] + listar_opcoes_distintas("classificacao", cidade_selecionada, bairro_selecionado)
)
natureza_selecionada = st.sidebar.selectbox(
    "Natureza Jurídica",
    ["Todas"] + listar_opcoes_distintas("natureza_juridica", cidade_selecionada, bairro_selecionado)
)
idade_selecionada = st.sidebar.selectbox(
    "Idade da Empresa",
    ["Todas"] + listar_opcoes_distintas("faixa_idade", cidade_selecionada, bairro_selecionado)
)
capital_selecionado = st.sidebar.selectbox(
    "Faixa de Capital Social",
    ["Todas"] + listar_opcoes_distintas("faixa_capital", cidade_selecionada, bairro_selecionado)
)
atividade_selecionada = st.sidebar.selectbox(
    "Atividade Principal (CNAE)",
    ["Todas"] + listar_opcoes_distintas("atividade_principal", cidade_selecionada, bairro_selecionado)
)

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

total_filtrado, total_com_coords = con.execute(f"""
    SELECT COUNT(*), COUNT(latitude)
    FROM '{ARQUIVO_PARQUET}'
    WHERE {clausula_where}
""", params).fetchone()

st.sidebar.divider()
st.sidebar.metric("Total de Empresas Filtradas", f"{total_filtrado:,}".replace(",", "."))
st.sidebar.metric("Com Coordenadas no Mapa", f"{total_com_coords:,}".replace(",", "."))

LIMITE_MAPA = 1000
leads_para_plotar = con.execute(f"""
    SELECT cnpj, nome_exibicao, socio_administrador, telefone_contato,
           atividade_principal, classificacao, natureza_juridica,
           data_abertura, faixa_idade, capital_social, endereco,
           latitude, longitude
    FROM '{ARQUIVO_PARQUET}'
    WHERE {clausula_where} AND latitude IS NOT NULL AND longitude IS NOT NULL
    LIMIT {LIMITE_MAPA}
""", params).df()

if total_com_coords > LIMITE_MAPA:
    st.info(
        f"Exibindo os primeiros **{LIMITE_MAPA:,}** pontos no mapa para preservar a velocidade. "
        f"Refine os filtros laterais ou baixe os **{total_filtrado:,}** registros abaixo."
    )

if not leads_para_plotar.empty:
    lat_centro = leads_para_plotar['latitude'].mean()
    lon_centro = leads_para_plotar['longitude'].mean()
    zoom_inicial = 13 if bairro_selecionado != "Todos" else 11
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
        location=[row['latitude'], row['longitude']],
        radius=7,
        color="#d9534f",
        fill=True,
        fill_color="#ff4b4b",
        fill_opacity=0.85,
        popup=folium.Popup(info_popup, max_width=350),
        tooltip=f"{row['nome_exibicao']} | Sócio: {row['socio_administrador']}"
    ).add_to(mapa)

st_folium(mapa, width=1150, height=550, returned_objects=[])

st.divider()
st.subheader("Base de Leads Filtrados para Prospecção")

df_export = con.execute(f"""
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
    LIMIT 250000
""", params).df()

st.dataframe(df_export.head(5000), use_container_width=True, hide_index=True)

col_btn1, col_btn2, _ = st.columns([1, 1, 4])

with col_btn1:
    csv_bytes = df_export.to_csv(index=False, sep=';', encoding='utf-8-sig').encode('utf-8-sig')
    st.download_button(
        label=f"📥 Baixar CSV ({len(df_export):,} linhas)",
        data=csv_bytes,
        file_name=f"leads_{cidade_selecionada.lower().replace(' ', '_')}.csv",
        mime="text/csv"
    )

with col_btn2:
    buffer_excel = io.BytesIO()
    with pd.ExcelWriter(buffer_excel, engine='openpyxl') as writer:
        df_export.to_excel(writer, index=False, sheet_name='Leads')
    st.download_button(
        label=f"📊 Baixar Excel ({len(df_export):,} linhas)",
        data=buffer_excel.getvalue(),
        file_name=f"leads_{cidade_selecionada.lower().replace(' ', '_')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )