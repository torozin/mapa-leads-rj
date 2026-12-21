import os
import re
import time
import logging
import unicodedata
import io
import gc
import ipaddress
import base64
import uuid
import urllib.request
import urllib.parse
from datetime import datetime, date, timedelta, timezone
import duckdb
import streamlit as st
import streamlit.components.v1 as components
try:
    import extra_streamlit_components as stx
except Exception:
    stx = None
import pandas as pd
import folium
from streamlit_folium import st_folium
from folium.plugins import MarkerCluster

from auth_db import (
    get_supabase,
    cadastrar_usuario,
    completar_perfil_usuario,
    autenticar_usuario,
    restaurar_sessao,
    reenviar_email_confirmacao,
    solicitar_recuperacao_senha,
    concluir_redefinicao_senha,
    verificar_status_acesso,
    listar_tarefas_usuario,
    salvar_tarefa_usuario,
    remover_tarefa_usuario,
    listar_alertas_busca,
    salvar_alerta_busca,
    remover_alerta_busca,
    listar_cnpjs_excluidos,
    salvar_cnpjs_excluidos,
    limpar_cnpjs_excluidos,
    obter_config_wpp,
    salvar_config_wpp,
    registrar_sessao_unica,
    registrar_acesso,
    obter_sessao_token,
    limpar_sessao_unica,
    avaliar_dispositivo,
    registrar_dispositivo,
    marcar_outros_dispositivos_exigem_codigo,
    solicitar_codigo_2fa,
    verificar_codigo_2fa,
)
from pagamentos_gateway import (
    VALOR_CHEIO_PRO,
    VALOR_MENSAL_PRO,
    PERCENTUAL_DESCONTO,
    valor_mensal_pro,
    promo_vigente,
    iniciar_assinatura_pro,
    sincronizar_status_assinatura_asaas,
    cancelar_assinatura_mantendo_vigencia,
    listar_pagamentos_usuario,
)

st.set_page_config(page_title="TOROZIN - Prospecção de Leads RJ", layout="wide")


def carregar_imagem_base64(caminho: str) -> str:
    if os.path.exists(caminho):
        with open(caminho, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    return ""


SVG_WHATSAPP = """<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="M12.031 6.172c-3.181 0-5.767 2.586-5.768 5.766-.001 1.298.38 2.27 1.019 3.287l-.582 2.128 2.182-.573c.978.58 1.911.928 3.145.929 3.178 0 5.767-2.587 5.768-5.766.001-3.187-2.575-5.77-5.764-5.771zm3.392 8.244c-.144.405-.837.774-1.17.824-.299.045-.677.063-1.092-.069-.252-.08-.575-.187-.988-.365-1.739-.751-2.874-2.502-2.961-2.617-.087-.116-.708-.94-.708-1.793s.448-1.273.607-1.446c.159-.173.346-.217.462-.217l.332.006c.106.005.249-.04.39.298.144.347.491 1.2.534 1.287.043.087.072.188.014.304-.058.116-.087.188-.173.289l-.26.304c-.087.086-.177.18-.076.354.101.174.449.741.964 1.201.662.591 1.221.774 1.394.86s.274.072.376-.043c.101-.116.433-.506.549-.68.116-.173.231-.145.39-.087s1.011.477 1.184.564.289.13.332.202c.045.072.045.419-.1.824zM12 2C6.477 2 2 6.477 2 12c0 1.89.525 3.66 1.438 5.168L2 22l4.978-1.418A9.955 9.955 0 0012 22c5.523 0 10-4.477 10-10S17.523 2 12 2z"/></svg>"""
SVG_MAPS = """<svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z" fill="#EA4335"/><circle cx="12" cy="9" r="2.6" fill="#FFFFFF"/></svg>"""
SVG_EMPRESA = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="2" width="16" height="20" rx="2"/><path d="M9 22v-4h6v4M8 6h.01M16 6h.01M12 6h.01M12 10h.01M12 14h.01M16 10h.01M16 14h.01M8 10h.01M8 14h.01"/></svg>"""
SVG_USER = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>"""
SVG_PHONE = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>"""
SVG_BRIEFCASE = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/></svg>"""
SVG_PIN = """<svg class="lead-info-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>"""

st.markdown("""
<style>
    /* Estabiliza o viewport no mobile para evitar tremor no canvas do st.dataframe ao tocar fora */
    html, body, .stApp {
        overscroll-behavior: none !important;
        overflow-x: clip !important;
    }

    div[data-testid="stDataFrame"] {
        contain: layout style !important;
        transform: translateZ(0) !important;
        will-change: transform !important;
        overscroll-behavior: contain !important;
        touch-action: pan-y !important;
    }

    div[data-testid="stDataFrame"] canvas {
        touch-action: pan-x pan-y !important;
    }
    /* 1. Fundo cinza-azulado com trilha de pegadas vindo do canto inferior direito até a borda do quadro */
    .stApp {
        background-color: #E2E8F0;
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1440 900' preserveAspectRatio='xMidYMid slice'%3E%3Cg fill='%2394A3B8' fill-opacity='0.16'%3E%3Cg transform='translate(1360, 845) rotate(-42)'%3E%3Cellipse cx='0' cy='14' rx='15' ry='12'/%3E%3Cellipse cx='-16' cy='-6' rx='6' ry='8.5'/%3E%3Cellipse cx='-5' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='7' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='16' cy='-4' rx='6' ry='8.5'/%3E%3C/g%3E%3Cg transform='translate(1250, 785) rotate(-52)'%3E%3Cellipse cx='0' cy='14' rx='15' ry='12'/%3E%3Cellipse cx='-16' cy='-6' rx='6' ry='8.5'/%3E%3Cellipse cx='-5' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='7' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='16' cy='-4' rx='6' ry='8.5'/%3E%3C/g%3E%3Cg transform='translate(1180, 685) rotate(-38)'%3E%3Cellipse cx='0' cy='14' rx='15' ry='12'/%3E%3Cellipse cx='-16' cy='-6' rx='6' ry='8.5'/%3E%3Cellipse cx='-5' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='7' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='16' cy='-4' rx='6' ry='8.5'/%3E%3C/g%3E%3Cg transform='translate(1070, 625) rotate(-48)'%3E%3Cellipse cx='0' cy='14' rx='15' ry='12'/%3E%3Cellipse cx='-16' cy='-6' rx='6' ry='8.5'/%3E%3Cellipse cx='-5' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='7' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='16' cy='-4' rx='6' ry='8.5'/%3E%3C/g%3E%3Cg transform='translate(1010, 525) rotate(-35)'%3E%3Cellipse cx='0' cy='14' rx='15' ry='12'/%3E%3Cellipse cx='-16' cy='-6' rx='6' ry='8.5'/%3E%3Cellipse cx='-5' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='7' cy='-13' rx='6' ry='9'/%3E%3Cellipse cx='16' cy='-4' rx='6' ry='8.5'/%3E%3C/g%3E%3C/g%3E%3C/svg%3E");
        background-repeat: no-repeat;
        background-position: right bottom;
        background-size: cover;
        background-attachment: fixed;
    }

    /* Mascote Torozin apoiado na borda superior do quadro */
    .torozin-mascote-topo {
        display: flex;
        justify-content: center;
        margin-top: 0px;
        margin-bottom: -26px;
        position: relative;
        z-index: 20;
    }
    .torozin-mascote-topo img {
        width: 175px;
        max-width: 52%;
        height: auto;
        mix-blend-mode: multiply;
        filter: drop-shadow(0 6px 12px rgba(15, 23, 42, 0.16));
    }

    /* 2. Quadro de Login e Cartões com fundo BRANCO SÓLIDO opaco */
    div[data-testid="stVerticalBlockBorderWrapper"],
    div[data-testid="stVerticalBlock"][style*="border"],
    div[class*="st-emotion-cache"][style*="border"] {
        background-color: #FFFFFF !important;
        border-radius: 14px !important;
        box-shadow: 0 10px 28px rgba(15, 23, 42, 0.12) !important;
        position: relative !important;
        z-index: 10 !important;
    }

    /* 3. Botões de Navegação do Login (Azul = Entrar | Vermelho = Crie sua conta grátis) */
    .st-key-btn_tab_entrar button {
        background-color: #0F62FE !important;
        color: #FFFFFF !important;
        border: 2px solid #0F62FE !important;
        border-radius: 8px !important;
        font-weight: 700 !important;
        font-size: 14.5px !important;
        padding: 10px 12px !important;
        box-shadow: 0 2px 6px rgba(15, 98, 254, 0.3) !important;
    }
    .st-key-btn_tab_entrar button:hover {
        background-color: #0353E9 !important;
        border-color: #0353E9 !important;
    }

    .st-key-btn_tab_cadastrar button {
        background-color: #DC2626 !important;
        color: #FFFFFF !important;
        border: 2px solid #DC2626 !important;
        border-radius: 8px !important;
        font-weight: 700 !important;
        font-size: 14.5px !important;
        padding: 10px 12px !important;
        box-shadow: 0 2px 6px rgba(220, 38, 38, 0.3) !important;
    }
    .st-key-btn_tab_cadastrar button:hover {
        background-color: #B91C1C !important;
        border-color: #B91C1C !important;
    }

    /* Limpar filtros: botão discreto (secondary/outline). O vermelho
       sólido fica reservado só para ações de avanço e conversão. */
    .st-key-btn_limpar_filtros button {
        background-color: #FFFFFF !important;
        color: #20242B !important;
        border: 1.5px solid #CBD5E1 !important;
        border-radius: 8px !important;
        font-weight: 700 !important;
        box-shadow: none !important;
        white-space: normal !important;
    }
    .st-key-btn_limpar_filtros button:hover,
    .st-key-btn_limpar_filtros button:focus-visible {
        background-color: #F1F5F9 !important;
        border-color: #94A3B8 !important;
        color: #20242B !important;
    }

    /* Flags de filtro: desde a rodada 2 usam st.toggle nativo (o mesmo
       switch da visão Mensagem), sem CSS próprio de botão. */

    /* Checkbox restantes: área de toque ampla e sem sobreposição no celular */
    div[data-testid="stCheckbox"] {
        position: relative !important;
        z-index: 5 !important;
        width: 100% !important;
    }
    div[data-testid="stCheckbox"] > label {
        display: flex !important;
        align-items: center !important;
        gap: 10px !important;
        width: 100% !important;
        min-height: 48px !important;
        padding: 10px 12px !important;
        margin: 2px 0 !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 10px !important;
        background: #FFFFFF !important;
        cursor: pointer !important;
        pointer-events: auto !important;
        touch-action: manipulation !important;
        -webkit-tap-highlight-color: transparent !important;
        box-sizing: border-box !important;
    }
    div[data-testid="stCheckbox"] > label > span:first-child {
        flex: 0 0 24px !important;
        width: 24px !important;
        height: 24px !important;
    }
    div[data-testid="stCheckbox"] > label p {
        font-size: 15px !important;
        line-height: 1.25 !important;
        white-space: normal !important;
        overflow-wrap: anywhere !important;
    }
    div[data-testid="stSelectbox"] > div > div {
        min-height: 48px !important;
    }
    /* Sem corte lateral: nenhuma coluna pode forcar largura maior que a tela */
    html, body, .stApp {
        max-width: 100vw !important;
        overflow-x: clip !important;
    }
    .block-container {
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }
    div[data-testid="stHorizontalBlock"] {
        flex-wrap: wrap !important;
        max-width: 100% !important;
    }
    div[data-testid="stColumn"] {
        min-width: 0 !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }
    /* Toque na flag: filhos nao interceptam, o rotulo inteiro alterna */
    div[data-testid="stCheckbox"] > label > * {
        pointer-events: none !important;
    }
    @media (max-width: 768px) {
        .block-container {
            padding-left: 0.6rem !important;
            padding-right: 0.6rem !important;
        }
        /* Rodada 2: NADA de regra global empilhando todas as colunas.
           Cada seção controla a própria quebra (KPIs em grade CSS,
           paginação em grade, kanban 2 por linha, login e atendimento
           empilham por containers quando o aparelho é celular). */
        div[data-testid="stCheckbox"] > label {
            min-height: 56px !important;
            font-size: 16px !important;
        }
        div[data-testid="stMetric"] {
            padding: 10px 12px !important;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.35rem !important;
            overflow-wrap: anywhere !important;
        }
    }

    /* 4. Botão Promocional de Assinatura com Imagem/Selo "50% OFF" integrado */
    .st-key-aba_plano_gerar button,
    .st-key-bloqueio_gerar button {
        background: linear-gradient(135deg, #16A34A 0%, #15803D 100%) !important;
        color: #FFFFFF !important;
        border: 2px solid #14532D !important;
        border-radius: 10px !important;
        font-weight: 800 !important;
        font-size: 16px !important;
        padding: 14px 20px 14px 108px !important;
        min-height: 56px !important;
        position: relative !important;
        box-shadow: 0 6px 18px rgba(22, 163, 74, 0.35) !important;
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='92' height='40' viewBox='0 0 92 40'%3E%3Crect x='2' y='4' width='88' height='32' rx='8' fill='%23FACC15' stroke='%23CA8A04' stroke-width='2'/%3E%3Ctext x='46' y='25' font-family='Arial, sans-serif' font-size='14' font-weight='900' fill='%23713F12' text-anchor='middle'%3E50%25 OFF%3C/text%3E%3C/svg%3E"), linear-gradient(135deg, #16A34A 0%, #15803D 100%) !important;
        background-repeat: no-repeat, no-repeat !important;
        background-position: 10px center, center !important;
        transition: transform 0.12s ease, box-shadow 0.12s ease !important;
    }
    .st-key-aba_plano_gerar button:hover,
    .st-key-bloqueio_gerar button:hover {
        transform: translateY(-1px) !important;
        box-shadow: 0 8px 22px rgba(22, 163, 74, 0.48) !important;
    }

    /* Card de oferta "De R$ 59,90 por R$ 29,90" */
    .oferta-box {
        background: linear-gradient(135deg, #F0FDF4 0%, #DCFCE7 100%);
        border: 2px solid #22C55E;
        border-radius: 12px;
        padding: 16px 20px;
        margin-bottom: 14px;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
    }
    .oferta-badge {
        background-color: #DC2626;
        color: #FFFFFF;
        font-weight: 800;
        font-size: 12px;
        padding: 4px 10px;
        border-radius: 999px;
        letter-spacing: 0.4px;
        text-transform: uppercase;
        display: inline-block;
        margin-bottom: 4px;
    }

    /* Link clicável do WhatsApp no rodapé do login */
    .wpp-suporte-link {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 7px;
        color: #15803D !important;
        background-color: #DCFCE7;
        border: 1.5px solid #4ADE80;
        padding: 7px 16px;
        border-radius: 999px;
        font-weight: 700;
        font-size: 14px;
        text-decoration: none !important;
        box-shadow: 0 1px 3px rgba(22, 163, 74, 0.15);
        transition: all 0.15s ease-in-out;
    }
    .wpp-suporte-link:hover {
        background-color: #25D366;
        color: #FFFFFF !important;
        border-color: #25D366;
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

    /* Barra de Abas internas do sistema com destaque */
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
        padding: 10px 18px !important;
        font-size: 14.5px !important;
        font-weight: 600 !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        background-color: #0F62FE !important;
        color: #FFFFFF !important;
    }
    div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] {
        display: none !important;
    }

    /* Botões nativos principais */
    div.stButton > button, div.stFormSubmitButton > button {
        background-color: #0F62FE;
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        font-weight: 700;
        padding: 10px 16px;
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
        background-color: #0F766E;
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
        background-color: #115E59;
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

    /* Bloqueia o botão nativo de Download CSV da barra flutuante do st.dataframe */
    [data-testid="stElementToolbar"] button[aria-label*="Download"],
    [data-testid="stElementToolbar"] button[aria-label*="download"],
    [data-testid="stElementToolbar"] button[aria-label*="Baixar"],
    [data-testid="stElementToolbar"] button[title*="Download"],
    [data-testid="stElementToolbar"] button[title*="download"],
    [data-testid="stElementToolbar"] button[title*="Baixar"],
    [data-testid="stElementToolbar"] > div:first-child button:nth-child(2) {
        display: none !important;
        visibility: hidden !important;
        pointer-events: none !important;
    }

/* Trava movimentos acidentais e inércia lateral da tabela no celular */
    html, body, .stApp {
        overscroll-behavior-x: none !important;
        overflow-x: hidden !important;
    }

    div[data-testid="stDataFrame"],
    div[data-testid="stDataFrame"] > div {
        overscroll-behavior: contain !important;
        touch-action: pan-y !important;
        max-width: 100% !important;
    }

    /* Aumenta levemente a área de toque da barra de rolagem horizontal no mobile */
    div[data-testid="stDataFrame"] ::-webkit-scrollbar {
        height: 8px !important;
        width: 8px !important;
    }

    /* ===== Remodelação Torozin: papel quente, tinta, caramelo e vermelho do lenço ===== */
    :root{
      --tz-ink:#20242B; --tz-muted:#667085; --tz-paper:#F7F3EC; --tz-card:#FFFFFF;
      --tz-line:#E7DFD2; --tz-red:#B33A2B; --tz-red-dark:#932D21; --tz-tan:#C98A4B;
      --tz-green:#1F7A4D; --tz-soft:#FBF8F2;
    }
    .stApp{background-color:var(--tz-paper)!important;background-image:none!important;color:var(--tz-ink)}
    .block-container{max-width:1440px;padding-top:1.2rem;padding-bottom:3rem}
    h1,h2,h3{font-family:Georgia,'Times New Roman',serif!important;letter-spacing:-.02em;color:var(--tz-ink)}
    h1{font-size:2rem!important} h2{font-size:1.55rem!important} h3{font-size:1.2rem!important}
    p,li,label,button,input,textarea,select{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif}
    div[data-testid="stVerticalBlockBorderWrapper"]{background:var(--tz-card)!important;border:1px solid var(--tz-line)!important;border-radius:18px!important;box-shadow:0 10px 30px rgba(74,55,32,.08)!important}
    div[data-testid="stMetric"]{background:var(--tz-card);border:1px solid var(--tz-line);border-left:4px solid var(--tz-tan);border-radius:14px;box-shadow:none;padding:14px 16px}
    div[data-testid="stMetricValue"]{font-family:Georgia,serif;color:var(--tz-ink)}
    div[data-baseweb="tab-list"]{background:transparent;border:none;box-shadow:none;padding:0;gap:6px;border-bottom:1px solid var(--tz-line);border-radius:0}
    button[data-baseweb="tab"]{background:transparent!important;color:var(--tz-muted)!important;border-radius:10px 10px 0 0!important;padding:11px 16px!important;font-weight:650!important}
    button[data-baseweb="tab"]:hover{background:#EFE7DA!important;color:var(--tz-ink)!important}
    button[data-baseweb="tab"][aria-selected="true"]{background:var(--tz-ink)!important;color:#FFF!important}
    div.stButton>button,div.stFormSubmitButton>button,div.stDownloadButton>button{background:var(--tz-red);color:#FFF;border:1px solid var(--tz-red);border-radius:11px;font-weight:700;padding:11px 18px;box-shadow:none;min-height:44px}
    div.stButton>button:hover,div.stFormSubmitButton>button:hover,div.stDownloadButton>button:hover{background:var(--tz-red-dark);border-color:var(--tz-red-dark);color:#FFF}
    div.stButton>button[kind="secondary"]{background:#FFF;color:var(--tz-ink);border:1px solid var(--tz-line)}
    .st-key-btn_tab_entrar button,.st-key-btn_tab_cadastrar button{background:#FFF!important;color:var(--tz-ink)!important;border:1px solid var(--tz-line)!important;box-shadow:none!important;white-space:normal!important;line-height:1.3!important;min-height:52px!important;height:auto!important}
    .st-key-btn_tab_entrar button:hover,.st-key-btn_tab_cadastrar button:hover{background:#EFE7DA!important;color:var(--tz-ink)!important}
    input,textarea,[data-baseweb="select"]>div{background:#FFF!important;border-color:#D8D0C2!important;border-radius:10px!important;color:var(--tz-ink)!important}
    input:focus,textarea:focus{border-color:var(--tz-tan)!important;box-shadow:0 0 0 3px rgba(201,138,75,.18)!important}
    div[data-testid="stExpander"]{background:var(--tz-soft);border:1px solid var(--tz-line);border-radius:14px}
    div[data-testid="stAlert"]{border-radius:14px;border:1px solid var(--tz-line)}
    div[data-testid="stDataFrame"]{border:1px solid var(--tz-line);border-radius:14px;overflow:hidden;background:#FFF}
    .oferta-box{background:#FFF7ED;border:1px solid #EAC9A8;border-radius:16px}
    .oferta-badge{background:var(--tz-red)}
    .btn-acao-wpp{background:#0F766E;border-radius:8px;min-height:36px;padding:7px 12px;font-size:13px;gap:6px}.btn-acao-wpp svg{width:16px;height:16px;flex:0 0 auto}.btn-acao-wpp-disabled{border-radius:8px;min-height:36px;padding:7px 12px;font-size:13px;gap:6px}.btn-acao-wpp-disabled svg{width:16px;height:16px;flex:0 0 auto}
    .btn-acao-maps{border-color:#D8D0C2;color:var(--tz-ink)!important;border-radius:11px;min-height:44px}
    .torozin-hero{padding:2.2rem 1rem 1rem 0}
    .tz-eyebrow{text-transform:uppercase;letter-spacing:.14em;font-size:.72rem;font-weight:800;color:var(--tz-red)}
    .tz-hero-title{font-family:Georgia,serif;font-size:clamp(2.1rem,4.6vw,3.7rem);line-height:1.04;margin:.7rem 0 1rem;color:var(--tz-ink)}
    .tz-hero-sub{font-size:1.08rem;line-height:1.65;color:#4B5563;max-width:34rem}
    .tz-proof{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:1.6rem 0}
    .tz-proof div{background:#FFF;border:1px solid var(--tz-line);border-radius:14px;padding:14px}
    .tz-proof b{display:block;font-family:Georgia,serif;font-size:1.25rem;color:var(--tz-ink)}
    .tz-proof span{font-size:.82rem;color:var(--tz-muted);line-height:1.35}
    .tz-steps{margin:1.2rem 0;padding:0;list-style:none}
    .tz-steps li{display:flex;gap:12px;margin:14px 0;color:#374151;line-height:1.45}
    .tz-num{flex:0 0 28px;width:28px;height:28px;border-radius:50%;background:var(--tz-ink);color:#FFF;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:.85rem}
    .tz-example{background:#20242B;color:#F7F3EC;border-radius:16px;padding:18px;margin-top:1.4rem}
    .tz-example small{color:#D6C7B2;text-transform:uppercase;letter-spacing:.1em;font-weight:700}
    .tz-example p{margin:.45rem 0 0;line-height:1.55}
    .tz-mascote{width:150px;max-width:42%;height:auto;mix-blend-mode:multiply}
    @media(max-width:760px){
      .block-container{padding:.7rem .8rem 2.5rem}
      .torozin-hero{padding:.4rem 0 0}
      .tz-hero-title{font-size:2.05rem}
      .tz-proof{grid-template-columns:1fr 1fr 1fr;gap:7px}
      .tz-proof div{padding:10px}.tz-proof b{font-size:1rem}.tz-proof span{font-size:.72rem}
      .tz-example{display:none}
      h1{font-size:1.55rem!important}
      button[data-baseweb="tab"]{padding:10px 12px!important;font-size:.9rem!important;white-space:nowrap}
      .acoes-grid{grid-template-columns:1fr}
    }


    /* Ajustes finos pos-remodelacao */
    header[data-testid="stHeader"],div[data-testid="stToolbar"],div[data-testid="stDecoration"],#MainMenu,footer{display:none!important}
    .tz-mascote{margin-top:14px}
    @media(max-width:760px){button[data-baseweb="tab"]{padding:9px 9px!important;font-size:.84rem!important}}

</style>
""", unsafe_allow_html=True)

# --- CSS DA REFATORAÇÃO DE INTERFACE (2026-12-19) ---
# Responsividade e zero truncamento: nada de reticências em títulos,
# KPIs, modelos rápidos ou botões; colunas quebram em vez de espremer.
st.markdown("""
<style>
    /* Respiro no fim da página: nada fica sob barras de navegadores móveis */
    .block-container {
        padding-bottom: 5rem !important;
    }

    /* Botões e rótulos quebram de linha em vez de truncar com "..." */
    div.stButton > button,
    div.stFormSubmitButton > button,
    div.stDownloadButton > button,
    div[data-testid="stSegmentedControl"] button,
    div[data-testid="stRadio"] label {
        white-space: normal !important;
        height: auto !important;
        line-height: 1.3 !important;
    }
    button[data-baseweb="tab"] {
        white-space: normal !important;
    }

    /* Navegação principal (segmented control) ocupando a largura toda */
    div[data-testid="stSegmentedControl"] {
        width: 100% !important;
    }
    div[data-testid="stSegmentedControl"] > div {
        flex-wrap: nowrap !important;
    }

    /* KPIs: número com tamanho fluido e rótulo sempre legível */
    div[data-testid="stMetricValue"] {
        font-size: clamp(1.15rem, 1rem + 1.6vw, 1.9rem) !important;
        white-space: normal !important;
        overflow-wrap: anywhere !important;
    }
    div[data-testid="stMetricLabel"] p,
    div[data-testid="stMetricLabel"] {
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: clip !important;
    }

    /* Títulos e subheaders nunca truncam */
    h1, h2, h3, h4,
    div[data-testid="stSubheader"] {
        white-space: normal !important;
        overflow-wrap: break-word !important;
    }

    @media (max-width: 768px) {
        /* Colunas empilham (regra da base, acima) ou quebram em no
           máximo 2 por linha: nunca espremem o conteúdo até truncar.
           Tabela e atendimento empilham: atendimento abaixo da tabela. */
        div[data-testid="stHorizontalBlock"] {
            flex-wrap: wrap !important;
        }
        div[data-testid="stMetric"] {
            min-width: 0 !important;
        }
        div[data-testid="stMetricValue"] {
            font-size: clamp(1.05rem, 5.2vw, 1.5rem) !important;
        }
        /* Selects e inputs ocupam a largura disponível sem vazar */
        div[data-testid="stSelectbox"],
        div[data-testid="stTextInput"],
        div[data-testid="stTextArea"],
        div[data-testid="stDateInput"] {
            min-width: 0 !important;
            max-width: 100% !important;
        }
    }
</style>
""", unsafe_allow_html=True)

# --- CSS DA RODADA 2 (2026-12-20): seções controladas uma a uma ---
# Nada de empilhar tudo globalmente: cada bloco tem a própria regra
# (grade de KPIs, grade da paginação, kanban 2 por linha, status do
# plano compacto e navegação em 1 linha no celular).
st.markdown("""
<style>
    /* KPIs em grade CSS: 4 colunas no desktop, 2x2 no celular */
    .tz-kpis {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 10px;
        margin: 2px 0 12px;
    }
    .tz-kpi {
        background: #FFF;
        border: 1px solid var(--tz-line);
        border-radius: 14px;
        padding: 10px 14px;
    }
    .tz-kpi-rotulo {
        font-size: .8rem;
        font-weight: 600;
        color: #667085;
    }
    .tz-kpi-valor {
        font-family: Georgia, serif;
        font-size: clamp(1.15rem, 1rem + 1.6vw, 1.9rem);
        line-height: 1.15;
        color: var(--tz-ink);
    }

    /* Paginação dos leads: sempre 1 linha fixa com 4 botões */
    .st-key-tz_paginacao div[data-testid="stHorizontalBlock"] {
        display: grid !important;
        grid-template-columns: repeat(4, 1fr) !important;
        gap: 6px !important;
        flex-wrap: nowrap !important;
    }
    .st-key-tz_paginacao div[data-testid="stColumn"] {
        width: auto !important;
        min-width: 0 !important;
        flex: none !important;
    }

    /* Histórico de pagamentos em cartões: zero corte horizontal */
    .tz-pag-lista {
        display: flex;
        flex-direction: column;
        gap: 8px;
    }
    .tz-pag-card {
        background: #FFF;
        border: 1px solid var(--tz-line);
        border-radius: 12px;
        padding: 10px 12px;
        font-size: .92rem;
        color: var(--tz-ink);
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        align-items: center;
    }
    .tz-badge {
        font-size: .72rem;
        font-weight: 700;
        padding: 2px 8px;
        border-radius: 999px;
    }
    .tz-badge-ok { background: #DCFCE7; color: #166534; }
    .tz-badge-pend { background: #FEF3C7; color: #92400E; }
    .tz-badge-outro { background: #E2E8F0; color: #334155; }

    @media (max-width: 768px) {
        .tz-kpis {
            grid-template-columns: repeat(2, 1fr);
            gap: 8px;
        }
        .tz-kpi { padding: 8px 10px; }

        /* Navegação principal: 5 itens em 1 única linha */
        div[data-testid="stSegmentedControl"] button {
            padding: 4px 7px !important;
            font-size: 0.82rem !important;
            white-space: nowrap !important;
            min-width: 0 !important;
        }

        /* Kanban da carteira: 2 colunas por linha no celular */
        .st-key-tz_kanban div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
            flex: 1 1 47% !important;
            min-width: 47% !important;
            width: 47% !important;
        }

        /* Status do plano: cards baixinhos no celular */
        .st-key-tz_plano_status div[data-testid="stMetric"] {
            padding: 6px 8px !important;
        }
        .st-key-tz_plano_status div[data-testid="stMetricValue"] {
            font-size: 1.02rem !important;
        }
        .st-key-tz_plano_status div[data-testid="stMetricLabel"] p {
            font-size: .76rem !important;
        }
    }
</style>
""", unsafe_allow_html=True)

# --- INICIALIZAÇÃO DE ESTADOS DA SESSÃO ---
if "usuario" not in st.session_state:
    st.session_state["usuario"] = None


# --- SESSAO UNICA E REGISTRO DE ACESSOS ---
# Uma sessao ativa por conta: login novo (senha ou cookie) substitui o
# token no banco e a sessao antiga e encerrada na proxima verificacao.
def _ip_e_user_agent_atual():
    """IP real do cliente e User-Agent da requisicao.

    O X-Forwarded-For traz a cadeia de proxies (varios IPs separados por
    virgula); o IP interno do Streamlit Cloud aparece na lista. Escolhe o
    primeiro IP publico da cadeia; se nenhum for publico, usa o primeiro
    da lista; sem header, "desconhecido".
    """
    ip = "desconhecido"
    user_agent = ""
    try:
        itens = {str(k).lower(): str(v) for k, v in st.context.headers.items()}
        xff = itens.get("x-forwarded-for", "")
        if xff:
            candidatos = [c.strip() for c in xff.split(",") if c.strip()]
            if candidatos:
                ip = candidatos[0]
                for candidato in candidatos:
                    try:
                        endereco = ipaddress.ip_address(candidato)
                    except ValueError:
                        continue
                    if not (
                        endereco.is_private
                        or endereco.is_reserved
                        or endereco.is_loopback
                    ):
                        ip = candidato
                        break
        user_agent = itens.get("user-agent", "")
    except Exception:
        pass
    return ip, user_agent


def _iniciar_sessao_unica(tipo):
    """Registra esta como a sessao ativa da conta e guarda o token local."""
    usuario_atual = st.session_state.get("usuario") or {}
    if not usuario_atual.get("id"):
        return
    ip, user_agent = _ip_e_user_agent_atual()
    token = registrar_sessao_unica(
        usuario_atual["id"],
        usuario_atual.get("email", ""),
        ip,
        user_agent,
        tipo,
    )
    if token:
        st.session_state["sessao_token"] = token
        st.session_state["_sessao_verificada_em"] = time.time()
        # Anti-revezamento do 2FA: este aparelho assumiu a sessao, os
        # demais voltam a exigir codigo no proximo login por senha.
        try:
            marcar_outros_dispositivos_exigem_codigo(
                usuario_atual["id"], st.session_state.get("_disp_token")
            )
        except Exception:
            pass


def _registrar_acesso_atual(tipo):
    """Registra o IP/aparelho do usuario logado num evento (ex.: pagamento).

    Nao altera a sessao ativa; e so o registro do acesso naquele momento.
    """
    usuario_atual = st.session_state.get("usuario") or {}
    if not usuario_atual.get("id"):
        return
    ip, user_agent = _ip_e_user_agent_atual()
    registrar_acesso(
        usuario_atual["id"],
        usuario_atual.get("email", ""),
        ip,
        user_agent,
        tipo,
    )


def _ler_cookie(nome):
    """Le um cookie pelos dois canais usados no app: st.context (handshake)
    e o CookieManager, que devolve o valor ao Python num rerun automatico."""
    valor = None
    try:
        valor = st.context.cookies.get(nome)
    except Exception:
        valor = None
    if not valor and _cookie_manager is not None:
        try:
            valor = _cookie_manager.get(cookie=nome)
        except Exception:
            valor = None
    return valor


def _apagar_cookies_sessao():
    """Apaga neste navegador o cookie de sessao (torozin_sessao) e o
    cookie marcador de linhagem (torozin_sessao_dono), pelos dois canais."""
    if _cookie_manager is not None:
        for _nome_cookie in ("torozin_sessao", "torozin_sessao_dono"):
            try:
                _cookie_manager.delete(cookie=_nome_cookie)
            except Exception:
                pass
    components.html(
        "<script>"
        "document.cookie='torozin_sessao=; max-age=0; path=/; SameSite=Lax; Secure';"
        "document.cookie='torozin_sessao_dono=; max-age=0; path=/; SameSite=Lax; Secure';"
        "</script>",
        height=0,
    )
    st.session_state.pop("_sessao_dono_gravado", None)


def _gravar_cookie_marcador(token):
    """Grava o cookie marcador de linhagem (torozin_sessao_dono).

    O valor e o sessao_token ativo no momento em que ESTE navegador
    estabeleceu a sessao (login com senha, retomada ou adocao). Grava
    uma unica vez por token, pelos dois canais (CookieManager e script).
    """
    if not token:
        return
    if st.session_state.get("_sessao_dono_gravado") == token:
        return
    st.session_state["_sessao_dono_gravado"] = token
    if _cookie_manager is not None:
        try:
            _cookie_manager.set(
                cookie="torozin_sessao_dono",
                val=token,
                expires_at=datetime.now() + timedelta(days=7),
                secure=True,
                same_site="lax",
            )
        except Exception:
            pass
    components.html(
        "<script>document.cookie='torozin_sessao_dono=" + token + "; max-age=604800; path=/; SameSite=Lax; Secure';</script>",
        height=0,
    )


def _sessao_rejeitada(mensagem):
    """True quando a falha da retomada indica sessao rejeitada pelo
    Supabase (refresh token morto), e nao uma falha transitoria de rede."""
    texto = str(mensagem or "").lower()
    sinais = (
        "sessao invalida",
        "invalid refresh token",
        "refresh token not found",
        "refresh_token_not_found",
        "invalid grant",
    )
    return any(sinal in texto for sinal in sinais)


def _encerrar_sessao_substituida():
    """Encerra a sessao local: a conta foi acessada em outro lugar."""
    _apagar_cookies_sessao()
    st.session_state["usuario"] = None
    # Nao relogar sozinho com o cookie antigo desta sessao.
    st.session_state["_cookie_ignorar"] = True
    st.session_state.pop("_cookie_gravado", None)
    st.session_state.pop("_cookie_token_tentado", None)
    st.session_state.pop("sessao_token", None)
    st.session_state.pop("_sessao_verificada_em", None)
    st.session_state["_aviso_sessao_unica"] = True
    st.rerun()


def _verificar_sessao_unica():
    """Confere se esta segue sendo a sessao ativa da conta.

    Consulta o banco no maximo 1 vez a cada 60 segundos por sessao.
    Se a consulta falhar, nao derruba ninguem (segue como esta).
    """
    if not st.session_state.get("sessao_token"):
        # Sem token local (sessao anterior a funcionalidade, ou registro
        # indisponivel no login): adota o token ativo do banco SEM
        # rotacionar, para nao derrubar o outro aparelho; so registra um
        # token novo se o banco estiver vazio.
        usuario_atual = st.session_state.get("usuario") or {}
        if not usuario_atual.get("id"):
            return
        ok, token_banco = obter_sessao_token(usuario_atual["id"])
        if ok and token_banco:
            st.session_state["sessao_token"] = token_banco
            st.session_state["_sessao_verificada_em"] = time.time()
            return
        _iniciar_sessao_unica("cookie")
        return
    if time.time() - st.session_state.get("_sessao_verificada_em", 0) < 60:
        return
    st.session_state["_sessao_verificada_em"] = time.time()
    usuario_atual = st.session_state.get("usuario") or {}
    if not usuario_atual.get("id"):
        return
    ok, token_banco = obter_sessao_token(usuario_atual["id"])
    if not ok:
        return
    if token_banco != st.session_state.get("sessao_token"):
        _encerrar_sessao_substituida()


# Login persistente (cookie de 7 dias): restaura a sessao ao reabrir.
# No Streamlit Community Cloud o proxy filtra os cookies do handshake, entao
# st.context.cookies volta vazio: a leitura precisa ser feita no frontend,
# via CookieManager, que devolve o valor ao Python num rerun automatico.
# Por isso NAO marcamos "tentado" antes de o valor chegar; so evitamos
# tentar o mesmo token duas vezes (token invalido/expirado).
# A retomada NAO rotaciona o token de sessao unica: o cookie marcador
# torozin_sessao_dono guarda o token que este navegador estabeleceu, e a
# retomada so prossegue se ele for o token ativo no banco (adocao). Se
# outro aparelho fez login com senha depois, o marcador nao bate com o
# banco e a retomada e recusada, sem derrubar a sessao de ninguem.
_cookie_manager = None
if stx is not None:
    try:
        _cookie_manager = stx.CookieManager(key="torozin_cookies")
    except Exception:
        _cookie_manager = None

if st.session_state.get("usuario") is None and not st.session_state.get("_cookie_ignorar"):
    _tok = _ler_cookie("torozin_sessao")
    if _tok and st.session_state.get("_cookie_token_tentado") != _tok:
        st.session_state["_cookie_token_tentado"] = _tok
        _ok, _res = restaurar_sessao(_tok)
        if _ok:
            _dono_cookie = _ler_cookie("torozin_sessao_dono")
            _ok_tok, _token_banco = obter_sessao_token(_res["id"])
            if _ok_tok and _token_banco and _dono_cookie == _token_banco:
                # Este navegador estabeleceu a sessao ativa: retoma
                # adotando o token do banco, sem rotacionar. Celular e
                # computador deixam de derrubar um ao outro.
                st.session_state["usuario"] = _res
                st.session_state["sessao_token"] = _token_banco
                st.session_state["_sessao_verificada_em"] = time.time()
                st.session_state["_sessao_dono_gravado"] = _token_banco
                _registrar_acesso_atual("cookie")
            elif _ok_tok and _token_banco:
                # Outro aparelho fez login com senha depois deste
                # navegador: a sessao ativa nao pertence a esta linhagem.
                # Nao retoma; apaga os cookies daqui e mostra o login
                # (o proximo login com senha segue o fluxo normal,
                # incluindo o 2FA e o anti-revezamento ja existentes).
                _apagar_cookies_sessao()
                st.session_state["_cookie_ignorar"] = True
                st.session_state.pop("_cookie_gravado", None)
            else:
                # Nenhuma sessao ativa no banco (ou consulta
                # indisponivel): estabelece esta, como era antes.
                st.session_state["usuario"] = _res
                _iniciar_sessao_unica("cookie")
        elif _sessao_rejeitada(_res):
            # O Supabase rejeitou a sessao: o refresh token guardado
            # esta morto. Apaga os cookies para nao repetir a tentativa
            # a cada abertura. Falha transitoria nao apaga nada.
            _apagar_cookies_sessao()

# --- APARELHO CONFIÁVEL DO 2FA ---
# Cookie próprio com um token aleatório por navegador. O banco guarda só o
# hash; a janela de confiança (24h) e o anti-revezamento vivem no servidor.
# O CookieManager demora um rerun para devolver os cookies, então o valor
# do cookie, quando chega, sempre vence o candidato da sessão. O cookie só
# é gravado depois de um login concluído (função abaixo), para nunca
# sobrescrever um aparelho já reconhecido com um token novo por engano.
_disp_cookie = None
try:
    _disp_cookie = st.context.cookies.get("torozin_disp")
except Exception:
    _disp_cookie = None
if not _disp_cookie and _cookie_manager is not None:
    try:
        _disp_cookie = _cookie_manager.get(cookie="torozin_disp")
    except Exception:
        _disp_cookie = None
if _disp_cookie:
    st.session_state["_disp_token"] = _disp_cookie
elif not st.session_state.get("_disp_token"):
    st.session_state["_disp_token"] = uuid.uuid4().hex + uuid.uuid4().hex


def _gravar_cookie_dispositivo():
    """Grava o cookie do aparelho (30 dias) com o token da sessão."""
    _token_disp = st.session_state.get("_disp_token")
    if not _token_disp or _cookie_manager is None:
        return
    if st.session_state.get("_disp_cookie_gravado") == _token_disp:
        return
    st.session_state["_disp_cookie_gravado"] = _token_disp
    try:
        _cookie_manager.set(
            cookie="torozin_disp",
            val=_token_disp,
            expires_at=datetime.now() + timedelta(days=30),
            secure=True,
            same_site="lax",
        )
    except Exception:
        pass
if "ponto_clicado" not in st.session_state:
    st.session_state["ponto_clicado"] = None
# Viewport e area do mapa persistem na sessao: sem isso, o rerun apos o
# clique recriava o mapa no centro e zoom iniciais e o nivel descido no
# cluster se perdia, junto com o filtro da area clicada.
for _chave_mapa in ("mapa_viewport", "mapa_bounds", "mapa_bounds_filtro"):
    if _chave_mapa not in st.session_state:
        st.session_state[_chave_mapa] = None
if "cnpj_selecionado_tabela" not in st.session_state:
    st.session_state["cnpj_selecionado_tabela"] = None
if "pagina_leads" not in st.session_state:
    st.session_state["pagina_leads"] = 1
if "filtros_gen" not in st.session_state:
    # Geracao dos widgets de filtro: "Limpar filtros" incrementa este
    # numero e todos os widgets de filtro renascem com chave nova, sem
    # nenhum valor anterior. E o unico reset que o Streamlit garante:
    # mexer na chave de um widget ja desenhado nao limpa o campo.
    st.session_state["filtros_gen"] = 0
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


def rotulo_forma_pagamento(forma: str) -> str:
    return {
        "CREDIT_CARD": "Cartão de crédito",
        "PIX": "Pix",
        "DEBIT_ACCOUNT": "Débito em conta (DCC)",
        "BOLETO": "Boleto",
    }.get(str(forma or "").upper(), str(forma or "não informada"))


def formatar_data_br(valor) -> str:
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except Exception:
        return str(valor or "-")[:10]


def renderizar_checkout_pro(perfil_usuario: dict, uid: str, chave_prefixo: str = "sub"):
    """Componente reutilizável de assinatura (Cartão, Pix e DCC) com oferta De R$ 59,90 por R$ 29,90."""
    with st.container(key="tz_plano_status"):
        c_info1, c_info2, c_info3 = st.columns(3)
        c_info1.metric(
            "Plano Atual",
            "Vitalício"
            if perfil_usuario.get("vitalicio")
            else ("Torozin PRO" if perfil_usuario.get("pode_exportar") else "Teste grátis" if perfil_usuario.get("acesso_liberado") else "Teste expirado"),
        )
        c_info2.metric(
            "Vigência do Acesso até",
            perfil_usuario.get("data_fim_fmt", "não informada"),
        )
        c_info3.metric(
            "Status da Renovação",
            "Não se aplica"
            if perfil_usuario.get("vitalicio")
            else ("Ativa (auto)" if perfil_usuario.get("renovacao_automatica") else "Cancelada"),
        )

    st.divider()

    if perfil_usuario.get("vitalicio"):
        st.success("✅ Você tem **acesso vitalício** ao Torozin PRO, sem mensalidade e sem vencimento.")
    elif not perfil_usuario.get("renovacao_automatica") and (
        len(re.sub(r"\D", "", str(perfil_usuario.get("cpf_cnpj") or ""))) not in (11, 14)
        or len(re.sub(r"\D", "", str(perfil_usuario.get("whatsapp") or ""))) < 10
    ):
        st.info("Para assinar o PRO, complete os dados de cobrança. No teste grátis eles eram opcionais.")
        with st.form(f"{chave_prefixo}_completar_perfil"):
            nome_assinatura = st.text_input(
                "Nome Completo ou Razão Social *",
                value=str(perfil_usuario.get("nome") or ""),
            )
            doc_assinatura = st.text_input("CPF ou CNPJ *", placeholder="Somente números ou formatado")
            whats_assinatura = st.text_input("WhatsApp com DDD *", placeholder="(21) 99999-9999")
            if st.form_submit_button("Salvar dados e continuar para assinatura", use_container_width=True):
                ok_perfil, msg_perfil = completar_perfil_usuario(
                    uid, nome_assinatura, doc_assinatura, whats_assinatura
                )
                if ok_perfil:
                    perfil_usuario["nome"] = nome_assinatura.strip()
                    perfil_usuario["cpf_cnpj"] = re.sub(r"\D", "", doc_assinatura)
                    perfil_usuario["whatsapp"] = re.sub(r"\D", "", whats_assinatura)
                    st.session_state["usuario"] = verificar_status_acesso(perfil_usuario)
                    st.success(msg_perfil)
                    st.rerun()
                else:
                    st.error(msg_perfil)

    # Caso o usuário NÃO tenha renovação automática ativa -> exibe oferta promocional e opções de pagamento
    elif not perfil_usuario.get("renovacao_automatica"):
        preco_cheio_fmt = f"R$ {VALOR_CHEIO_PRO:,.2f}".replace(".", ",")
        preco_promo_fmt = f"R$ {valor_mensal_pro():,.2f}".replace(".", ",")
        economia_fmt = f"R$ {VALOR_CHEIO_PRO - valor_mensal_pro():,.2f}".replace(".", ",")

        st.markdown(
            f"""
            <div class="oferta-box">
                <div>
                    <span class="oferta-badge">🔥 Oferta Especial • {PERCENTUAL_DESCONTO}% de Desconto</span>
                    <h3 style="margin: 4px 0 4px 0; color: #0F172A; font-weight: 800;">
                        Torozin PRO: Acesso Completo
                    </h3>
                    <p style="margin: 0; color: #334155; font-size: 13.5px;">
                        Consulte +2,29 milhões de empresas no RJ, mapa interativo, abordagem direta no WhatsApp e exportação de listas.
                    </p>
                </div>
                <div style="text-align: right; min-width: 175px;">
                    <div style="font-size: 14px; color: #64748B;">
                        De <span style="text-decoration: line-through; color: #DC2626; font-weight: 700;">{preco_cheio_fmt}</span> por
                    </div>
                    <div style="font-size: 30px; font-weight: 900; color: #15803D; line-height: 1.1;">
                        {preco_promo_fmt}<span style="font-size: 14px; font-weight: 600; color: #334155;">/mês</span>
                    </div>
                    <div style="font-size: 12px; color: #166534; font-weight: 700;">
                        Economize {economia_fmt} todos os meses
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if promo_vigente():
            st.markdown(
                "⏰ **Promoção até 31/12/2026:** assinando agora, você trava "
                "**R$ 29,90/mês por 12 meses**, mesmo depois que o preço subir para R$ 39,90."
            )

        modalidade_ui = st.radio(
            "Escolha a forma de pagamento:",
            options=["CREDIT_CARD", "PIX", "DEBIT_ACCOUNT"],
            key=f"{chave_prefixo}_modalidade",
            format_func=lambda m: {
                "CREDIT_CARD": "💳 Cartão de Crédito (Recomendado: aprovação imediata e renovação automática)",
                "PIX": "💠 Pix (QR Code / Copia e Cola com liberação em segundos)",
                "DEBIT_ACCOUNT": "🏦 Débito em Conta Corrente (DCC, autorização bancária recorrente)",
            }[m],
        )

        c_b1, c_b2 = st.columns([1.6, 1])
        with c_b1:
            if st.button(
                f"Assinar por {preco_promo_fmt}/mês (Desconto Garantido)",
                key=f"{chave_prefixo}_gerar",
                use_container_width=True,
            ):
                with st.spinner("Gerando cobrança segura com desconto..."):
                    ok_ass, dados_ass = iniciar_assinatura_pro(perfil_usuario, modalidade_ui)
                    if ok_ass and dados_ass.get("invoice_url"):
                        # Cobranca gerada: registra o IP de quem pagou.
                        _registrar_acesso_atual("pagamento")
                        st.success("Cobrança promocional gerada! Clique abaixo para concluir o pagamento:")
                        st.link_button(
                            f"Pagar {preco_promo_fmt} Agora (Cartão / Pix / Débito em Conta)",
                            url=dados_ass["invoice_url"],
                            use_container_width=True,
                        )
                    else:
                        st.error(dados_ass.get("error", "Não foi possível iniciar a assinatura agora."))

        with c_b2:
            if st.button("Já paguei: atualizar status", key=f"{chave_prefixo}_atualizar", use_container_width=True):
                with st.spinner("Confirmando pagamento no gateway..."):
                    sb = get_supabase()
                    p_atual = sb.table("perfis_usuarios").select("*").eq("id", uid).single().execute().data or perfil_usuario
                    ok_sync, msg_sync = sincronizar_status_assinatura_asaas(p_atual)
                    p_novo = sb.table("perfis_usuarios").select("*").eq("id", uid).single().execute().data
                    if p_novo:
                        st.session_state["usuario"] = verificar_status_acesso(p_novo)
                    if ok_sync:
                        st.success(msg_sync)
                        st.rerun()
                    else:
                        st.warning(msg_sync)

    # Caso possua assinatura ativa com renovação automática -> o status
    # aparece em destaque e o cancelamento fica recolhido num expander,
    # sem dominar a tela (e sem dark pattern: continua a 1 toque).
    else:
        st.success(f"✅ Sua assinatura **Torozin PRO** está ativa via **{rotulo_forma_pagamento(perfil_usuario.get('forma_pagamento', ''))}**.")
        with st.expander("Gerenciar ou cancelar assinatura", expanded=False):
            st.write(
                f"Caso deseje cancelar a renovação automática, você **não perde o período já pago**: "
                f"seu acesso completo permanece ativo até **{perfil_usuario.get('data_fim_fmt', 'não informada')}**."
            )
            confirmar_canc = botao_toggle_confirmacao(
                f"{chave_prefixo}_chk_canc",
                "Confirmo que desejo cancelar a renovação automática da minha assinatura.",
            )
            if st.button("Cancelar Assinatura", key=f"{chave_prefixo}_btn_canc", disabled=not confirmar_canc):
                ok_c, msg_c = cancelar_assinatura_mantendo_vigencia(perfil_usuario)
                if ok_c:
                    sb = get_supabase()
                    p_novo = sb.table("perfis_usuarios").select("*").eq("id", uid).single().execute().data
                    if p_novo:
                        st.session_state["usuario"] = verificar_status_acesso(p_novo)
                    st.warning(msg_c)
                    st.rerun()
                else:
                    st.error(msg_c)

    st.divider()
    st.markdown("**Histórico de pagamentos**")
    pags = listar_pagamentos_usuario(uid)
    if not pags:
        st.info("Nenhum pagamento registrado nesta conta até o momento.")
    else:
        # Cartões HTML responsivos no lugar do dataframe estreito, que
        # cortava o status ("Confirmad") em telas de 360px: uma linha
        # por pagamento, com selo colorido para o status.
        _FORMA_CURTA_PAG = {
            "CREDIT_CARD": "Cartão",
            "PIX": "Pix",
            "DEBIT_ACCOUNT": "Débito em conta",
            "BOLETO": "Boleto",
        }
        _STATUS_PAG = {
            "CONFIRMED": ("Confirmado", "tz-badge-ok"),
            "RECEIVED": ("Recebido", "tz-badge-ok"),
            "PENDING": ("Pendente", "tz-badge-pend"),
        }
        _cards_pag = []
        for _pag in pags:
            _data_pag = formatar_data_br(_pag.get("data_pagamento"))
            _forma_pag = _FORMA_CURTA_PAG.get(
                str(_pag.get("forma_pagamento") or "").upper(),
                rotulo_forma_pagamento(_pag.get("forma_pagamento")),
            )
            try:
                _valor_pag = f"R$ {float(_pag.get('valor')):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            except Exception:
                _valor_pag = str(_pag.get("valor") or "-")
            _rotulo_status_pag, _classe_status_pag = _STATUS_PAG.get(
                str(_pag.get("status") or "").upper(),
                (str(_pag.get("status") or "-"), "tz-badge-outro"),
            )
            _cards_pag.append(
                f'<div class="tz-pag-card"><span>{_data_pag}</span><span>·</span>'
                f'<span>{_forma_pag}</span><span>·</span><span><b>{_valor_pag}</b></span>'
                f'<span class="tz-badge {_classe_status_pag}">{_rotulo_status_pag}</span></div>'
            )
        st.markdown(
            '<div class="tz-pag-lista">' + "".join(_cards_pag) + "</div>",
            unsafe_allow_html=True,
        )


# ==============================================================================
# TERMO DE ACEITE (v2): popup obrigatório antes de concluir o cadastro
# ==============================================================================
TERMO_ACEITE_VERSAO = "v2"
TERMO_ACEITE_SECOES = (
    (
        "1. Aceite eletrônico",
        "Ao confirmar a leitura neste popup e concluir o cadastro, o usuário manifesta "
        "concordância livre, expressa e informada com este Termo, com as Condições Gerais "
        "e com a Política de Privacidade, nos termos da Lei nº 13.709/2018, Lei Geral de "
        "Proteção de Dados Pessoais, LGPD, da Lei nº 12.965/2014, Marco Civil da Internet, "
        "e do Código de Defesa do Consumidor, Lei nº 8.078/1990, quando aplicável.",
    ),
    (
        "2. Tratamento de dados pessoais",
        "O usuário autoriza o tratamento de dados cadastrais, dados de uso, registros de "
        "acesso e dados de pagamento para execução do contrato, cumprimento de obrigação "
        "legal, exercício regular de direitos, segurança da plataforma e legítimo "
        "interesse, conforme bases legais do art. 7º da LGPD.",
    ),
    (
        "3. Finalidades",
        "Criação e gestão da conta, teste gratuito, autenticação, suporte, prevenção a "
        "fraude, cobrança de plano pago, comunicações operacionais e melhoria do serviço.",
    ),
    (
        "4. Direitos do titular",
        "Nos termos do art. 18 da LGPD, o usuário pode solicitar confirmação, acesso, "
        "correção, anonimização, portabilidade, eliminação e informação sobre "
        "compartilhamento, pelo e-mail contato@torozin.com.br.",
    ),
    (
        "5. Uso dos dados de empresas",
        "O usuário se compromete a utilizar informações de empresas com finalidade "
        "empresarial legítima, respeitar pedidos de não contato, não praticar spam e "
        "observar a LGPD, o Marco Civil da Internet e demais normas aplicáveis.",
    ),
    (
        "6. Registro do aceite",
        "O aceite será registrado com data, hora, e-mail da conta, versão dos documentos "
        "e, quando disponível, endereço IP, para prova da manifestação de vontade.",
    ),
    (
        "7. Revogação e cancelamento",
        "O usuário pode cancelar a assinatura no botão da aba Plano e solicitar exclusão "
        "da conta, ressalvadas hipóteses legais de retenção previstas no art. 16 da LGPD "
        "e no Marco Civil da Internet.",
    ),
    (
        "8. Disposições gerais",
        "Se alguma cláusula for considerada inválida, as demais permanecem válidas. "
        "Este Termo é regido pelas leis brasileiras.",
    ),
)


def _alternar_toggle_confirmacao(chave):
    st.session_state[chave] = not bool(st.session_state.get(chave, False))


def botao_toggle_confirmacao(chave, rotulo, padrao=False):
    # Botao toggle no lugar de st.checkbox: no celular real o toque na
    # caixinha do checkbox nao marca. Botao de largura total, com o
    # estado na mesma chave de sessao que o checkbox usava. A troca vai
    # por on_click para o rotulo ja nascer certo na mesma recarga.
    if chave not in st.session_state:
        st.session_state[chave] = bool(padrao)
    ativo = bool(st.session_state.get(chave, False))
    texto = ("✓ " if ativo else "○ ") + rotulo
    st.button(
        texto,
        key=f"btn_toggle_{chave}",
        use_container_width=True,
        on_click=_alternar_toggle_confirmacao,
        args=(chave,),
    )
    return ativo


def _concluir_cadastro_pendente():
    """Só é chamado após a confirmação de leitura no popup do termo."""
    pendente = st.session_state.pop("cadastro_pendente", None)
    if not pendente:
        return
    ok, msg = cadastrar_usuario(
        pendente.get("nome", ""),
        pendente.get("email", ""),
        pendente.get("cpf_cnpj", ""),
        pendente.get("whatsapp", ""),
        pendente.get("senha", ""),
        aceite_termo_versao=TERMO_ACEITE_VERSAO,
        aceite_termo_em=datetime.now(timezone.utc).isoformat(),
    )
    st.session_state["cadastro_resultado"] = (ok, msg)


# Popup nativo do Streamlit; sem ele, o mesmo conteúdo é exibido na página.
_decorador_dialogo = (
    st.dialog("Termo de Aceite do Torozin", width="large")
    if hasattr(st, "dialog")
    else (lambda funcao: funcao)
)


@_decorador_dialogo
def _popup_termo_aceite():
    st.caption(f"Versão {TERMO_ACEITE_VERSAO} · contato@torozin.com.br")
    st.markdown(
        "**Antes de concluir seu cadastro, leia o Termo de Aceite abaixo.** "
        "O cadastro só é concluído depois da sua confirmação de leitura."
    )
    with st.container(height=380, border=True):
        for titulo, texto in TERMO_ACEITE_SECOES:
            st.markdown(f"#### {titulo}")
            st.write(texto)
    st.markdown(
        "Documentos completos: "
        "[Condições Gerais](https://torozin.com.br/condicoes-gerais.pdf) · "
        "[Política de Privacidade](https://torozin.com.br/privacidade/)"
    )
    # Chave nova a cada abertura: a confirmação nunca vem marcada de antes.
    abertura = st.session_state.get("termo_abertura", 0)
    confirmou_leitura = botao_toggle_confirmacao(
        f"confirmou_leitura_termo_{abertura}",
        "Confirmo que li e concordo com o Termo de Aceite, as Condições Gerais "
        "e a Política de Privacidade. *",
    )
    col_voltar, col_confirmar = st.columns([1, 1.8])
    if col_voltar.button("Voltar", key="btn_termo_voltar", use_container_width=True):
        st.session_state.pop("cadastro_pendente", None)
        st.rerun()
    if col_confirmar.button(
        "Confirmar leitura e concluir cadastro",
        key="btn_termo_confirmar",
        type="primary",
        disabled=not confirmou_leitura,
        use_container_width=True,
    ):
        _concluir_cadastro_pendente()
        st.rerun()


# ==============================================================================
# 1. TELA DE AUTENTICAÇÃO (LOGIN, CADASTRO 7 DIAS GRÁTIS & RECUPERAÇÃO DE SENHA)
# ==============================================================================
if st.session_state["usuario"] is None:
    if "modo_auth" not in st.session_state:
        st.session_state["modo_auth"] = "cadastrar" if st.query_params.get("modo") == "cadastrar" else "entrar"

    if st.session_state.pop("_aviso_sessao_unica", False):
        st.warning(
            "Sua conta foi acessada em outro aparelho ou navegador. "
            "Por segurança, cada assinatura permite uma sessão por vez. "
            "Faça login novamente."
        )

    code_url = st.query_params.get("code", "")
    token_recuperacao = st.query_params.get("token_hash", "")
    if code_url:
        st.session_state["token_recuperacao_ativo"] = code_url
        st.session_state["eh_pkce_code"] = True
        st.session_state["modo_auth"] = "redefinir_senha"
    elif token_recuperacao:
        st.session_state["token_recuperacao_ativo"] = token_recuperacao
        st.session_state["eh_pkce_code"] = False
        st.session_state["modo_auth"] = "redefinir_senha"

    # No celular, herói e formulário empilham em sequência (containers
    # um após o outro); no desktop, ficam lado a lado. Sem depender de
    # regra global de CSS: usa o User-Agent, como a visão Leads já faz.
    try:
        _ua_login = str(st.context.headers.get("User-Agent", "")).lower()
    except Exception:
        _ua_login = ""
    if any(_x_ua in _ua_login for _x_ua in ("android", "iphone", "ipad", "mobile")):
        col_valor = st.container()
        col_centro = st.container()
    else:
        col_valor, col_centro = st.columns([1.08, 0.92], gap="large")
    mascote_b64 = carregar_imagem_base64("torozin_login.png")
    with col_valor:
        mascote_html = (
            '<div style="display: flex; align-items: center; gap: 14px; margin-bottom: 6px;">'
            f'<img class="tz-mascote" style="margin-top: 0;" src="data:image/png;base64,{mascote_b64}" alt="Torozin, mascote da plataforma">'
            '<span style="font-family: Georgia, \'Times New Roman\', serif; font-size: 2.1rem; font-weight: 700; color: #20242B; letter-spacing: -0.02em;">Torozin</span>'
            '</div>'
            if mascote_b64 else ""
        )
        preco_hero_fmt = f"R$ {valor_mensal_pro():,.2f}".replace(".", ",")
        st.markdown(
            f"""
            <section class="torozin-hero">
              {mascote_html}
              <div class="tz-eyebrow">Prospecção local · Rio de Janeiro</div>
              <div class="tz-hero-title">A próxima conversa da sua empresa pode estar na rua ao lado.</div>
              <p class="tz-hero-sub">O Torozin organiza empresas do RJ por município, bairro, rua e segmento para você encontrar quem abordar, chamar no WhatsApp e não perder o retorno.</p>
              <div class="tz-proof">
                <div><b>+2,29 mi</b><span>CNPJs ativos no RJ (1,07 mi na Capital)</span></div>
                <div><b>7 dias</b><span>grátis, sem cartão</span></div>
                <div><b>{preco_hero_fmt}</b><span>por mês · de R$ 59,90</span></div>
              </div>
              <p style="font-size: 12.5px; color: #667085; margin: 2px 0 0 0;">🔒 Base construída com dados públicos oficiais (Receita Federal / CNPJ)</p>
              <ol class="tz-steps">
                <li><span class="tz-num">1</span><span><b>Escolha o território.</b> Bairro, rua, segmento e empresas recém-abertas.</span></li>
                <li><span class="tz-num">2</span><span><b>Abra o lead certo.</b> Sócio, telefone, atividade, endereço e prioridade explicável.</span></li>
                <li><span class="tz-num">3</span><span><b>Converse e acompanhe.</b> WhatsApp com mensagem pronta, status e agenda de retornos.</span></li>
              </ol>
              <div class="tz-example"><small>Exemplo de busca</small><p>Restaurantes em Botafogo, somente com celular, abertos nos últimos 90 dias: direto para a lista de abordagem.</p></div>
            </section>
            """,
            unsafe_allow_html=True,
        )
    with col_centro:

        with st.container(border=True):
            st.markdown(
                """
                <div style="text-align: center; padding-top: 8px; margin-bottom: 14px;">
                    <h2 style="margin: 0; color: #20242B;">Torozin</h2>
                    <p style="margin: 4px 0 0 0; color: #667085; font-size: 13.5px;">
                        Entre ou comece seu teste de 7 dias, sem cartão.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if st.session_state["modo_auth"] == "redefinir_senha" and st.session_state.get("token_recuperacao_ativo"):
                st.subheader("🔑 Criar Nova Senha")
                with st.form("form_nova_senha"):
                    nova_s1 = st.text_input("Nova Senha (mín. 6 caracteres)", type="password")
                    nova_s2 = st.text_input("Confirme a Nova Senha", type="password")
                    if st.form_submit_button("Salvar Nova Senha", use_container_width=True):
                        if nova_s1 != nova_s2:
                            st.error("As senhas digitadas não coincidem.")
                        else:
                            ok_rec, msg_rec = concluir_redefinicao_senha(
                                st.session_state["token_recuperacao_ativo"],
                                nova_s1,
                                st.session_state.get("eh_pkce_code", True),
                            )
                            if ok_rec:
                                st.session_state["token_recuperacao_ativo"] = None
                                st.session_state["modo_auth"] = "entrar"
                                st.query_params.clear()
                                st.success(msg_rec)
                            else:
                                st.error(msg_rec)

                if st.button("Voltar para o Login", use_container_width=True):
                    st.session_state["token_recuperacao_ativo"] = None
                    st.session_state["modo_auth"] = "entrar"
                    st.query_params.clear()
                    st.rerun()

            else:
                c_btn1, c_btn2 = st.columns([1, 1.4])
                with c_btn1:
                    if st.button("● Entrar" if st.session_state["modo_auth"]=="entrar" else "Entrar", key="btn_tab_entrar", use_container_width=True):
                        st.session_state.pop("cadastro_pendente", None)
                        st.session_state["modo_auth"] = "entrar"
                        st.rerun()
                with c_btn2:
                    if st.button("● Criar conta grátis (7 dias)" if st.session_state["modo_auth"]=="cadastrar" else "Criar conta grátis (7 dias)", key="btn_tab_cadastrar", use_container_width=True):
                        st.session_state["modo_auth"] = "cadastrar"
                        st.rerun()

                if st.session_state["modo_auth"] == "entrar":
                    _mfa = st.session_state.get("mfa_pendente")
                    if _mfa:
                        st.markdown(
                            """
                            <div style="background-color: #FFFBEB; border: 1.5px solid #FDE68A; border-radius: 10px;
                                        padding: 10px 14px; margin-bottom: 10px; text-align: center;">
                                <span style="color: #92400E; font-weight: 800; font-size: 13.5px; display: block;">
                                    🔐 Confirme que é você
                                </span>
                                <span style="color: #78350F; font-size: 12px;">
                                    Enviamos um código de 6 dígitos para o seu e-mail. Ele vale por 10 minutos.
                                </span>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                        with st.form("form_mfa"):
                            codigo_mfa = st.text_input("Código de 6 dígitos", placeholder="000000", max_chars=6)
                            if st.form_submit_button("Confirmar código", use_container_width=True):
                                ok_mfa, msg_mfa = verificar_codigo_2fa(_mfa.get("_access_token", ""), codigo_mfa)
                                if ok_mfa:
                                    _ip_mfa, _ua_mfa = _ip_e_user_agent_atual()
                                    registrar_dispositivo(_mfa["id"], st.session_state.get("_disp_token"), _ua_mfa)
                                    st.session_state.pop("mfa_pendente", None)
                                    st.session_state["usuario"] = _mfa
                                    _iniciar_sessao_unica("login_senha")
                                    st.rerun()
                                else:
                                    st.error(msg_mfa)
                        c_mfa1, c_mfa2 = st.columns(2)
                        with c_mfa1:
                            if st.button("Reenviar código", key="btn_mfa_reenviar", use_container_width=True):
                                ok_r, msg_r2 = solicitar_codigo_2fa(_mfa.get("_access_token", ""))
                                if ok_r:
                                    st.success(msg_r2)
                                else:
                                    st.error(msg_r2)
                        with c_mfa2:
                            if st.button("Cancelar", key="btn_mfa_cancelar", use_container_width=True):
                                st.session_state.pop("mfa_pendente", None)
                                st.rerun()
                    else:
                        with st.form("form_login"):
                            email_login = st.text_input("E-mail cadastrado", placeholder="seuemail@empresa.com.br", key="email_login_input")
                            senha_login = st.text_input("Senha", type="password", placeholder="Sua senha")
                            if st.form_submit_button("Acessar plataforma", use_container_width=True):
                                if not email_login or not senha_login:
                                    st.warning("Informe seu e-mail e senha.")
                                else:
                                    ok, resultado = autenticar_usuario(email_login, senha_login)
                                    if ok:
                                        _precisa, _primeiro = avaliar_dispositivo(
                                            resultado["id"],
                                            st.session_state.get("_disp_token"),
                                            resultado.get("_conta_criada_em", ""),
                                        )
                                        if not _precisa:
                                            if _primeiro:
                                                _ip_l, _ua_l = _ip_e_user_agent_atual()
                                                registrar_dispositivo(resultado["id"], st.session_state.get("_disp_token"), _ua_l)
                                            st.session_state["usuario"] = resultado
                                            _iniciar_sessao_unica("login_senha")
                                            st.rerun()
                                        else:
                                            ok_env, msg_env = solicitar_codigo_2fa(resultado.get("_access_token", ""))
                                            if ok_env:
                                                st.session_state["mfa_pendente"] = resultado
                                                st.rerun()
                                            else:
                                                st.error("Não foi possível enviar o código de confirmação. Tente novamente em instantes.")
                                    else:
                                        st.error(resultado)

                    with st.expander("Esqueci minha senha"):
                        email_rec = st.text_input("Informe seu e-mail cadastrado", value=st.session_state.get("email_login_input", ""), key="rec_email_input", help="Confira também a caixa de spam/lixo eletrônico. O link tem validade limitada.")
                        if st.button("Enviar link de recuperação", key="btn_enviar_rec", use_container_width=True):
                            if email_rec:
                                ok_s, msg_s = solicitar_recuperacao_senha(email_rec)
                                if ok_s:
                                    st.success(msg_s)
                                else:
                                    st.error(msg_s)
                            else:
                                st.warning("Digite o e-mail acima.")

                    with st.expander("Não recebeu o e-mail de ativação?"):
                        email_reenvio = st.text_input("Digite seu e-mail cadastrado", value=st.session_state.get("email_login_input", ""), key="reenvio_email", help="Confira também a caixa de spam/lixo eletrônico.")
                        if st.button("Reenviar link de confirmação", use_container_width=True):
                            if email_reenvio:
                                _, msg_r = reenviar_email_confirmacao(email_reenvio)
                                st.info(msg_r)
                            else:
                                st.warning("Informe o e-mail acima.")

                else:
                    st.markdown(
                        """
                        <div style="background-color: #FEF2F2; border: 1.5px solid #FECACA; border-radius: 10px;
                                    padding: 10px 14px; margin-bottom: 10px; text-align: center;">
                            <span style="color: #B91C1C; font-weight: 800; font-size: 13.5px; display: block;">
                                🎁 7 Dias Grátis: Sem Cartão de Crédito
                            </span>
                            <span style="color: #7F1D1D; font-size: 12px;">
                                Explore +2,29 milhões de empresas no RJ e aborde direto no WhatsApp.
                            </span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    resultado_cadastro = st.session_state.pop("cadastro_resultado", None)
                    if resultado_cadastro:
                        ok_cadastro, msg_cadastro = resultado_cadastro
                        if ok_cadastro:
                            st.success(msg_cadastro)
                        else:
                            st.error(msg_cadastro)
                    with st.form("form_cadastro"):
                        email_cad = st.text_input("Seu melhor E-mail *", placeholder="seuemail@empresa.com.br")
                        senha_cad = st.text_input("Crie uma Senha (mín. 6 caracteres) *", type="password")
                        st.caption("Só isso para começar. Nome, CPF/CNPJ e WhatsApp você pode completar depois, antes de assinar.")
                        with st.expander("Completar agora (opcional)"):
                            nome_cad = st.text_input("Nome Completo ou Razão Social (opcional)")
                            doc_cad = st.text_input("CPF ou CNPJ (opcional)", placeholder="Somente números ou formatado", help="Se informar agora, validamos e garantimos que não haja outra conta com o mesmo documento.")
                            whats_cad = st.text_input("WhatsApp com DDD (opcional)", placeholder="(21) 99999-9999", help="Usado apenas para suporte e avisos da sua conta. Sem spam.")
                        st.caption(
                            "Ao clicar em cadastrar, o Termo de Aceite será apresentado "
                            "e você precisará confirmar que leu para concluir."
                        )

                        if st.form_submit_button("Começar 7 dias grátis", use_container_width=True):
                            st.session_state.pop("cadastro_pendente", None)
                            if not (email_cad and senha_cad):
                                st.warning("Informe seu e-mail e crie uma senha para começar.")
                            elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email_cad.strip()):
                                st.warning("Informe um endereço de e-mail válido.")
                            elif len(senha_cad) < 6:
                                st.warning("A senha deve ter no mínimo 6 caracteres.")
                            else:
                                # Não cadastra ainda: guarda o pendente e abre o
                                # popup do termo. A conclusão acontece só após
                                # a confirmação de leitura.
                                st.session_state["cadastro_pendente"] = {
                                    "nome": nome_cad,
                                    "email": email_cad,
                                    "cpf_cnpj": doc_cad,
                                    "whatsapp": whats_cad,
                                    "senha": senha_cad,
                                }
                                st.session_state["termo_abertura"] = (
                                    st.session_state.get("termo_abertura", 0) + 1
                                )
                    if st.session_state.get("cadastro_pendente"):
                        _popup_termo_aceite()

            with st.expander("Termos e privacidade (resumo)"):
                st.write(
                    "O Torozin organiza dados públicos de empresas (base de CNPJs) para prospecção B2B no RJ. "
                    "Seus dados de cadastro (e-mail e, quando informados, nome, CPF/CNPJ e WhatsApp) são usados para criar e proteger sua conta, "
                    "prestar suporte e processar a assinatura, sem venda dos seus dados pessoais. "
                    "O teste dura 7 dias, sem cartão; depois, o PRO custa "
                    f"{f'R$ {valor_mensal_pro():,.2f}'.replace('.', ',')}/mês e pode ser cancelado "
                    "mantendo o acesso até o fim do período já pago. Quem assinar até 31/12/2026 garante "
                    "R$ 29,90/mês travado por 12 meses. Dúvidas: suporte pelo WhatsApp abaixo."
                )
                st.markdown(
                    "[Condições Gerais](https://torozin.com.br/condicoes-gerais.pdf) · "
                    "[Política de Privacidade](https://torozin.com.br/privacidade/)"
                )
            st.markdown(
                f"""
                <div style="text-align: center; margin-top: 14px; padding-top: 10px; border-top: 1px solid #E2E8F0;">
                    <span style="font-size: 13px; color: #64748B; display: block; margin-bottom: 6px;">
                        Dúvidas ou suporte comercial:
                    </span>
                    <a href="https://wa.me/5521992480808?text=Ol%C3%A1%2C%20preciso%20de%20ajuda%20com%20o%20Torozin!" 
                       target="_blank" rel="noopener noreferrer" class="wpp-suporte-link">
                        {SVG_WHATSAPP}
                        <span>(21) 99248-0808</span>
                    </a>
                </div>
                """,
                unsafe_allow_html=True,
            )
    st.stop()

# ==============================================================================
# 2. VERIFICAÇÃO DE PLANO (FREE TRIAL 7 DIAS vs PRO vs EXPIRADO)
# ==============================================================================
usuario = verificar_status_acesso(st.session_state["usuario"])
if not str(usuario.get("nome") or "").strip():
    usuario["nome"] = str(usuario.get("email") or "Usuário Torozin").split("@", 1)[0]
st.session_state["usuario"] = usuario

# Sessao unica: se a conta foi acessada em outro aparelho ou navegador,
# esta sessao e encerrada aqui (com aviso na tela de login).
_verificar_sessao_unica()

# Com o usuario logado, garante o cookie do aparelho confiavel do 2FA.
if st.session_state.get("usuario"):
    _gravar_cookie_dispositivo()

# Grava/atualiza o cookie de sessao (7 dias) quando ha token novo.
# O refresh token do Supabase rotaciona a cada retomada: se o cookie nao
# for regravado com o token novo, a proxima abertura (o F5) tenta um
# token morto e a sessao cai. Por isso a gravacao usa os DOIS canais
# (CookieManager e script document.cookie) sempre que o token muda,
# inclusive nas execucoes seguintes a uma retomada por cookie: o token
# novo chega aqui pelo _refresh_token que restaurar_sessao devolve no
# dict do usuario (e que verificar_status_acesso preserva).
_tok_atual = (st.session_state.get("usuario") or {}).get("_refresh_token")
if _tok_atual and st.session_state.get("_cookie_gravado") != _tok_atual:
    st.session_state["_cookie_gravado"] = _tok_atual
    st.session_state["_cookie_ignorar"] = False
    if _cookie_manager is not None:
        try:
            _cookie_manager.set(
                cookie="torozin_sessao",
                val=_tok_atual,
                expires_at=datetime.now() + timedelta(days=7),
                secure=True,
                same_site="lax",
            )
        except Exception:
            pass
    components.html(
        "<script>document.cookie='torozin_sessao=" + _tok_atual + "; max-age=604800; path=/; SameSite=Lax; Secure';</script>",
        height=0,
    )

# Cookie marcador de linhagem da sessao unica: guarda neste navegador o
# sessao_token da sessao que ele estabeleceu (login com senha, retomada
# ou adocao), para a proxima retomada reconhecer a propria linhagem sem
# rotacionar o token. A funcao grava apenas quando o token muda.
_gravar_cookie_marcador(st.session_state.get("sessao_token"))

# Mantem a sessao viva: ping leve a cada 30s evita queda por inatividade
# do websocket (celular bloqueado, troca de app, rede instavel).
components.html(
    """
    <script>
    setInterval(function(){ fetch(window.parent.location.href, {method:'HEAD', cache:'no-store'}).catch(function(){}); }, 30000);
    document.addEventListener('visibilitychange', function(){
      if (!document.hidden) { fetch(window.parent.location.href, {method:'HEAD', cache:'no-store'}).catch(function(){}); }
    });
    </script>
    """,
    height=0,
)
user_id_atual = usuario["id"]

# Persistencia por usuario: alertas e exclusoes salvos na conta.
# Se as tabelas ainda nao existirem no Supabase, segue apenas na sessao.
if st.session_state.get("persistencia_user_id") != user_id_atual:
    _alertas_salvos = listar_alertas_busca(user_id_atual)
    if _alertas_salvos is not None:
        st.session_state["alertas_busca"] = _alertas_salvos
    _excluidos_salvos = listar_cnpjs_excluidos(user_id_atual)
    if _excluidos_salvos is not None:
        st.session_state["cnpjs_excluidos"] = _excluidos_salvos
    # Mensagem padrao do WhatsApp salva na conta (leitura unica no login).
    _config_wpp_salva = obter_config_wpp(user_id_atual)
    if _config_wpp_salva is not None:
        st.session_state["config_wpp"] = _config_wpp_salva
    st.session_state["persistencia_user_id"] = user_id_atual

# Cabeçalho logado compacto: primeiro nome + plano curto + Sair discreto.
_primeiro_nome = str(usuario.get("nome") or "Usuário").strip().split(" ")[0]
if usuario.get("vitalicio"):
    _plano_curto = "Vitalício"
elif usuario["pode_exportar"]:
    if usuario.get("renovacao_automatica"):
        _plano_curto = f"PRO até {usuario.get('data_fim_fmt', 'não informada')}"
    else:
        _plano_curto = f"PRO cancelado, ativo até {usuario.get('data_fim_fmt', 'não informada')}"
elif usuario["acesso_liberado"]:
    _plano_curto = f"Teste grátis: {usuario['dias_restantes']} dia(s)"
else:
    _plano_curto = "Acesso expirado"
col_titulo, col_sair = st.columns([5, 1])
with col_titulo:
    st.header("Torozin", anchor=False)
    st.caption(f"**{_primeiro_nome}** · {_plano_curto}")
with col_sair:
    if st.button("Sair", icon=":material/logout:", use_container_width=True):
        # Logout manual tambem limpa o token da sessao unica no banco.
        try:
            limpar_sessao_unica(user_id_atual)
        except Exception:
            pass
        st.session_state.pop("sessao_token", None)
        st.session_state.pop("_sessao_verificada_em", None)
        # Apaga o cookie de sessao e o marcador de linhagem neste navegador.
        _apagar_cookies_sessao()
        st.session_state["usuario"] = None
        # Nao relogar sozinho nesta sessao se o frontend ainda devolver o
        # cookie antigo antes de a exclusao fazer efeito.
        st.session_state["_cookie_ignorar"] = True
        st.session_state.pop("_cookie_gravado", None)
        st.session_state.pop("_cookie_token_tentado", None)
        if "df_tarefas_cache" in st.session_state:
            del st.session_state["df_tarefas_cache"]
        for _chave_sessao in ("alertas_busca", "cnpjs_excluidos", "persistencia_user_id", "config_wpp"):
            st.session_state.pop(_chave_sessao, None)
        st.rerun()

# Tela de bloqueio caso os 7 dias gratuitos (ou a vigência paga) tenham expirado -> exibe checkout direto
if not usuario["acesso_liberado"]:
    with st.container(border=True):
        st.subheader("🔒 Sua vigência de acesso chegou ao fim")
        st.write(
            "Para continuar acessando o mapa interativo, filtros avançados, radar de sócios e liberar a "
            "**exportação de leads em CSV e Excel**, aproveite nossa condição promocional abaixo:"
        )
        renderizar_checkout_pro(usuario, user_id_atual, chave_prefixo="bloqueio")
    st.stop()

# ==============================================================================
# 3. SINCRONIZAÇÃO DA BASE PARQUET (HUGGING FACE)
# ==============================================================================
ARQUIVO_PARQUET = "leads_rj_completo.parquet"
logger = logging.getLogger("torozin.sync")
HF_TOKEN = st.secrets.get("HF_TOKEN", "")


def _parquet_valido(caminho, tamanho_esperado=None):
    """Valida tamanho e a assinatura PAR1 no início e no fim do arquivo.

    Um download interrompido ou uma página de erro salva com extensão
    .parquet não passa aqui, evitando que o DuckDB quebre ao ler a base.
    """
    try:
        tamanho = os.path.getsize(caminho)
    except OSError:
        return False
    if tamanho < 8:
        return False
    if tamanho_esperado and tamanho != tamanho_esperado:
        return False
    try:
        with open(caminho, "rb") as arquivo:
            if arquivo.read(4) != b"PAR1":
                return False
            arquivo.seek(-4, os.SEEK_END)
            return arquivo.read(4) == b"PAR1"
    except OSError:
        return False


def _descartar_arquivo(caminho):
    try:
        os.remove(caminho)
    except OSError:
        pass


# Base local inválida (ex.: download parcial de uma execução anterior) é
# descartada para forçar um novo download, em vez de quebrar no DuckDB.
if os.path.exists(ARQUIVO_PARQUET) and not _parquet_valido(ARQUIVO_PARQUET):
    _descartar_arquivo(ARQUIVO_PARQUET)

if not os.path.exists(ARQUIVO_PARQUET):
    url_parquet = st.secrets.get("PARQUET_URL", "")
    if not url_parquet:
        st.error("Base de dados não encontrada e 'PARQUET_URL' não configurado.")
        st.stop()

    # Trava entre sessoes: varias sessoes do mesmo processo baixando ao
    # mesmo tempo para o mesmo temporario corrompem o arquivo (ja gerou
    # temporario maior que a base). Uma sessao baixa; as outras esperam
    # a base oficial aparecer.
    _lock_sync = f"{ARQUIVO_PARQUET}.lock"
    _dono_lock = False
    for _espera in range(72):
        if os.path.exists(ARQUIVO_PARQUET):
            break
        try:
            _fd = os.open(_lock_sync, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(_fd)
            _dono_lock = True
            break
        except FileExistsError:
            time.sleep(5)
    if not _dono_lock and not os.path.exists(ARQUIVO_PARQUET):
        st.error(
            "A base está sendo sincronizada em outra sessão. "
            "Atualize a página em alguns instantes."
        )
        st.stop()

    arquivo_tmp = f"{ARQUIVO_PARQUET}.tmp.{os.getpid()}"
    # Se outra sessao concluiu enquanto esta esperava, nao baixa de novo.
    baixado = bool(os.path.exists(ARQUIVO_PARQUET) and not _dono_lock)
    tamanho_esperado = None
    with st.spinner("O Torozin está sincronizando a base de dados do Estado do RJ..."):
        for _tentativa in range(0 if baixado else 6):
            try:
                ja_tem = os.path.getsize(arquivo_tmp) if os.path.exists(arquivo_tmp) else 0
            except OSError:
                ja_tem = 0
            if tamanho_esperado and ja_tem > tamanho_esperado:
                _descartar_arquivo(arquivo_tmp)
                ja_tem = 0
            try:
                req = urllib.request.Request(url_parquet)
                if HF_TOKEN:
                    req.add_header("Authorization", f"Bearer {HF_TOKEN}")
                if ja_tem:
                    req.add_header("Range", f"bytes={ja_tem}-")
                with urllib.request.urlopen(req, timeout=120) as resp:
                    status = getattr(resp, "status", 200)
                    if ja_tem and status != 206:
                        # Servidor ignorou o Range: recomeca do zero.
                        ja_tem = 0
                    if status == 200:
                        cl = resp.headers.get("Content-Length")
                        tamanho_esperado = int(cl) if cl else None
                    elif status == 206 and tamanho_esperado is None:
                        cr = resp.headers.get("Content-Range", "")
                        if "/" in cr:
                            try:
                                tamanho_esperado = int(cr.rsplit("/", 1)[1])
                            except ValueError:
                                pass
                    with open(arquivo_tmp, "ab" if ja_tem else "wb") as out_file:
                        while True:
                            bloco = resp.read(1024 * 1024)
                            if not bloco:
                                break
                            out_file.write(bloco)
            except Exception:
                # Mantem o parcial: a proxima tentativa retoma dele.
                logger.exception(
                    "Falha ao baixar a base (tentativa %s de 6)", _tentativa + 1
                )
                if _tentativa < 5:
                    time.sleep(5)
                continue

            # Só promove o temporário a base oficial se estiver íntegro.
            if _parquet_valido(arquivo_tmp, tamanho_esperado):
                os.replace(arquivo_tmp, ARQUIVO_PARQUET)
                baixado = True
                break
            try:
                _tam = os.path.getsize(arquivo_tmp)
            except OSError:
                _tam = -1
            logger.warning(
                "Base incompleta na tentativa %s de 6: esperado=%s obtido=%s",
                _tentativa + 1,
                tamanho_esperado,
                _tam,
            )
            if tamanho_esperado and _tam == tamanho_esperado:
                # Tamanho certo mas conteudo invalido: nao adianta retomar.
                _descartar_arquivo(arquivo_tmp)
            if _tentativa < 5:
                time.sleep(5)

    if _dono_lock:
        _descartar_arquivo(_lock_sync)
    if not baixado and not os.path.exists(ARQUIVO_PARQUET):
        st.error(
            "Não foi possível sincronizar a base de dados agora. "
            "Atualize a página em alguns instantes para tentar de novo."
        )
        st.stop()

# ==============================================================================
# 3.1 COMPATIBILIDADE DE SCHEMA DA BASE PARQUET
# ==============================================================================
# A base antiga e a base nova (carga de 16/12) tem colunas diferentes:
#   antiga: telefone_contato (unico), sem cnae_principal, capital_social
#           em texto brasileiro ("R$ 10.000,00").
#   nova:   telefone_1_formatado e telefone_2_formatado separados,
#           cnae_principal (codigo de 7 digitos), capital_valor numerico,
#           e colunas extras que o app nao usa (razao_social, email, uf,
#           cep, geo_nivel).
# Em vez de espalhar condicionais pelas consultas, o app detecta as
# colunas reais do parquet uma vez e monta expressoes SQL equivalentes.
# Assim nenhuma consulta cita coluna que nao existe na base carregada
# (foi a falta de telefone_contato na base nova que quebrou a lista de
# leads com BinderException) e a base antiga continua funcionando.
def _colunas_do_parquet():
    try:
        with duckdb.connect(database=":memory:") as _con_schema:
            _linhas = _con_schema.execute(
                f"DESCRIBE SELECT * FROM '{ARQUIVO_PARQUET}'"
            ).fetchall()
        return {str(_r[0]).lower() for _r in _linhas}
    except Exception:
        return set()


COLUNAS_PARQUET = _colunas_do_parquet()
TEM_CNAE_PRINCIPAL = "cnae_principal" in COLUNAS_PARQUET

if "telefone_contato" in COLUNAS_PARQUET:
    EXPR_TELEFONE_CONTATO = "CAST(telefone_contato AS VARCHAR)"
elif "telefone_1_formatado" in COLUNAS_PARQUET and "telefone_2_formatado" in COLUNAS_PARQUET:
    # Telefone de contato derivado: o primeiro formatado nao vazio,
    # caindo para o segundo quando o primeiro esta vazio ou nulo.
    EXPR_TELEFONE_CONTATO = (
        "COALESCE(NULLIF(TRIM(CAST(telefone_1_formatado AS VARCHAR)), ''), "
        "CAST(telefone_2_formatado AS VARCHAR))"
    )
elif "telefone_1_formatado" in COLUNAS_PARQUET:
    EXPR_TELEFONE_CONTATO = "CAST(telefone_1_formatado AS VARCHAR)"
elif "telefone_2_formatado" in COLUNAS_PARQUET:
    EXPR_TELEFONE_CONTATO = "CAST(telefone_2_formatado AS VARCHAR)"
else:
    EXPR_TELEFONE_CONTATO = "CAST(NULL AS VARCHAR)"

if TEM_CNAE_PRINCIPAL:
    EXPR_CNAE_CODIGO = "CAST(cnae_principal AS VARCHAR)"
else:
    # Base antiga sem a coluna: o codigo so aparece embutido no texto
    # "CNAE 1234567" das atividades que a tabela CNAE nao resolveu.
    EXPR_CNAE_CODIGO = (
        "regexp_extract(coalesce(atividade_principal, ''), 'CNAE ([0-9]{7})', 1)"
    )

# Capital numerico direto na base nova; na antiga, o score continua
# interpretando o texto de capital_social como sempre fez.
EXPR_CAPITAL_VALOR = (
    "COALESCE(TRY_CAST(capital_valor AS DOUBLE), 0.0)"
    if "capital_valor" in COLUNAS_PARQUET else None
)

# ==============================================================================
# 4. CONTROLE DE TAREFAS ISOLADO POR USUÁRIO (SUPABASE)
# ==============================================================================
COLUNAS_CONTATOS = ["cnpj", "empresa", "status", "data_retorno", "observacao", "data_contato"]


def carregar_tarefas_df(forcar_reload: bool = False) -> pd.DataFrame:
    if not forcar_reload and st.session_state.get("tarefas_user_id") == user_id_atual and "df_tarefas_cache" in st.session_state:
        return st.session_state["df_tarefas_cache"]

    registros = listar_tarefas_usuario(user_id_atual)
    if not registros:
        df_c = pd.DataFrame(columns=COLUNAS_CONTATOS, dtype=str)
    else:
        linhas = []
        for r in registros:
            dt_ret = ""
            if r.get("data_retorno"):
                try:
                    dt_ret = datetime.strptime(str(r["data_retorno"])[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
                except ValueError:
                    dt_ret = str(r["data_retorno"])

            dt_att = ""
            if r.get("atualizado_em"):
                try:
                    dt_iso = str(r["atualizado_em"]).replace("Z", "+00:00")
                    dt_att = (datetime.fromisoformat(dt_iso) - __import__("datetime").timedelta(hours=3)).strftime("%d/%m/%Y %H:%M")
                except ValueError:
                    dt_att = str(r["atualizado_em"])[:16]

            linhas.append({
                "cnpj": str(r.get("cnpj", "")),
                "empresa": str(r.get("nome_empresa", "")),
                "status": str(r.get("status_contato", "")),
                "data_retorno": dt_ret,
                "observacao": str(r.get("observacao", "") or ""),
                "data_contato": dt_att,
            })
        df_c = pd.DataFrame(linhas, columns=COLUNAS_CONTATOS, dtype=str).fillna("")

    st.session_state["tarefas_user_id"] = user_id_atual
    st.session_state["df_tarefas_cache"] = df_c
    return df_c


def salvar_contato_usuario(cnpj: str, empresa: str, status: str, data_retorno_str: str, observacao: str):
    if status == "Remover Marcação (Pendente)":
        remover_tarefa_usuario(user_id_atual, cnpj)
    else:
        data_iso = None
        if data_retorno_str:
            try:
                data_iso = datetime.strptime(data_retorno_str.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
            except ValueError:
                data_iso = None

        salvar_tarefa_usuario(
            user_id=user_id_atual,
            cnpj=cnpj,
            nome_empresa=empresa,
            status_contato=status,
            data_retorno=data_iso,
            observacao=observacao,
        )
    carregar_tarefas_df(forcar_reload=True)


df_contatos = carregar_tarefas_df()

# --- CONFIGURAÇÃO DE MENSAGEM PADRÃO DO WHATSAPP (POR USUÁRIO) ---
# Persistida na conta (tabela config_wpp, leitura no login acima). Se a
# tabela ainda nao existir ou nao houver mensagem salva, vale a sessao.
MENSAGEM_WPP_PADRAO = "Olá {socio}, tudo bem? Gostaria de falar com o responsável pela empresa {empresa}."
# Texto atrativo para prospectar contadores, usado como mensagem da conta
# do Erick (primeiro cliente). A semente definitiva esta no SQL; aqui ele
# tambem e gravado via salvar_config_wpp no primeiro login dele sem
# mensagem salva, se a tabela ja existir.
MENSAGEM_WPP_CONTADORES = (
    "Fala {socio}, tudo bem? Sou o Erick, do Torozin. Com a reforma tributária virando em 2027, muita empresa aí de {bairro} vai precisar revisar regime, nota e preço, "
    "e quem orientar esse cliente primeiro sai na frente. No Torozin você encontra essas empresas por bairro, com WhatsApp do sócio, pra abordar antes da concorrência. "
    "Quer testar 7 dias grátis, sem cartão, na {empresa}? "
    "E pra te ajudar nessa conversa, vou te enviar um material informativo sobre a reforma tributária que preparamos na plataforma, pra você encaminhar pros seus clientes."
)
if "config_wpp" not in st.session_state:
    _template_inicial = MENSAGEM_WPP_PADRAO
    if str(usuario.get("email") or "").strip().lower() == "derladie@gmail.com":
        _config_erick = {"habilitado": True, "template": MENSAGEM_WPP_CONTADORES}
        if salvar_config_wpp(user_id_atual, _config_erick):
            st.session_state["config_wpp"] = _config_erick
        else:
            # Tabela ainda nao criada: ao menos a sessao dele ja usa o texto.
            _template_inicial = MENSAGEM_WPP_CONTADORES
    if "config_wpp" not in st.session_state:
        st.session_state["config_wpp"] = {"habilitado": True, "template": _template_inicial}
config_wpp = st.session_state["config_wpp"]


# --- CAPITALIZAÇÃO NATURAL PT-BR ---
# A base de CNPJs traz nomes em CAIXA ALTA ("SENADOR VASCONCELOS",
# "A&S ENGENHARIA E CONSTRUCAO"). formatar_nome_pt devolve a grafia
# natural: preposições minúsculas no meio, siglas preservadas e um
# dicionário curto de palavras frequentes com acento (a base pública
# vem sem acentos). Se o texto já estiver em caixa mista, volta igual.
_PREPOSICOES_PT = {"de", "da", "do", "das", "dos", "e"}
_SIGLAS_PT = {"LTDA", "ME", "EPP", "EIRELI", "S/A", "SA", "RJ", "CNPJ", "CPF"}
_PALAVRAS_COM_ACENTO = {
    "CONSTRUCAO": "Construção", "COMERCIO": "Comércio", "INDUSTRIA": "Indústria",
    "SERVICOS": "Serviços", "SERVICO": "Serviço", "LOGISTICA": "Logística",
    "ALIMENTACAO": "Alimentação", "EDUCACAO": "Educação", "SAUDE": "Saúde",
    "INFORMATICA": "Informática", "TECNOLOGIA": "Tecnologia",
    "ELETRICA": "Elétrica", "ELETRICO": "Elétrico", "MECANICA": "Mecânica",
    "MECANICO": "Mecânico", "HIDRAULICA": "Hidráulica", "FARMACIA": "Farmácia",
    "OTICA": "Ótica", "MEDICA": "Médica", "MEDICO": "Médico",
    "CLINICA": "Clínica", "ESTETICA": "Estética", "GESTAO": "Gestão",
    "PRODUCAO": "Produção", "DISTRIBUICAO": "Distribuição",
    "IMPORTACAO": "Importação", "EXPORTACAO": "Exportação",
    "ADMINISTRACAO": "Administração", "REPRESENTACOES": "Representações",
    "REPRESENTACAO": "Representação", "SOLUCOES": "Soluções",
    "AGENCIA": "Agência", "SAO": "São", "JOAO": "João", "JOSE": "José",
    "ANDRE": "André", "VITORIA": "Vitória",
    # Municípios do RJ sem acento na base (valem para {cidade}, resumo
    # de filtro, cards e popups; os filtros internos seguem com o valor
    # original da base, sem acento)
    "NITEROI": "Niterói", "GONCALO": "Gonçalo", "IGUACU": "Iguaçu",
    "PETROPOLIS": "Petrópolis", "MACAE": "Macaé",
    "TERESOPOLIS": "Teresópolis", "NILOPOLIS": "Nilópolis",
    "MARICA": "Maricá", "ITABORAI": "Itaboraí",
    "SEROPEDICA": "Seropédica", "ITAGUAI": "Itaguaí", "MAGE": "Magé",
    "TANGUA": "Tanguá", "QUISSAMA": "Quissamã", "FIDELIS": "Fidélis",
    "ANTONIO": "Antônio", "PADUA": "Pádua", "MURIAE": "Muriaé",
    "PORCIUNCULA": "Porciúncula", "SEBASTIAO": "Sebastião",
    "TRES": "Três", "PARAIBA": "Paraíba", "PIRAI": "Piraí",
    "VALENCA": "Valença",
}


def formatar_nome_pt(texto) -> str:
    bruto = str(texto or "").strip()
    if not bruto:
        return ""
    letras = [c for c in bruto if c.isalpha()]
    if letras and sum(1 for c in letras if c.isupper()) / len(letras) < 0.7:
        return bruto
    saida = []
    for i, token in enumerate(bruto.split()):
        chave = token.upper().strip(".,")
        if chave in _SIGLAS_PT:
            saida.append(chave)
        elif chave in _PALAVRAS_COM_ACENTO:
            saida.append(_PALAVRAS_COM_ACENTO[chave])
        elif chave.lower() in _PREPOSICOES_PT and i > 0:
            saida.append(chave.lower())
        elif chave.endswith("CAO") and len(chave) > 4:
            saida.append(chave[:-3].capitalize() + "ção")
        else:
            saida.append(
                re.sub(r"[A-ZÀ-ÖØ-Þ]+", lambda m: m.group(0).capitalize(), token.upper())
            )
    return " ".join(saida)


def formatar_mensagem_whatsapp(template: str, empresa: str, socio: str, bairro: str, cidade: str) -> str:
    primeiro_nome = (
        formatar_nome_pt(str(socio).replace(".", "").strip()).split(" ")[0]
        if socio and "não" not in str(socio).lower()
        else ""
    )
    texto = template.replace("{empresa}", formatar_nome_pt(empresa))
    texto = texto.replace("{socio}", primeiro_nome)
    texto = texto.replace("{bairro}", formatar_nome_pt(bairro))
    texto = texto.replace("{cidade}", formatar_nome_pt(cidade))
    texto = re.sub(r"\s+,", ",", texto)
    texto = re.sub(r"\s{2,}", " ", texto).strip()
    return texto


def faixa_prioridade(pontos) -> str:
    try:
        v = int(pontos)
    except Exception:
        return "C"
    return "A" if v >= 75 else ("B" if v >= 50 else "C")


def motivos_prioridade(row) -> list:
    motivos = []
    tel = re.sub(r"\D", "", str(row.get("Telefone", "")))
    if len(tel) == 11 and tel[2] == "9" and len(set(tel[-8:])) > 1:
        motivos.append("Celular válido")
    socio = str(row.get("Sócio-Administrador", "")).strip()
    if socio and "não" not in socio.lower() and socio.lower() != "nan":
        motivos.append("Sócio identificado")
    try:
        abertura = pd.to_datetime(str(row.get("Abertura", "")), format="%d/%m/%Y", errors="coerce")
        if pd.notna(abertura):
            dias = (pd.Timestamp.today().normalize() - abertura).days
            if dias <= 90:
                motivos.append(f"Aberta há {max(dias, 0)} dias")
            elif dias <= 365:
                motivos.append("Aberta no último ano")
    except Exception:
        pass
    endereco = str(row.get("Endereço Completo", "")).strip()
    if len(endereco) > 12 and endereco.lower() != "nan":
        motivos.append("Endereço completo")
    return motivos


def montar_link_whatsapp(telefone_str: str, empresa: str, socio: str, bairro: str, cidade: str) -> str:
    digitos = re.sub(r"\D", "", str(telefone_str))
    if len(digitos) in (10, 11):
        digitos = "55" + digitos
    if len(digitos) < 12 or len(set(digitos[-8:])) == 1:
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


CHAVES_FILTRO_FILA = [
    "f_municipio", "f_bairro", "f_status", "f_abertura", "f_rua", "f_busca",
    "f_celular", "f_socio", "f_prioridade_a", "f_raio", "f_ordem", "f_grupo", "f_porte",
    "f_natureza", "f_idade", "f_capital", "f_atividade", "termo_segmento",
]

# Chaves de filtro que sao WIDGETS de verdade (selectbox/text_input).
# Elas vivem na sessao com sufixo de geracao: "f_rua__g3". As demais
# chaves de CHAVES_FILTRO_FILA (f_celular, f_socio, f_prioridade_a e
# termo_segmento) sao estado logico, sem widget, e ficam sem sufixo.
CHAVES_WIDGET_FILTRO = [
    "f_municipio", "f_bairro", "f_status", "f_abertura", "f_rua", "f_busca",
    "f_raio", "f_ordem", "f_grupo", "f_porte",
    "f_natureza", "f_idade", "f_capital", "f_atividade",
]

# Defaults reais de cada widget de filtro: e o valor com que o widget
# nasce quando a chave nao existe (primeira opcao do selectbox, texto
# vazio). limpar_filtros atribui estes valores explicitamente nas
# chaves da NOVA geracao, antes de qualquer widget ser desenhado.
DEFAULTS_WIDGET_FILTRO = {
    "f_bairro": "Todos",
    "f_status": "Todos",
    "f_abertura": "Todas as Datas",
    "f_rua": "",
    "f_busca": "",
    "f_raio": "Desativado",
    "f_ordem": "Maior Prioridade Torozin",
    "f_grupo": "Todas as empresas",
    "f_porte": "Todas",
    "f_natureza": "Todas",
    "f_idade": "Todas",
    "f_capital": "Todas",
    "f_atividade": "Todas",
    # f_municipio nao entra: o default dele e a primeira opcao da lista
    # dinamica (Rio de Janeiro, a maior cidade), que so existe na hora
    # de desenhar. Sem chave na sessao, o selectbox nasce nela sozinho.
}


def _fk(nome):
    """Chave de sessao (com geracao) de um widget de filtro."""
    return f"{nome}__g{st.session_state.get('filtros_gen', 0)}"


def _ler_filtro(nome, padrao=None):
    if nome in CHAVES_WIDGET_FILTRO:
        return st.session_state.get(_fk(nome), padrao)
    return st.session_state.get(nome, padrao)


def _definir_filtro(nome, valor):
    if nome in CHAVES_WIDGET_FILTRO:
        st.session_state[_fk(nome)] = valor
    else:
        st.session_state[nome] = valor


def _remover_filtro(nome):
    if nome in CHAVES_WIDGET_FILTRO:
        st.session_state.pop(_fk(nome), None)
    st.session_state.pop(nome, None)


def limpar_filtros():
    # Callback do botao (roda ANTES de qualquer widget do rerun).
    # Reset robusto, em tres camadas:
    # 1) Nova geracao: todos os widgets de filtro renascem com chave
    #    nova, sem valor herdado. So dar pop() nas chaves antigas nao
    #    bastava: o Streamlit redesenhava selectbox e text_input com o
    #    valor anterior (foi o que manteve "Recem-Abertas: Ultimos 90
    #    dias" ativo e os textos preenchidos apos limpar).
    # 2) Defaults explicitos ja gravados nas chaves da nova geracao,
    #    para nenhum campo depender de inferencia do Streamlit:
    #    texto livre nasce VAZIO, select nasce na opcao padrao.
    # 3) Estado logico zerado: flags desligadas, modelo removido,
    #    mapa/ponto/bounds limpos, pagina 1.
    st.session_state["filtros_gen"] = int(st.session_state.get("filtros_gen", 0)) + 1
    for _chave_sessao in list(st.session_state.keys()):
        if "__g" in _chave_sessao and _chave_sessao.rsplit("__g", 1)[-1].isdigit():
            # Apaga as chaves de widget de todas as geracoes antigas,
            # para a sessao nao acumular lixo a cada limpeza.
            st.session_state.pop(_chave_sessao, None)
    for _nome, _padrao in DEFAULTS_WIDGET_FILTRO.items():
        st.session_state[_fk(_nome)] = _padrao
    st.session_state["f_celular"] = False
    st.session_state["f_socio"] = False
    st.session_state["f_prioridade_a"] = False
    st.session_state["f_ddd21"] = False
    # Widgets novos da rodada 2: pills de modelos rápidos nascem limpos.
    st.session_state["pills_modelos_rapidos"] = None
    st.session_state.pop("_ultimo_pill_modelo", None)
    st.session_state.pop("termo_segmento", None)
    st.session_state.pop("modelo_cnae_codigos", None)
    st.session_state.pop("modelo_nome", None)
    st.session_state.pop("modelo_busca_ampliada", None)
    st.session_state.pop("modelo_sem_celular", None)
    st.session_state.pop("fila_retorno_snapshot", None)
    st.session_state.pop("ultimo_filtro", None)
    st.session_state.pop("ultimo_cnpj_sincronizado", None)
    st.session_state["pagina_leads"] = 1
    st.session_state["ponto_clicado"] = None
    st.session_state["mapa_viewport"] = None
    st.session_state["mapa_bounds"] = None
    st.session_state["mapa_bounds_filtro"] = None
    st.session_state["cnpj_selecionado_tabela"] = None


def _remover_modelo_rapido():
    # Callback do botão "Remover modelo": roda antes dos widgets, então
    # pode limpar também a seleção das pills de modelos rápidos.
    st.session_state.pop("termo_segmento", None)
    st.session_state.pop("modelo_cnae_codigos", None)
    st.session_state.pop("modelo_nome", None)
    st.session_state["pills_modelos_rapidos"] = None
    st.session_state.pop("_ultimo_pill_modelo", None)


def _selecionar_lead_card(cnpj_lead: str):
    # Botão Atender dos cards da visão Leads (modo Cards): só marca o
    # lead; o painel Atendimento sincroniza pelo cnpj_selecionado_tabela.
    st.session_state["cnpj_selecionado_tabela"] = cnpj_lead


def atender_lead_da_fila(cnpj_lead: str):
    # Guarda o contexto da fila antes de filtrar para o lead, para o
    # "Voltar para fila" restaurar os demais leads. Se ja houver um
    # retrato guardado, ele e o contexto original e nao deve ser
    # sobrescrito pelo filtro ja estreitado neste lead.
    # Tambem leva o usuario para a visao Leads, onde o atendimento abre.
    st.session_state["visao_atual"] = "Leads"
    if "fila_retorno_snapshot" not in st.session_state:
        st.session_state["fila_retorno_snapshot"] = {
            chave: _ler_filtro(chave)
            for chave in CHAVES_FILTRO_FILA
            if _ler_filtro(chave) is not None
        }
    _definir_filtro("f_busca", cnpj_lead)
    st.session_state["ponto_clicado"] = None
    st.session_state["mapa_bounds_filtro"] = None
    st.session_state["pagina_leads"] = 1
    st.session_state["cnpj_selecionado_tabela"] = cnpj_lead


def voltar_para_fila():
    # Restaura apenas os filtros da fila. As tarefas salvas nao sao
    # tocadas: o resultado registrado continua no kanban da carteira e
    # o lead ja atendido nao volta para a fila do dia.
    st.session_state["visao_atual"] = "Fila do dia"
    snapshot = st.session_state.pop("fila_retorno_snapshot", None)
    if snapshot is None:
        return
    for chave in CHAVES_FILTRO_FILA:
        _remover_filtro(chave)
    for chave, valor in snapshot.items():
        _definir_filtro(chave, valor)
    st.session_state["pagina_leads"] = 1
    st.session_state["ponto_clicado"] = None
    st.session_state["mapa_bounds_filtro"] = None
    st.session_state["cnpj_selecionado_tabela"] = None
    st.session_state.pop("ultimo_cnpj_sincronizado", None)


# --- MODELOS RAPIDOS DE BUSCA (ativacao) ---
# Termos tirados da descricao oficial do CNAE na tabela da Receita, que
# e o que a coluna atividade_principal guarda. A palavra do modelo nem
# sempre aparece nela: oficina vira "manutencao e reparacao mecanica de
# veiculos", autopecas vira "pecas e acessorios para veiculos", pet shop
# vira "animais de estimacao" e clinica vira "atividade medica" ou
# "atividade odontologica".
#
# Correcao de robustez (16/12): com strip_accents(atividade_principal)
# ILIKE strip_accents(?) em parametro, Clinicas casou (3.188) mas
# Material, Oficinas e Pet voltaram 0 no app publicado, embora os termos
# existam nas descricoes oficiais. A busca nao depende mais de funcao
# aplicada sobre parametro ligado nem da grafia exata da base: termo e
# coluna passam pela MESMA normalizacao forte (sem acento, minuscula,
# pontuacao virando espaco, espacos colapsados), o termo normalizado em
# Python (_norm_busca) e a coluna em SQL (EXPR_ATIVIDADE_NORM). Se mesmo
# assim a frase completa voltar zero, a consulta tenta de novo com os
# tokens reserva (primeira palavra de cada termo) antes de mostrar 0.
MODELOS_BUSCA = {
    "Restaurantes e bares": "restaurante|lanchonete|servir bebidas|bares",
    "Clínicas e saúde": (
        "clinica|odontolog|atividade medica|atendimento hospitalar|"
        "atencao a saude|area de saude|complementacao diagnostica|"
        "diagnostico por imagem|fisioterapia|psicologia e psicanalise|"
        "nutricao|fonoaudiologia|terapia ocupacional|enfermagem|"
        "praticas integrativas"
    ),
    "Beleza e estética": "cabeleireir|beleza|estetica|manicure",
    "Material de construção": (
        "materiais de construcao|material de construcao|ferragens|"
        "materiais hidraulicos|material eletrico|tintas e materiais|"
        "madeira e artefatos"
    ),
    "Oficinas e autopeças": (
        "manutencao e reparacao|reparacao mecanica|veiculos automotores|"
        "lanternagem|borracharia|alinhamento e balanceamento|"
        "pecas e acessorios|autopecas|oficina"
    ),
    "Pet shops e veterinárias": (
        "veterinari|animais de estimacao|animais vivos|pet shop|"
        "alimentos para animais"
    ),
}

def _norm_busca(texto):
    # Normalizacao dos termos de busca: sem acento, minuscula, qualquer
    # pontuacao virando espaco e espacos repetidos colapsados. Precisa
    # espelhar EXPR_ATIVIDADE_NORM, aplicada na coluna em SQL.
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-z0-9]+", " ", texto.lower())
    return re.sub(r"\s+", " ", texto).strip()


# Expressao SQL que normaliza atividade_principal do mesmo jeito que
# _norm_busca normaliza os termos: strip_accents + lower, pontuacao
# virando espaco e espacos colapsados, com trim nas pontas.
EXPR_ATIVIDADE_NORM = (
    "trim(regexp_replace(regexp_replace("
    "lower(strip_accents(coalesce(atividade_principal, ''))), "
    "'[^a-z0-9]+', ' ', 'g'), ' +', ' ', 'g'))"
)


def _dividir_termos_modelo(texto):
    # Separa os termos do modelo por |, virgula ou ponto e virgula e
    # normaliza cada um. Aceitar virgula importa: se o termo gravado na
    # sessao vier separado por virgulas (como o banner exibe), o split
    # so por | gerava UM termo gigante com todas as palavras juntas,
    # que nao casa com nenhuma atividade e zerava o modelo.
    partes = re.split(r"[|,;]", str(texto or ""))
    termos = [_norm_busca(p) for p in partes]
    return [t for t in termos if t]


def condicao_segmento(termos, usar_tokens_reserva=False):
    # Recebe termos JA normalizados por _norm_busca e devolve
    # (fragmento SQL, parametros) com OR entre eles sobre a coluna
    # normalizada. Cada termo casa de dois jeitos (OR entre eles):
    # pela frase completa OU por todos os tokens significativos do
    # termo presentes na atividade, em qualquer ordem. Isso cobre
    # descricoes oficiais cuja ordem das palavras difere do termo
    # (ex.: "materiais hidraulicos" casa com "comercio varejista de
    # materiais hidraulicos", e "pecas e acessorios" casa mesmo se a
    # base trouxer palavras no meio). Com usar_tokens_reserva, troca
    # cada termo pela sua palavra mais longa (a mais distintiva:
    # ferragens, lanternagem, veterinari, odontolog, construcao...),
    # para a segunda tentativa quando a frase nao casa com nada.
    if usar_tokens_reserva:
        reservas = []
        for t in termos:
            palavras = [p for p in t.split(" ") if len(p) >= 4]
            if palavras:
                reservas.append(max(palavras, key=len))
        termos = [t for t in dict.fromkeys(reservas) if t]
        if not termos:
            return None, []
        fragmento = "(" + " OR ".join([f"{EXPR_ATIVIDADE_NORM} ILIKE ?"] * len(termos)) + ")"
        return fragmento, [f"%{t}%" for t in termos]
    termos = [t for t in termos if t]
    if not termos:
        return None, []
    grupos = []
    parametros = []
    for t in termos:
        tokens = [p for p in t.split(" ") if len(p) >= 3]
        if len(tokens) <= 1:
            grupos.append(f"{EXPR_ATIVIDADE_NORM} ILIKE ?")
            parametros.append(f"%{t}%")
        else:
            por_tokens = " AND ".join([f"{EXPR_ATIVIDADE_NORM} ILIKE ?"] * len(tokens))
            grupos.append(f"({EXPR_ATIVIDADE_NORM} ILIKE ? OR ({por_tokens}))")
            parametros.append(f"%{t}%")
            parametros.extend([f"%{p}%" for p in tokens])
    fragmento = "(" + " OR ".join(grupos) + ")"
    return fragmento, parametros


# --- MODELOS POR CODIGO CNAE (Material e Oficinas) ---
# Material de construcao e Oficinas voltaram 0 por descricao: as
# descricoes oficiais desses CNAEs nao trazem as palavras do modelo.
# Com a coluna cnae_principal na base nova, esses dois modelos filtram
# pelo CODIGO (lista oficial de subclasses CNAE 2.0 abaixo), com a
# busca por descricao como reserva automatica (OR entre as duas).
# CNAE_DESCRICOES guarda a descricao oficial de cada codigo usado,
# para referencia e para a reserva por texto quando a base nao tem a
# coluna de codigo.
CNAE_DESCRICOES = {
    # Material de construcao: varejo
    "4741500": "Comércio varejista de tintas e materiais para pintura",
    "4742300": "Comércio varejista de vidros",
    "4743100": "Comércio varejista de ferragens e ferramentas",
    "4744001": "Comércio varejista de madeiras e artefatos",
    "4744002": "Comércio varejista de materiais hidráulicos",
    "4744003": "Comércio varejista de cal, areia, pedra britada, tijolos e telhas",
    "4744004": "Comércio varejista de cal, areia, pedra britada, tijolos e telhas (outro)",
    "4744005": "Comércio varejista de materiais de construção não especificados anteriormente",
    "4744006": "Comércio varejista de pedras para revestimento",
    "4744099": "Comércio varejista de materiais de construção em geral",
    # Material de construcao: atacado
    "4671100": "Comércio atacadista de madeira e produtos derivados",
    "4672900": "Comércio atacadista de ferragens e ferramentas",
    "4673700": "Comércio atacadista de materiais hidráulicos",
    "4674500": "Comércio atacadista de cimento",
    "4679601": "Comércio atacadista de materiais de construção em geral",
    # Oficinas e autopecas: servicos em veiculos
    "4520001": "Serviços de manutenção e reparação mecânica de veículos automotores",
    "4520002": "Serviços de lanternagem ou funilaria e pintura de veículos automotores",
    "4520003": "Serviços de manutenção e reparação elétrica de veículos automotores",
    "4520004": "Serviços de alinhamento e balanceamento de veículos automotores",
    "4520005": "Serviços de lavagem, lubrificação e polimento de veículos automotores",
    "4520006": "Serviços de borracharia para veículos automotores",
    "4520007": "Serviços de instalação, manutenção e reparação de acessórios para veículos automotores",
    "4520008": "Serviços de capotaria",
    # Oficinas e autopecas: pecas e pneus
    "4530701": "Comércio por atacado de peças e acessórios novos para veículos automotores",
    "4530702": "Comércio por atacado de peças e acessórios usados para veículos automotores",
    "4530703": "Comércio a varejo de peças e acessórios novos para veículos automotores",
    "4530704": "Comércio a varejo de peças e acessórios usados para veículos automotores",
    "4530705": "Comércio a varejo de pneumáticos e câmaras de ar",
    "4530706": "Representantes comerciais e agentes do comércio de peças e acessórios para veículos automotores",
    "4543900": "Manutenção e reparação de motocicletas",
    "2950600": "Recondicionamento e recuperação de motores para veículos automotores",
}

MODELOS_CNAE = {
    "Material de construção": [
        "4741500", "4742300", "4743100", "4744001", "4744002", "4744003",
        "4744004", "4744005", "4744006", "4744099",
        "4671100", "4672900", "4673700", "4674500", "4679601",
    ],
    "Oficinas e autopeças": [
        "4520001", "4520002", "4520003", "4520004", "4520005", "4520006",
        "4520007", "4520008",
        "4530701", "4530702", "4530703", "4530704", "4530705", "4530706",
        "4543900", "2950600",
    ],
}


def condicao_segmento_cnae(codigos):
    # Condicao por codigo CNAE usando a expressao compativel de schema
    # (coluna cnae_principal na base nova, codigo embutido no texto na
    # antiga). Devolve (fragmento, parametros) ou (None, []).
    codigos = [str(c).strip() for c in (codigos or []) if str(c).strip()]
    if not codigos:
        return None, []
    marcadores = ", ".join(["?"] * len(codigos))
    return f"({EXPR_CNAE_CODIGO} IN ({marcadores}))", codigos


def condicao_modelo_busca(termos, codigos=None):
    # Condicao completa de um modelo rapido: codigo CNAE OU descricao,
    # o que existir. Modelos sem codigos usam so a descricao, como antes.
    fragmentos, parametros = [], []
    _frag_cod, _pars_cod = condicao_segmento_cnae(codigos)
    if _frag_cod:
        fragmentos.append(_frag_cod)
        parametros.extend(_pars_cod)
    _frag_txt, _pars_txt = condicao_segmento(termos or [])
    if _frag_txt:
        fragmentos.append(_frag_txt)
        parametros.extend(_pars_txt)
    if not fragmentos:
        return None, []
    if len(fragmentos) == 1:
        return fragmentos[0], parametros
    return "(" + " OR ".join(fragmentos) + ")", parametros


def aplicar_modelo_busca(termo=None, abertura="Todas as Datas", nome_modelo=None, codigos=None):
    # Modelo rapido comeca do zero nos filtros restritivos, mantendo so
    # o municipio. Sem isso, um recem-abertas de 90 dias, um CNAE exato,
    # um bairro ou uma Prioridade A de uma busca anterior continuavam
    # valendo junto com o segmento e zeravam os modelos menores
    # (clinicas, material, oficinas e pet retornavam 0 leads).
    for _chave in CHAVES_FILTRO_FILA:
        if _chave != "f_municipio":
            _remover_filtro(_chave)
    st.session_state.pop("modelo_cnae_codigos", None)
    st.session_state.pop("modelo_nome", None)
    _definir_filtro("f_abertura", abertura)
    if termo:
        st.session_state["termo_segmento"] = termo
    if codigos:
        st.session_state["modelo_cnae_codigos"] = list(codigos)
    if nome_modelo:
        st.session_state["modelo_nome"] = nome_modelo
    st.session_state["f_celular"] = True
    st.session_state["pagina_leads"] = 1
    st.session_state["ponto_clicado"] = None
    st.session_state["mapa_bounds_filtro"] = None
    st.rerun()


# --- NAVEGAÇÃO PRINCIPAL (segmented control) ---
# Substitui as abas: a visão escolhida fica em st.session_state e
# persiste entre reruns. Fila do dia, Leads e Mapa usam os filtros;
# Mensagem e Plano abrem limpas, sem o bloco de filtros.
_OPCOES_VISAO = ["Fila do dia", "Leads", "Mapa", "Mensagem", "Plano"]


def _rotulo_visao(_valor_visao):
    # Rótulo curto só na navegação: o valor interno continua
    # "Fila do dia" (callbacks e o título dentro da visão usam ele).
    return "Fila" if _valor_visao == "Fila do dia" else _valor_visao


if "visao_atual" not in st.session_state:
    st.session_state["visao_atual"] = "Fila do dia"
if hasattr(st, "segmented_control"):
    st.segmented_control(
        "Navegação principal", _OPCOES_VISAO,
        format_func=_rotulo_visao,
        key="visao_atual", label_visibility="collapsed",
    )
else:
    st.radio(
        "Navegação principal", _OPCOES_VISAO,
        format_func=_rotulo_visao,
        key="visao_atual", horizontal=True, label_visibility="collapsed",
    )
visao_atual = st.session_state.get("visao_atual") or "Fila do dia"
_mostrar_filtros = visao_atual in ("Fila do dia", "Leads", "Mapa")

if _mostrar_filtros:
    # Pendência do fallback "modelo sem celular": desliga a flag antes
    # de qualquer widget de filtro nascer neste rerun (a chave virou
    # chave de widget com o st.toggle da rodada 2).
    if st.session_state.pop("_pendente_desligar_celular", False):
        st.session_state["f_celular"] = False
    st.caption("Comece por um modelo rápido (depois ajuste bairro e filtros):")
    # Rótulos curtos nas pills: o nome completo do modelo segue guardado
    # em modelo_nome (banner e alertas), mas a pill nunca trunca com "...".
    _ROTULOS_CURTOS_MODELOS = {
        "Restaurantes e bares": "Restaurantes",
        "Clínicas e saúde": "Clínicas",
        "Beleza e estética": "Beleza",
        "Material de construção": "Materiais",
        "Oficinas e autopeças": "Oficinas",
        "Pet shops e veterinárias": "Pet shops",
    }
    # Modelos rápidos em pills compactos: quebram em 2 ou 3 linhas
    # curtas no celular, em vez de 7 botões gigantes empilhados.
    # A pill selecionada aplica o modelo uma única vez (guarda em
    # _ultimo_pill_modelo); desselecionar libera para aplicar de novo.
    _mapa_pills_modelos = {
        _ROTULOS_CURTOS_MODELOS.get(_n, _n): (_n, _t)
        for _n, _t in MODELOS_BUSCA.items()
    }
    _opcoes_pills_modelos = list(_mapa_pills_modelos.keys()) + ["Recém-abertas"]
    _sel_modelo_pill = st.pills(
        "Modelos rápidos", _opcoes_pills_modelos,
        selection_mode="single", key="pills_modelos_rapidos",
        label_visibility="collapsed",
    )
    if _sel_modelo_pill and st.session_state.get("_ultimo_pill_modelo") != _sel_modelo_pill:
        st.session_state["_ultimo_pill_modelo"] = _sel_modelo_pill
        if _sel_modelo_pill == "Recém-abertas":
            aplicar_modelo_busca(abertura="Últimos 90 dias")
        else:
            _nome_pill, _termo_pill = _mapa_pills_modelos[_sel_modelo_pill]
            aplicar_modelo_busca(termo=_termo_pill, nome_modelo=_nome_pill, codigos=MODELOS_CNAE.get(_nome_pill))
    elif not _sel_modelo_pill:
        st.session_state["_ultimo_pill_modelo"] = None
    if st.session_state.get("termo_segmento"):
        _c_termo, _c_limpar_termo = st.columns([4, 1])
        if st.session_state.get("modelo_cnae_codigos"):
            _c_termo.info(f"Modelo rápido ativo: {st.session_state.get('modelo_nome') or 'segmento'} (por código CNAE).")
        else:
            _c_termo.info(f"Modelo rápido ativo: {st.session_state['termo_segmento'].replace('|', ', ')}.")
        _c_limpar_termo.button("Remover modelo", key="remover_modelo", on_click=_remover_modelo_rapido)

    # --- BARRA DE FILTROS COMPACTA (PC E CELULAR) ---
    # Resumo compacto do filtro ativo, acima dos campos, para o usuário
    # saber o que está valendo sem abrir cada seletor.
    _resumo_filtro = []
    _lbl_mun_resumo = st.session_state.get(_fk("f_municipio"))
    _resumo_filtro.append(formatar_nome_pt(str(_lbl_mun_resumo).rsplit(" (", 1)[0]) if _lbl_mun_resumo else "Rio de Janeiro")
    _lbl_bai_resumo = st.session_state.get(_fk("f_bairro"), "Todos")
    if _lbl_bai_resumo != "Todos":
        _resumo_filtro.append(formatar_nome_pt(str(_lbl_bai_resumo).rsplit(" (", 1)[0]))
    if st.session_state.get("modelo_nome"):
        _resumo_filtro.append(formatar_nome_pt(str(st.session_state["modelo_nome"])))
    if bool(st.session_state.get("f_celular", False)):
        _resumo_filtro.append("só celular")
    if bool(st.session_state.get("f_prioridade_a", False)):
        _resumo_filtro.append("só Prioridade A")
    st.caption("Filtro ativo: " + " · ".join(_resumo_filtro))

    with st.container(border=True):
        col1, col2 = st.columns(2)
        with col1:
            municipios_qtd = listar_municipios()
            opcoes_cidades = [f"{c} ({q:,})".replace(",", ".") for c, q in municipios_qtd]
            cidade_label = st.selectbox("Município", options=opcoes_cidades, key=_fk("f_municipio"))
            cidade_selecionada = cidade_label.rsplit(" (", 1)[0]
        with col2:
            bairros_qtd = listar_bairros(cidade_selecionada)
            opcoes_bairros = ["Todos"] + [f"{b} ({q:,})".replace(",", ".") for b, q in bairros_qtd]
            bairro_label = st.selectbox("Bairro", options=opcoes_bairros, key=_fk("f_bairro"))
            bairro_selecionado = bairro_label.rsplit(" (", 1)[0] if bairro_label != "Todos" else "Todos"

        col_seg, col_busca = st.columns([1.8, 1.2])
        with col_seg:
            atividade_selecionada = st.selectbox(
                "Segmento / Atividade Principal (CNAE)",
                ["Todas"] + listar_opcoes_distintas("atividade_principal", cidade_selecionada, bairro_selecionado),
                key=_fk("f_atividade"),
            )
        with col_busca:
            busca_texto = st.text_input(
                "Busca Rápida (Empresa, Sócio ou CNPJ)",
                placeholder="Digite nome, sócio ou número de CNPJ...", key=_fk("f_busca")
            ).strip()

        # Filtros curtos em pills: toque direto, sem abrir o teclado
        # virtual do celular (o selectbox pesquisável disparava o
        # teclado e cobria metade da tela). Selectbox continua só nas
        # listas grandes: Município, Bairro e CNAE. O valor guardado é
        # a mesma string de antes, então limpar filtros, modelos
        # rápidos e o resumo seguem compatíveis. Desselecionar a pill
        # volta ao padrão (guarda local com "or").
        if _fk("f_abertura") not in st.session_state:
            st.session_state[_fk("f_abertura")] = "Todas as Datas"
        filtro_abertura = st.pills(
            "Recém-Abertas", options=[
                "Todas as Datas",
                "Últimos 30 dias",
                "Últimos 60 dias",
                "Últimos 90 dias",
                "Últimos 6 meses",
                "Abertas este ano"
            ], key=_fk("f_abertura")
        ) or "Todas as Datas"
        if _fk("f_status") not in st.session_state:
            st.session_state[_fk("f_status")] = "Todos"
        filtro_contato = st.pills(
            "Meus Contatos (Status)", options=[
                "Todos",
                "Apenas Não Contatados",
                "Retornos Pendentes (Hoje/Atrasados)",
                "Apenas Já Contatados"
            ], key=_fk("f_status")
        ) or "Todos"

        # Flags como st.toggle nativo: o mesmo switch do "Habilitar
        # mensagem inicial automática" da visão Mensagem. O estado segue
        # nas mesmas chaves (f_celular, f_socio, f_prioridade_a e
        # f_ddd21), então modelos rápidos, limpar filtros, voltar para
        # fila e as condições da busca não mudam. No Rio de Janeiro
        # entra a flag extra "Somente DDD 21".
        _flags_filtro = [
            ("f_celular", "Somente Celular/WhatsApp", None),
            ("f_socio", "Somente Sócio", None),
            ("f_prioridade_a", "Somente Prioridade A", None),
        ]
        if cidade_selecionada == "Rio de Janeiro":
            _flags_filtro.append((
                "f_ddd21", "Somente DDD 21",
                "Telefones com outros DDDs vêm do cadastro oficial da empresa na Receita Federal.",
            ))
        _cols_flags = st.columns(len(_flags_filtro))
        for _col_flag, (_chave_flag, _rotulo_flag, _ajuda_flag) in zip(_cols_flags, _flags_filtro):
            with _col_flag:
                st.toggle(_rotulo_flag, key=_chave_flag, help=_ajuda_flag)
        somente_celular = bool(st.session_state.get("f_celular", False))
        somente_com_socio = bool(st.session_state.get("f_socio", False))
        somente_prioridade_a = bool(st.session_state.get("f_prioridade_a", False))
        somente_ddd21 = bool(st.session_state.get("f_ddd21", False))

        st.button("Limpar filtros", key="btn_limpar_filtros", type="secondary", on_click=limpar_filtros)

        # Filtros de uso eventual recolhidos: menos altura antes do conteúdo
        # e menos toques acidentais que abrem o teclado no celular.
        with st.expander("Mais filtros (rua, raio, ordenação, porte)", expanded=False):
            busca_logradouro = st.text_input(
                "Filtrar por Rua / Logradouro (ex.: Felipe Cardoso, Av Brasil)",
                placeholder="Digite o nome da rua para atuação em campo...", key=_fk("f_rua")
            ).strip()

            col_raio, col_ord = st.columns(2)
            with col_raio:
                raio_km_label = st.selectbox(
                    "Perto de Mim (Raio)", options=["Desativado", "0.5 km (500m)", "1 km", "2 km", "5 km", "10 km"], key=_fk("f_raio")
                )
            with col_ord:
                ordenacao_escolhida = st.selectbox(
                    "Ordenar lista por",
                    options=["Maior Prioridade Torozin", "Endereço / Rua (A-Z)", "Mais Recentes Primeiro", "Mais Próximos (GPS)"],
                    key=_fk("f_ordem"),
                )

            col_grp_adv, col3, col4 = st.columns([1.4, 1, 1])
            with col_grp_adv:
                filtro_grupo_economico = st.selectbox(
                    "Grupo Econômico / Multi-CNPJ",
                    options=[
                        "Todas as empresas",
                        "Grupo Econômico (Matriz / Filiais - Raiz CNPJ)",
                        "Sócio-Administrador com 2+ Empresas (Multi-CNPJ)",
                        "Ambos (Raiz CNPJ ou Sócio Multi-CNPJ)"
                    ], key=_fk("f_grupo")
                )
            with col3:
                classificacao_selecionada = st.selectbox(
                    "Porte / Regime", options=["Todas"] + listar_opcoes_distintas("classificacao", cidade_selecionada, bairro_selecionado), key=_fk("f_porte")
                )
            with col4:
                natureza_selecionada = st.selectbox(
                    "Natureza Jurídica", options=["Todas"] + listar_opcoes_distintas("natureza_juridica", cidade_selecionada, bairro_selecionado), key=_fk("f_natureza")
                )

            col5, col6 = st.columns(2)
            with col5:
                idade_selecionada = st.selectbox(
                    "Idade da Empresa", options=["Todas"] + listar_opcoes_distintas("faixa_idade", cidade_selecionada, bairro_selecionado), key=_fk("f_idade")
                )
            with col6:
                capital_selecionado = st.selectbox(
                    "Faixa de Capital Social", options=["Todas"] + listar_opcoes_distintas("faixa_capital", cidade_selecionada, bairro_selecionado), key=_fk("f_capital")
                )

        with st.expander("Meus alertas e retornos", expanded=False):
            st.write("**Excluir quem já é cliente:** envie um CSV/TXT com os CNPJs da sua carteira e eles somem das suas buscas. A lista fica salva na sua conta.")
            _arquivo_carteira = st.file_uploader("Arquivo com CNPJs (um por linha ou coluna CNPJ)", type=["csv", "txt"], key="upload_carteira")
            if _arquivo_carteira is not None:
                _id_upload = f"{_arquivo_carteira.name}:{_arquivo_carteira.size}"
                if st.session_state.get("upload_carteira_id") != _id_upload:
                    st.session_state["upload_carteira_id"] = _id_upload
                    try:
                        _texto_carteira = _arquivo_carteira.read().decode("utf-8", errors="ignore")
                        _cnpjs = sorted(set(re.findall(r"\d{14}", re.sub(r"[^0-9\n]", "", _texto_carteira.replace(".", "").replace("/", "").replace("-", "")))))[:5000]
                        if _cnpjs:
                            st.session_state["cnpjs_excluidos"] = _cnpjs
                            if salvar_cnpjs_excluidos(user_id_atual, _cnpjs):
                                st.success(f"{len(_cnpjs)} CNPJ(s) da sua carteira serão excluídos das buscas e ficaram salvos na sua conta.")
                            else:
                                st.success(f"{len(_cnpjs)} CNPJ(s) da sua carteira serão excluídos das buscas nesta sessão.")
                        else:
                            st.warning("Não encontrei CNPJs válidos (14 dígitos) no arquivo.")
                    except Exception:
                        st.warning("Não consegui ler o arquivo. Envie CSV/TXT simples com os CNPJs.")
            if st.session_state.get("cnpjs_excluidos"):
                st.caption(f"Excluindo {len(st.session_state['cnpjs_excluidos'])} CNPJ(s) da carteira.")
                if st.button("Remover exclusões da carteira", key="remover_exclusoes"):
                    limpar_cnpjs_excluidos(user_id_atual)
                    st.session_state.pop("cnpjs_excluidos", None)
                    st.session_state.pop("upload_carteira_id", None)
                    st.rerun()
            st.divider()
            st.write("**Alerta de empresas novas:** salve a busca atual e veja quantas empresas abriram nos últimos 7 dias neste território/segmento.")
            if st.button("Salvar alerta desta busca", key="salvar_alerta"):
                _alertas = st.session_state.setdefault("alertas_busca", [])
                _novo = {"cidade": cidade_selecionada, "bairro": bairro_selecionado,
                         "termo": st.session_state.get("termo_segmento", ""), "atividade": atividade_selecionada,
                         "codigos": list(st.session_state.get("modelo_cnae_codigos") or [])}
                if _novo not in _alertas:
                    _alertas.append(_novo)
                    if salvar_alerta_busca(user_id_atual, _novo):
                        st.success("Alerta salvo na sua conta. As novidades aparecem aqui ao entrar.")
                    else:
                        st.success("Alerta salvo nesta sessão. As novidades aparecem aqui ao entrar.")
                else:
                    st.info("Este alerta já está salvo.")
            for _indice_alerta, _alerta in enumerate(list(st.session_state.get("alertas_busca", []))):
                _cond_alerta = ["cidade = ?", "TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') >= CURRENT_DATE - INTERVAL 7 DAY"]
                _params_alerta = [_alerta["cidade"]]
                if _alerta["bairro"] != "Todos":
                    _cond_alerta.append("bairro = ?"); _params_alerta.append(_alerta["bairro"])
                if _alerta.get("termo") or _alerta.get("codigos"):
                    _termos_alerta = _dividir_termos_modelo(_alerta.get("termo", ""))
                    _frag_alerta, _pars_alerta = condicao_modelo_busca(
                        _termos_alerta, _alerta.get("codigos") or []
                    )
                    if _frag_alerta:
                        _cond_alerta.append(_frag_alerta)
                        _params_alerta.extend(_pars_alerta)
                elif _alerta.get("atividade") not in (None, "Todas"):
                    _cond_alerta.append("atividade_principal = ?"); _params_alerta.append(_alerta["atividade"])
                try:
                    _qtd_novas = query_scalar(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {' AND '.join(_cond_alerta)}", _params_alerta)
                except Exception:
                    _qtd_novas = 0
                _col_alerta, _col_remover_alerta = st.columns([5, 1])
                _col_alerta.write(f"🔔 **{_alerta['cidade']} / {_alerta['bairro']}** {_alerta.get('termo') or _alerta.get('atividade') or ''}: **{int(_qtd_novas)}** empresa(s) nova(s) nos últimos 7 dias.")
                if _col_remover_alerta.button("Remover", key=f"remover_alerta_{_indice_alerta}"):
                    remover_alerta_busca(user_id_atual, _alerta)
                    st.session_state["alertas_busca"] = [
                        a for a in st.session_state.get("alertas_busca", []) if a != _alerta
                    ]
                    st.rerun()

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

    if "Sócio" in filtro_grupo_economico:
        st.warning(
            "**Nota sobre identificação por Sócio-Administrador:** Como os dados públicos da Receita Federal não exibem o CPF completo, "
            "o vínculo por sócio é feito pelo **nome exato**. Nomes comuns podem incluir **homônimos** (pessoas diferentes com o mesmo nome). "
            "Para vínculo societário 100% comprovado, utilize a opção **Grupo Econômico (Matriz / Filiais - Raiz CNPJ)**."
        )

else:
    # Visões Mensagem e Plano: os filtros não são desenhados, mas as
    # variáveis de filtro seguem derivadas da sessão (os mesmos valores
    # que os widgets teriam) para as consultas continuarem válidas.
    _lbl_cidade_ss = st.session_state.get(_fk("f_municipio"))
    if _lbl_cidade_ss:
        cidade_selecionada = str(_lbl_cidade_ss).rsplit(" (", 1)[0]
    else:
        _municipios_ss = listar_municipios()
        cidade_selecionada = _municipios_ss[0][0] if _municipios_ss else "Rio de Janeiro"
    _lbl_bairro_ss = st.session_state.get(_fk("f_bairro"), "Todos")
    bairro_selecionado = "Todos" if _lbl_bairro_ss == "Todos" else str(_lbl_bairro_ss).rsplit(" (", 1)[0]
    filtro_contato = st.session_state.get(_fk("f_status")) or "Todos"
    filtro_abertura = st.session_state.get(_fk("f_abertura")) or "Todas as Datas"
    busca_logradouro = str(st.session_state.get(_fk("f_rua"), "") or "").strip()
    busca_texto = str(st.session_state.get(_fk("f_busca"), "") or "").strip()
    somente_celular = bool(st.session_state.get("f_celular", False))
    somente_com_socio = bool(st.session_state.get("f_socio", False))
    somente_prioridade_a = bool(st.session_state.get("f_prioridade_a", False))
    somente_ddd21 = bool(st.session_state.get("f_ddd21", False))
    raio_km_label = st.session_state.get(_fk("f_raio"), "Desativado")
    raio_km_valor = float(str(raio_km_label).split(" ")[0]) if raio_km_label != "Desativado" else None
    if raio_km_valor is not None:
        _centroide_ss = CENTROIDES_BAIRROS_RJ.get(bairro_selecionado, (-22.9197, -43.6852))
        lat_usuario_input = float(st.session_state["gps_lat"]) if st.session_state.get("gps_lat") is not None else _centroide_ss[0]
        lon_usuario_input = float(st.session_state["gps_lon"]) if st.session_state.get("gps_lon") is not None else _centroide_ss[1]
    else:
        lat_usuario_input = 0.0
        lon_usuario_input = 0.0
    ordenacao_escolhida = st.session_state.get(_fk("f_ordem"), "Maior Prioridade Torozin")
    atividade_selecionada = st.session_state.get(_fk("f_atividade"), "Todas")
    filtro_grupo_economico = st.session_state.get(_fk("f_grupo"), "Todas as empresas")
    classificacao_selecionada = st.session_state.get(_fk("f_porte"), "Todas")
    natureza_selecionada = st.session_state.get(_fk("f_natureza"), "Todas")
    idade_selecionada = st.session_state.get(_fk("f_idade"), "Todas")
    capital_selecionado = st.session_state.get(_fk("f_capital"), "Todas")

chave_filtro_atual = (
    cidade_selecionada, bairro_selecionado, classificacao_selecionada,
    natureza_selecionada, idade_selecionada, capital_selecionado,
    atividade_selecionada, filtro_contato, busca_logradouro, busca_texto,
    filtro_abertura, somente_celular, somente_com_socio, raio_km_label,
    ordenacao_escolhida, filtro_grupo_economico, somente_prioridade_a,
    somente_ddd21,
    st.session_state.get("termo_segmento"),
    tuple(st.session_state.get("modelo_cnae_codigos") or []),
    st.session_state.get("modelo_nome"),
)
if st.session_state.get("ultimo_filtro") != chave_filtro_atual:
    st.session_state["ponto_clicado"] = None
    st.session_state["mapa_viewport"] = None
    st.session_state["mapa_bounds"] = None
    st.session_state["mapa_bounds_filtro"] = None
    st.session_state["cnpj_selecionado_tabela"] = None
    st.session_state["pagina_leads"] = 1
    st.session_state["ultimo_filtro"] = chave_filtro_atual

condicoes = ["cidade = ?"]
params = [cidade_selecionada]
_idx_cond_segmento = None
_n_pars_segmento = 0
_termos_modelo = []
_codigos_modelo = list(st.session_state.get("modelo_cnae_codigos") or [])
if st.session_state.get("termo_segmento") or _codigos_modelo:
    _termos_modelo = _dividir_termos_modelo(st.session_state.get("termo_segmento", ""))
    _frag_segmento, _pars_segmento = condicao_modelo_busca(_termos_modelo, _codigos_modelo)
    if _frag_segmento:
        condicoes.append(_frag_segmento)
        params.extend(_pars_segmento)
        _idx_cond_segmento = len(condicoes) - 1
        _n_pars_segmento = len(_pars_segmento)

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

_idx_cond_celular = None
if somente_celular:
    condicoes.append(f"REGEXP_MATCHES(REGEXP_REPLACE({EXPR_TELEFONE_CONTATO}, '[^0-9]', '', 'g'), '^[0-9]{{2}}9[0-9]{{8}}$') AND {EXPR_TELEFONE_CONTATO} NOT LIKE '%99999-9999%' AND {EXPR_TELEFONE_CONTATO} NOT LIKE '%999999999%'")
    _idx_cond_celular = len(condicoes) - 1

if somente_com_socio:
    condicoes.append("socio_administrador IS NOT NULL AND TRIM(socio_administrador) != '' AND LOWER(socio_administrador) NOT LIKE '%não%'")

# Somente DDD 21 (só aparece no Rio de Janeiro): telefones de outros
# DDDs vêm do cadastro oficial da empresa na Receita Federal.
if somente_ddd21 and cidade_selecionada == "Rio de Janeiro":
    condicoes.append(f"REGEXP_REPLACE({EXPR_TELEFONE_CONTATO}, '[^0-9]', '', 'g') LIKE '21%'")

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

hoje_date = date.today()


def retorno_vencido_ou_hoje(dt_str: str) -> bool:
    if not dt_str or str(dt_str).strip() in ("", "-"):
        return False
    try:
        d = datetime.strptime(str(dt_str).strip(), "%d/%m/%Y").date()
        return d <= hoje_date
    except ValueError:
        return False


if not df_contatos.empty:
    cnpjs_contatados_lista = df_contatos["cnpj"].dropna().unique().tolist()
    cnpjs_retorno_pendente = df_contatos[
        df_contatos["data_retorno"].apply(retorno_vencido_ou_hoje)
    ]["cnpj"].dropna().unique().tolist()
else:
    cnpjs_contatados_lista = []
    cnpjs_retorno_pendente = []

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

if EXPR_CAPITAL_VALOR is not None:
    _expr_capital_score = (
        f"CASE WHEN {EXPR_CAPITAL_VALOR} >= 100000 THEN 8 "
        f"WHEN {EXPR_CAPITAL_VALOR} >= 10000 THEN 5 "
        f"WHEN {EXPR_CAPITAL_VALOR} > 0 THEN 2 ELSE 0 END"
    )
else:
    _expr_capital_score = (
        "CASE WHEN TRY_CAST(REPLACE(REPLACE(CAST(capital_social AS VARCHAR), '.', ''), ',', '.') AS DOUBLE) >= 100000 THEN 8 "
        "WHEN TRY_CAST(REPLACE(REPLACE(CAST(capital_social AS VARCHAR), '.', ''), ',', '.') AS DOUBLE) >= 10000 THEN 5 "
        "WHEN TRY_CAST(REPLACE(REPLACE(CAST(capital_social AS VARCHAR), '.', ''), ',', '.') AS DOUBLE) > 0 THEN 2 ELSE 0 END"
    )

expr_score_sql = f"""
    (
        -- Contato (40): celular valido + socio identificado
        CASE WHEN REGEXP_MATCHES(REGEXP_REPLACE({EXPR_TELEFONE_CONTATO}, '[^0-9]', '', 'g'), '^[0-9]{{2}}9[0-9]{{8}}$') AND {EXPR_TELEFONE_CONTATO} NOT LIKE '%99999-9999%' AND {EXPR_TELEFONE_CONTATO} NOT LIKE '%999999999%' THEN 25 ELSE 0 END +
        CASE WHEN socio_administrador IS NOT NULL AND TRIM(socio_administrador) != '' AND LOWER(socio_administrador) NOT LIKE '%não%' THEN 15 ELSE 0 END +
        -- Momento (25): recem-aberta pontua mais
        CASE
            WHEN TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') >= CURRENT_DATE - INTERVAL 90 DAY THEN 25
            WHEN TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') >= CURRENT_DATE - INTERVAL 365 DAY THEN 18
            WHEN TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') >= CURRENT_DATE - INTERVAL 1095 DAY THEN 10
            ELSE 4
        END +
        -- Perfil (20): porte + capital social
        CASE
            WHEN classificacao ILIKE '%EPP%' OR classificacao ILIKE '%Pequeno Porte%' THEN 12
            WHEN classificacao ILIKE '%ME%' OR classificacao ILIKE '%Microempresa%' THEN 10
            WHEN classificacao ILIKE '%MEI%' THEN 5
            ELSE 8
        END +
        {_expr_capital_score} +
        -- Confianca dos dados (15): endereco completo + georreferenciado
        CASE WHEN endereco IS NOT NULL AND LENGTH(TRIM(endereco)) > 12 THEN 8 ELSE 0 END +
        CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 7 ELSE 0 END
    )
"""

if somente_prioridade_a:
    condicoes.append(f"({expr_score_sql}) >= 75")
_exclusoes = st.session_state.get("cnpjs_excluidos", [])
if _exclusoes:
    _placeholders = ", ".join(["?"] * len(_exclusoes))
    condicoes.append(f"REGEXP_REPLACE(CAST(cnpj AS VARCHAR), '[^0-9]', '', 'g') NOT IN ({_placeholders})")
    params.extend(_exclusoes)

if ordenacao_escolhida == "Mais Recentes Primeiro":
    clausula_order = "TRY_STRPTIME(CAST(data_abertura AS VARCHAR), '%d/%m/%Y') DESC NULLS LAST, nome_exibicao"
elif ordenacao_escolhida == "Mais Próximos (GPS)" and raio_km_valor is not None:
    clausula_order = "distancia_km ASC NULLS LAST, score_pts DESC"
elif ordenacao_escolhida == "Endereço / Rua (A-Z)":
    clausula_order = "endereco, nome_exibicao"
else:
    clausula_order = "score_pts DESC, nome_exibicao"

# Segunda tentativa do modelo rapido: se a busca pelo segmento voltar
# zero com todos os demais filtros, troca a condicao do segmento pelos
# tokens reserva (palavra mais longa de cada termo) e so adota a troca
# se ela trouxer resultado. Os parametros do segmento sao os primeiros
# depois do municipio, na mesma ordem em que a condicao foi montada
# (_n_pars_segmento), entao a troca e localizada neles.
# Terceira tentativa: se mesmo assim voltar zero e o filtro "Somente
# Celular" estiver ligado (o modelo rapido liga esse filtro sozinho),
# tenta sem ele e, se trouxer resultado, adota e desliga o filtro,
# avisando o usuario. Assim o modelo nunca mostra 0 quando o segmento
# existe na base so por causa de um filtro combinado.
st.session_state["modelo_busca_ampliada"] = False
st.session_state["modelo_sem_celular"] = False
if _idx_cond_segmento is not None and _termos_modelo:
    try:
        _total_base = query_scalar(
            f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {' AND '.join(condicoes)}", params
        )
    except Exception:
        _total_base = None
    if _total_base == 0:
        # Tentativa reserva: os tokens (palavra mais longa de cada termo).
        _tentativas = []
        if _termos_modelo:
            _tentativas.append(("reserva", condicao_segmento(_termos_modelo, usar_tokens_reserva=True)))
        for _tipo_tentativa, (_frag_reserva, _pars_reserva) in _tentativas:
            if not _frag_reserva:
                continue
            _cond_reserva = list(condicoes)
            _cond_reserva[_idx_cond_segmento] = _frag_reserva
            _pars_novos = (
                params[:1] + _pars_reserva + params[1 + _n_pars_segmento:]
            )
            try:
                _total_reserva = query_scalar(
                    f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {' AND '.join(_cond_reserva)}",
                    _pars_novos,
                )
            except Exception:
                _total_reserva = 0
            if _total_reserva and int(_total_reserva) > 0:
                condicoes = _cond_reserva
                params = _pars_novos
                _n_pars_segmento = len(_pars_reserva)
                _total_base = int(_total_reserva)
                if _tipo_tentativa == "reserva":
                    st.session_state["modelo_busca_ampliada"] = True
                break
    if _total_base == 0 and _idx_cond_celular is not None:
        _cond_sem_cel = [c for i, c in enumerate(condicoes) if i != _idx_cond_celular]
        try:
            _total_sem_cel = query_scalar(
                f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {' AND '.join(_cond_sem_cel)}", params
            )
        except Exception:
            _total_sem_cel = 0
        if _total_sem_cel and int(_total_sem_cel) > 0:
            condicoes = _cond_sem_cel
            # Rodada 2: f_celular virou chave de widget (st.toggle) e
            # não pode ser escrita no corpo depois que o toggle já foi
            # desenhado neste rerun. Marca a pendência e o desligamento
            # é aplicado no início do próximo rerun, antes dos filtros.
            st.session_state["_pendente_desligar_celular"] = True
            st.session_state["modelo_sem_celular"] = True

clausula_where = " AND ".join(condicoes)
filtro_geo_rj = "latitude BETWEEN -23.5 AND -20.7 AND longitude BETWEEN -45.0 AND -40.9"
expr_lat = "ROUND(latitude, 5)"
expr_lon = "ROUND(longitude, 5)"

total_filtrado = query_scalar(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_where}", params)

def _fmt_compacto(numero) -> str:
    # Formato compacto para KPIs grandes ("1,07 mi"); o valor exato vai
    # no help (tooltip) do st.metric.
    try:
        n = int(numero)
    except Exception:
        return str(numero)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}".replace(".", ",") + " mi"
    return f"{n:,}".replace(",", ".")


if _mostrar_filtros:
    if st.session_state.get("modelo_busca_ampliada"):
        st.info("A busca pela frase completa do modelo não encontrou empresas nesta base, então ampliei automaticamente para as palavras principais do segmento.")
    if st.session_state.get("modelo_sem_celular"):
        st.info("Neste segmento, nenhuma empresa com celular válido apareceu junto dos demais filtros, então desliguei o filtro Somente Celular para mostrar as empresas encontradas.")
    # KPIs em grade CSS própria (.tz-kpis): 4 colunas no desktop e
    # 2x2 no celular, sem depender de st.columns. O número exato de
    # Filtradas fica no title (tooltip) do primeiro cartão.
    _kpi_filtradas_exato = f"{int(total_filtrado):,}".replace(",", ".") + " empresas no filtro atual"
    _kpi_contatados = f"{len(df_contatos):,}".replace(",", ".")
    _kpi_retornos = f"{len(cnpjs_retorno_pendente):,}".replace(",", ".")
    _kpi_fechados = f"{int((df_contatos['status'] == 'Fechado / Cliente').sum()) if not df_contatos.empty else 0:,}".replace(",", ".")
    st.markdown(
        f"""
        <div class="tz-kpis">
          <div class="tz-kpi" title="{_kpi_filtradas_exato}"><div class="tz-kpi-rotulo">Filtradas</div><div class="tz-kpi-valor">{_fmt_compacto(total_filtrado)}</div></div>
          <div class="tz-kpi"><div class="tz-kpi-rotulo">Contatados</div><div class="tz-kpi-valor">{_kpi_contatados}</div></div>
          <div class="tz-kpi"><div class="tz-kpi-rotulo">Retornos hoje</div><div class="tz-kpi-valor">{_kpi_retornos}</div></div>
          <div class="tz-kpi"><div class="tz-kpi-rotulo">Fechados</div><div class="tz-kpi-valor">{_kpi_fechados}</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

if _mostrar_filtros:
    with st.expander("Como começar em 60 segundos", expanded=False):
        _fez_busca = bool(st.session_state.get("termo_segmento")) or atividade_selecionada != "Todas" or bairro_selecionado != "Todos"
        _fez_contato = not df_contatos.empty
        _fez_retorno = bool(len(cnpjs_retorno_pendente)) or (not df_contatos.empty and df_contatos["data_retorno"].astype(str).str.strip().replace({"": None, "None": None, "nan": None}).notna().any())
        st.write(
            f"{'✅' if _fez_busca else '⬜'} **1.** Faça sua primeira busca (use um modelo rápido acima ou escolha bairro e segmento).  \n"
            f"{'✅' if _fez_contato else '⬜'} **2.** Abra um lead de **Prioridade A** e chame no WhatsApp.  \n"
            f"{'⬜' if not _fez_contato else '✅'} **3.** Registre o resultado do atendimento.  \n"
            f"{'✅' if _fez_retorno else '⬜'} **4.** Agende um retorno para não perder a conversa.\n\n"
            "**Prioridade Torozin:** **A: abordar hoje** (75 a 100), **B: boa oportunidade** (50 a 74), "
            "**C: completar carteira** (abaixo de 50). Ela combina contato (celular e sócio), momento "
            "(empresa recém-aberta), perfil (porte e capital) e confiança dos dados (endereço e localização). "
            "Ao abrir um lead você vê os motivos da classificação."
        )

# --- VISÕES (navegação por segmented control, definida acima) ---
# Só a visão ativa é renderizada: o mapa (Folium) só é montado na
# visão Mapa. clausula_tabela e total_tabela nascem aqui porque a
# visão Fila do dia (exportação) também os usa; a visão Leads recalcula
# os dois ao desenhar o aviso do filtro de mapa.
_ponto_pre = st.session_state.get("ponto_clicado")
_bounds_pre = st.session_state.get("mapa_bounds_filtro")
if _ponto_pre:
    _lat_pre, _lon_pre = _ponto_pre
    clausula_tabela = f"{clausula_where} AND ABS(({expr_lat}) - {_lat_pre}) < 0.001 AND ABS(({expr_lon}) - {_lon_pre}) < 0.001"
elif _bounds_pre:
    _lat_min_pre, _lon_min_pre, _lat_max_pre, _lon_max_pre = _bounds_pre
    clausula_tabela = (
        f"{clausula_where} AND latitude BETWEEN {_lat_min_pre} AND {_lat_max_pre} "
        f"AND longitude BETWEEN {_lon_min_pre} AND {_lon_max_pre}"
    )
else:
    clausula_tabela = clausula_where
total_tabela = query_scalar(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}", params)
# A visão Mensagem usa df_previa só como exemplo da prévia; fora da
# visão Leads ele fica vazio e a prévia usa os dados de exemplo.
df_previa = pd.DataFrame()

# ==============================================================================
# VISÃO: MAPA GEOGRÁFICO
# ==============================================================================
if visao_atual == "Mapa":
    LIMITE_PONTOS_MAPA = 500
    pontos_unicos = query_df(f"""
        SELECT
            {expr_lat} AS lat_grp,
            {expr_lon} AS lon_grp,
            COUNT(*) AS qtd_empresas,
            MIN(nome_exibicao) AS exemplo_empresa,
            MIN(bairro) AS exemplo_bairro
        FROM '{ARQUIVO_PARQUET}'
        WHERE {clausula_where} AND {filtro_geo_rj}
        GROUP BY lat_grp, lon_grp
        ORDER BY qtd_empresas DESC
        LIMIT {LIMITE_PONTOS_MAPA}
    """, params)

    st.caption(
        f"**{f'{int(total_filtrado):,}'.replace(',', '.')}** empresas filtradas, agrupadas em "
        f"**{f'{len(pontos_unicos):,}'.replace(',', '.')}** locais no mapa. "
        "Filtre um bairro para explorar ruas com mais precisão. "
        "Toque em um ponto para filtrar os leads daquele local e veja o resultado na visão Leads."
    )

    if raio_km_valor is not None:
        lat_centro, lon_centro, zoom_inicial = lat_usuario_input, lon_usuario_input, 15
    elif not pontos_unicos.empty:
        lat_centro = float(pontos_unicos['lat_grp'].median())
        lon_centro = float(pontos_unicos['lon_grp'].median())
        zoom_inicial = 15 if busca_logradouro else (14 if bairro_selecionado != "Todos" else 11)
    else:
        lat_centro, lon_centro, zoom_inicial = -22.9068, -43.1729, 10

    # Nivel descido no clique nao pode voltar ao inicial no rerun: o ponto
    # clicado vira o centro com zoom aproximado e, sem ponto, vale o ultimo
    # viewport (centro e zoom) guardado na sessao.
    _ponto_ativo_mapa = st.session_state.get("ponto_clicado")
    if _ponto_ativo_mapa:
        lat_centro, lon_centro = _ponto_ativo_mapa
        zoom_inicial = max(zoom_inicial, 16)

    # Basemap OpenStreetMap (sem chave nem token): o visual limpo e
    # editorial vem do filtro CSS sobre a camada de tiles, injetado no
    # HTML do Folium logo abaixo; clusters e pins ficam intactos.
    mapa = folium.Map(location=[lat_centro, lon_centro], zoom_start=zoom_inicial, tiles="OpenStreetMap")
    mapa.get_root().header.add_child(
        folium.Element("""
        <style>
          .leaflet-tile-pane {
            filter: grayscale(82%) sepia(8%) brightness(1.04) contrast(0.92);
          }
        </style>
        """)
    )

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

    # Pontos agrupados em MarkerCluster: o mapa abre limpo, mostra a
    # contagem por grupo e expande ao aproximar o zoom. Sem retorno de
    # centro/zoom/bounds: retornar o viewport fazia o Streamlit
    # recarregar a cada movimento e o nivel voltava ao inicial. O clique
    # em um marcador vira filtro de ponto para a visão Leads.
    cluster_mapa = MarkerCluster(name="Empresas").add_to(mapa)
    for _, row in pontos_unicos.iterrows():
        qtd = int(row['qtd_empresas'])
        nome_fmt = formatar_nome_pt(row['exemplo_empresa'])
        bairro_fmt = formatar_nome_pt(row['exemplo_bairro'])
        if qtd == 1:
            texto_tooltip = f"{nome_fmt} · {bairro_fmt} (toque para filtrar)"
            texto_popup = (
                f"<b>{nome_fmt}</b><br>{bairro_fmt}<br>"
                "Toque no ponto para filtrar os leads deste local na visão Leads."
            )
        else:
            texto_tooltip = f"{qtd} empresas neste ponto · {bairro_fmt} (toque para filtrar)"
            texto_popup = (
                f"<b>{qtd} empresas neste ponto</b><br>{bairro_fmt}<br>"
                f"Ex.: {nome_fmt}<br>"
                "Toque no ponto para filtrar os leads deste local na visão Leads."
            )
        folium.Marker(
            location=[row['lat_grp'], row['lon_grp']],
            tooltip=texto_tooltip,
            popup=folium.Popup(texto_popup, max_width=280),
            icon=folium.Icon(color="red", icon="map-marker", prefix="fa"),
        ).add_to(cluster_mapa)

    retorno_mapa = st_folium(
        mapa,
        use_container_width=True,
        height=420,
        key=f"mapa_leads_folium__g{st.session_state.get('filtros_gen', 0)}",
        returned_objects=["last_object_clicked"]
    )

    if retorno_mapa and retorno_mapa.get("last_object_clicked"):
        clicado = retorno_mapa["last_object_clicked"]
        lat_clique, lon_clique = float(clicado["lat"]), float(clicado["lng"])
        if not pontos_unicos.empty:
            _dist_lat = (pontos_unicos['lat_grp'] - lat_clique).abs()
            _dist_lon = (pontos_unicos['lon_grp'] - lon_clique).abs()
            _idx_perto = (_dist_lat + _dist_lon).idxmin()
            if _dist_lat.loc[_idx_perto] < 0.001 and _dist_lon.loc[_idx_perto] < 0.001:
                _ponto_exato = (
                    round(float(pontos_unicos.loc[_idx_perto, 'lat_grp']), 5),
                    round(float(pontos_unicos.loc[_idx_perto, 'lon_grp']), 5),
                )
                if st.session_state["ponto_clicado"] != _ponto_exato:
                    # Mapa como filtro: atualiza o ponto e a tabela abaixo
                    # ja reflete neste rerun. Sem st.rerun() para nao
                    # recarregar o mapa nem perder o nivel.
                    st.session_state["ponto_clicado"] = _ponto_exato
                    st.session_state["mapa_bounds_filtro"] = None
                    st.session_state["cnpj_selecionado_tabela"] = None
                    st.session_state["pagina_leads"] = 1

# ==============================================================================
# VISÃO: LISTA DE LEADS (PAGINADA) & ATENDIMENTO
# ==============================================================================
elif visao_atual == "Leads":
    ponto_ativo = st.session_state["ponto_clicado"]
    bounds_ativo = st.session_state.get("mapa_bounds_filtro")

    if ponto_ativo or bounds_ativo:
        col_aviso, col_limpar = st.columns([4, 1.2])
        with col_aviso:
            if ponto_ativo:
                lat_c, lon_c = ponto_ativo
                st.info(f"Lista filtrada pelo ponto selecionado no mapa (Lat: {lat_c}, Lon: {lon_c})")
            else:
                st.info("Lista filtrada pela área visível do mapa. Mova ou aproxime o mapa para ajustar a área.")
        with col_limpar:
            if st.button("Limpar filtro do mapa", icon=":material/filter_alt_off:", use_container_width=True):
                st.session_state["ponto_clicado"] = None
                st.session_state["mapa_bounds_filtro"] = None
                st.session_state["cnpj_selecionado_tabela"] = None
                st.session_state["pagina_leads"] = 1
                st.rerun()

        if ponto_ativo:
            lat_c, lon_c = ponto_ativo
            clausula_tabela = f"{clausula_where} AND ABS(({expr_lat}) - {lat_c}) < 0.001 AND ABS(({expr_lon}) - {lon_c}) < 0.001"
        else:
            lat_min_b, lon_min_b, lat_max_b, lon_max_b = bounds_ativo
            clausula_tabela = (
                f"{clausula_where} AND latitude BETWEEN {lat_min_b} AND {lat_max_b} "
                f"AND longitude BETWEEN {lon_min_b} AND {lon_max_b}"
            )
    else:
        clausula_tabela = clausula_where

    # Celular abre enxuto e com menos linhas; computador mantém a visão atual.
    # O usuário pode trocar nos seletores acima da tabela.
    try:
        _ua = str(st.context.headers.get("User-Agent", "")).lower()
    except Exception:
        _ua = ""
    _eh_celular = any(x in _ua for x in ("android", "iphone", "ipad", "mobile"))
    st.session_state.setdefault("linhas_por_pagina", 10 if _eh_celular else 25)
    st.session_state.setdefault("visao_colunas_leads", "Enxuta (celular)" if _eh_celular else "Completa")
    if st.session_state["linhas_por_pagina"] not in (5, 10, 15, 25):
        st.session_state["linhas_por_pagina"] = 25
    ITENS_POR_PAGINA = int(st.session_state["linhas_por_pagina"])
    total_tabela = query_scalar(f"SELECT COUNT(*) FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}", params)
    total_paginas = max(1, (int(total_tabela) + ITENS_POR_PAGINA - 1) // ITENS_POR_PAGINA)

    if st.session_state["pagina_leads"] > total_paginas:
        st.session_state["pagina_leads"] = total_paginas
    if st.session_state["pagina_leads"] < 1:
        st.session_state["pagina_leads"] = 1

    pagina_atual = st.session_state["pagina_leads"]
    offset_atual = (pagina_atual - 1) * ITENS_POR_PAGINA

    df_previa = query_df(f"""
        SELECT
            cnpj AS "CNPJ",
            nome_exibicao AS "Empresa",
            {expr_score_sql} AS score_pts,
            {expr_distancia_km} AS distancia_km,
            socio_administrador AS "Sócio-Administrador",
            {EXPR_TELEFONE_CONTATO} AS "Telefone",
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
        LIMIT {ITENS_POR_PAGINA} OFFSET {offset_atual}
    """, params)

    if not df_previa.empty:
        # Enriquecimento: registro gravado so com o codigo ("CNAE
        # 4744001") mostra a descricao oficial da tabela CNAE.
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
        if not df_contatos.empty:
            for _, c_row in df_contatos.iterrows():
                st_curto = nomes_curtos_status.get(c_row["status"], c_row["status"])
                mapa_status[c_row["cnpj"]] = st_curto
                dt_bruta = str(c_row["data_contato"]).split(" ")[0]
                mapa_data[c_row["cnpj"]] = dt_bruta[:6] + dt_bruta[8:10] if len(dt_bruta) == 10 else dt_bruta
                ret_bruta = str(c_row["data_retorno"]).strip()
                mapa_retorno[c_row["cnpj"]] = ret_bruta[:6] + ret_bruta[8:10] if len(ret_bruta) == 10 else "-"
                mapa_obs[c_row["cnpj"]] = c_row["observacao"]

        df_previa.insert(2, "Prioridade", df_previa["score_pts"].apply(lambda x: f"{faixa_prioridade(x)} · {int(x)}"))
        df_previa.insert(3, "Status", df_previa["CNPJ"].map(mapa_status).fillna("Pendente"))
        df_previa.insert(4, "Contato", df_previa["CNPJ"].map(mapa_data).fillna("-"))
        df_previa.insert(5, "Retorno", df_previa["CNPJ"].map(mapa_retorno).fillna("-"))
        df_previa.insert(6, "Obs.", df_previa["CNPJ"].map(mapa_obs).fillna(""))

        if raio_km_valor is not None:
            df_previa.insert(7, "Dist.", df_previa["distancia_km"].apply(lambda d: f"{d:.2f} km".replace(".", ",") if pd.notna(d) else "-"))

        df_previa.drop(columns=["score_pts", "distancia_km"], inplace=True)

    # No celular, lista e atendimento empilham em sequência (o
    # atendimento nasce abaixo da lista); no desktop, lado a lado.
    # Usa o User-Agent já lido no início desta visão, sem regra
    # global de CSS.
    if _eh_celular:
        col_tabela = st.container()
        col_atendimento = st.container()
    else:
        col_tabela, col_atendimento = st.columns([1.45, 1])

    with col_tabela:
        st.subheader(f"Leads ({total_tabela:,})".replace(",", "."))
        if int(total_tabela) > 500:
            st.caption("Dica: filtre por bairro ou segmento para montar uma lista diária acionável.")
        # Visualização Cards ou Tabela: Cards é o padrão (compactos e
        # de 1 toque no celular, sem tabela espremida); a tabela
        # completa continua a 1 toque na opção Tabela.
        if "visao_leads_modo" not in st.session_state:
            st.session_state["visao_leads_modo"] = "Cards"
        if hasattr(st, "segmented_control"):
            st.segmented_control(
                "Visualização", ["Cards", "Tabela"],
                key="visao_leads_modo", label_visibility="collapsed",
            )
        else:
            st.radio(
                "Visualização", ["Cards", "Tabela"],
                key="visao_leads_modo", horizontal=True, label_visibility="collapsed",
            )
        _modo_leads = st.session_state.get("visao_leads_modo") or "Cards"
        _col_linhas, _col_visao = st.columns(2)
        with _col_linhas:
            st.selectbox(
                "Linhas por página", options=[5, 10, 15, 25],
                key="linhas_por_pagina",
                on_change=lambda: st.session_state.__setitem__("pagina_leads", 1),
            )
        with _col_visao:
            if _modo_leads == "Tabela":
                st.selectbox(
                    "Colunas da tabela", options=["Completa", "Enxuta (celular)"],
                    key="visao_colunas_leads",
                )
            else:
                st.caption("Cards compactos: toque em Atender para abrir o lead no atendimento.")
        inicio_item = offset_atual + 1 if total_tabela > 0 else 0
        fim_item = min(offset_atual + len(df_previa), int(total_tabela))
        st.caption(
            f"Exibindo **{inicio_item} a {fim_item}** de **{total_tabela:,}** leads "
            f"(Página **{pagina_atual:,}** de **{total_paginas:,}**). Selecione uma linha para atender.".replace(",", ".")
        )
        
        df_exibicao = df_previa
        if df_previa.empty:
            st.warning("Nenhum lead encontrado com os filtros atuais. Amplie o bairro/segmento ou limpe os filtros.")
        else:
            ordem_colunas = [
                "Empresa", "CNPJ", "Telefone", "Endereço Completo", "Bairro",
                "Município", "Atividade Principal", "Sócio-Administrador",
                "Abertura", "Porte / Regime", "Natureza Jurídica",
                "Capital Social", "Dist.", "Prioridade", "Status",
                "Contato", "Retorno", "Obs.",
            ]
            df_previa = df_previa[[c for c in ordem_colunas if c in df_previa.columns]]
            if st.session_state.get("visao_colunas_leads") == "Enxuta (celular)":
                _colunas_enxutas = ["Empresa", "CNPJ", "Telefone", "Endereço Completo", "Bairro", "Município", "Sócio-Administrador", "Prioridade", "Status", "Dist."]
                df_exibicao = df_previa[[c for c in _colunas_enxutas if c in df_previa.columns]]
            else:
                df_exibicao = df_previa

        linhas_selecionadas = []
        if _modo_leads == "Cards":
            # Cards compactos de 1 toque: nome em capitalização natural,
            # bairro, telefone, prioridade e status, com Atender direto
            # (o painel Atendimento sincroniza pelo CNPJ selecionado).
            if not df_previa.empty:
                for _, _row_card in df_previa.iterrows():
                    with st.container(border=True):
                        st.markdown(f"**{formatar_nome_pt(_row_card['Empresa'])}**")
                        st.caption(
                            f"{formatar_nome_pt(_row_card['Bairro'])} · {_row_card['Telefone']} · "
                            f"Prioridade {_row_card['Prioridade']} · {_row_card['Status']}"
                        )
                        st.button(
                            "Atender", key=f"atender_card_{_row_card['CNPJ']}",
                            on_click=_selecionar_lead_card, args=(_row_card["CNPJ"],),
                            use_container_width=True,
                        )
        else:
            altura_tabela_dinamica = min(960, max(180, (len(df_previa) + 1) * 35 + 12))

            # Cópia só de exibição com nomes em capitalização natural;
            # df_previa (seleção e atendimento) segue com os dados
            # originais da base.
            _df_tabela = df_exibicao.copy()
            if "Empresa" in _df_tabela.columns:
                _df_tabela["Empresa"] = _df_tabela["Empresa"].apply(formatar_nome_pt)
            if "Sócio-Administrador" in _df_tabela.columns:
                _df_tabela["Sócio-Administrador"] = _df_tabela["Sócio-Administrador"].apply(formatar_nome_pt)

            evento_tabela = st.dataframe(
                _df_tabela,
                use_container_width=True,
                height=altura_tabela_dinamica,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key=f"tabela_leads_p{pagina_atual}_{ITENS_POR_PAGINA}_{st.session_state.get('visao_colunas_leads', 'Completa')}",
                column_config={
                    "Empresa": st.column_config.TextColumn("Empresa", width=190),
                    "Prioridade": st.column_config.TextColumn("Prioridade", width=86),
                    "Status": st.column_config.TextColumn("Status", width=82),
                    "Contato": st.column_config.TextColumn("Contato", width=80),
                    "Retorno": st.column_config.TextColumn("Retorno", width=80),
                    "Obs.": st.column_config.TextColumn("Obs.", width=110),
                    "Dist.": st.column_config.TextColumn("Dist.", width=75),
                    "Sócio-Administrador": st.column_config.TextColumn("Sócio", width=160),
                    "Telefone": st.column_config.TextColumn("Telefone", width=115),
                    "Endereço Completo": st.column_config.TextColumn("Endereço", width=230),
                    "Abertura": st.column_config.TextColumn("Abertura", width=90),
                    "Atividade Principal": st.column_config.TextColumn("Atividade", width=200),
                    "Porte / Regime": st.column_config.TextColumn("Porte", width=110),
                    "Natureza Jurídica": st.column_config.TextColumn("Natureza", width=160),
                    "Capital Social": st.column_config.TextColumn("Capital", width=100),
                    "CNPJ": st.column_config.TextColumn("CNPJ", width=135),
                    "Bairro": st.column_config.TextColumn("Bairro", width=120),
                    "Município": st.column_config.TextColumn("Município", width=120),
                },
            )
            linhas_selecionadas = evento_tabela.selection.rows if evento_tabela and hasattr(evento_tabela, "selection") else []

        # Paginação em 1 linha fixa: o container tz_paginacao vira uma
        # grade de 4 colunas iguais via CSS, em qualquer largura.
        with st.container(key="tz_paginacao"):
            c_pag1, c_pag2, c_pag3, c_pag4 = st.columns(4)
            with c_pag1:
                if st.button("⏮", key="btn_pag_primeira", disabled=(pagina_atual <= 1), use_container_width=True):
                    st.session_state["pagina_leads"] = 1
                    st.session_state["cnpj_selecionado_tabela"] = None
                    st.rerun()
            with c_pag2:
                if st.button("◀ Ant.", key="btn_pag_anterior", disabled=(pagina_atual <= 1), use_container_width=True):
                    st.session_state["pagina_leads"] = pagina_atual - 1
                    st.session_state["cnpj_selecionado_tabela"] = None
                    st.rerun()
            with c_pag3:
                if st.button("Próx. ▶", key="btn_pag_proxima", disabled=(pagina_atual >= total_paginas), use_container_width=True):
                    st.session_state["pagina_leads"] = pagina_atual + 1
                    st.session_state["cnpj_selecionado_tabela"] = None
                    st.rerun()
            with c_pag4:
                if st.button("⏭", key="btn_pag_ultima", disabled=(pagina_atual >= total_paginas), use_container_width=True):
                    st.session_state["pagina_leads"] = total_paginas
                    st.session_state["cnpj_selecionado_tabela"] = None
                    st.rerun()
        if linhas_selecionadas and not df_previa.empty:
            idx_sel = linhas_selecionadas[0]
            if idx_sel < len(df_previa):
                st.session_state["cnpj_selecionado_tabela"] = df_previa.iloc[idx_sel]["CNPJ"]

    with col_atendimento:
        st.subheader("Atendimento")

        if "fila_retorno_snapshot" in st.session_state:
            st.button(
                "Voltar para fila", key="voltar_fila_atendimento",
                on_click=voltar_para_fila, use_container_width=True,
            )
            st.caption("Volta para os demais leads da fila. O resultado salvo continua no kanban da carteira.")

        if not df_previa.empty:
            opcoes_leads = [
                f"{row['CNPJ']} | {formatar_nome_pt(row['Empresa'])} ({row['Telefone']})"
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
                "Lead ativo (página atual):",
                options=opcoes_leads,
                index=indice_padrao,
                key="select_lead_form"
            )

            cnpj_atual_form = lead_escolhido.split(" | ", 1)[0].strip()
            matches_cli = df_previa[df_previa["CNPJ"] == cnpj_atual_form]
            linha_cliente = matches_cli.iloc[0] if not matches_cli.empty else df_previa.iloc[0]

            status_opcoes = [
                "Selecione o resultado",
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
            info_ultimo_contato = "Nenhum registro seu neste lead ainda."

            if not df_contatos.empty:
                reg_existente = df_contatos[df_contatos["cnpj"] == cnpj_atual_form]
                if not reg_existente.empty:
                    st_salvo = reg_existente.iloc[0]["status"]
                    obs_anterior = reg_existente.iloc[0]["observacao"]
                    dt_salva = reg_existente.iloc[0]["data_contato"]
                    ret_salvo = reg_existente.iloc[0]["data_retorno"]
                    info_ultimo_contato = f"Sua última atuação: {dt_salva}"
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
                        <span>{formatar_nome_pt(linha_cliente['Empresa'])}</span>
                    </div>
                    <div style="font-size: 12px; color: #64748B; margin-bottom: 10px; padding-left: 24px;">
                        CNPJ: <b>{linha_cliente['CNPJ']}</b> &nbsp;|&nbsp; Abertura: <b>{linha_cliente['Abertura']}</b> &nbsp;|&nbsp; Prioridade Torozin: <b>{linha_cliente['Prioridade']}</b><br>
                        {info_ultimo_contato}
                    </div>
                    <div class="lead-info-row">
                        {SVG_USER}
                        <span><b>Sócio:</b> {formatar_nome_pt(linha_cliente['Sócio-Administrador'])}</span>
                    </div>
                    <div class="lead-info-row">
                        {SVG_PHONE}
                        <span><b>Telefone:</b> {linha_cliente['Telefone']}</span>
                    </div>
                    <div class="lead-info-row">
                        {SVG_BRIEFCASE}
                        <span><b>Atividade:</b> {formatar_nome_pt(linha_cliente['Atividade Principal'])}</span>
                    </div>
                    <div class="lead-info-row">
                        {SVG_PIN}
                        <span><b>Endereço:</b> {formatar_nome_pt(linha_cliente['Endereço Completo'])}</span>
                    </div>
                    <div class="acoes-grid">
                        {botao_wpp_html}
                        {botao_maps_html}
                    </div>
                </div>
                """
                st.markdown(cartao_html, unsafe_allow_html=True)
                _motivos = motivos_prioridade(linha_cliente)
                if _motivos:
                    st.caption("Por que esta prioridade: " + " · ".join(_motivos))
                if link_wpp and config_wpp.get("habilitado", True) and config_wpp.get("template", "").strip():
                    with st.expander("Prévia da mensagem do WhatsApp", expanded=False):
                        st.write(
                            formatar_mensagem_whatsapp(
                                config_wpp["template"], linha_cliente["Empresa"],
                                linha_cliente["Sócio-Administrador"], linha_cliente["Bairro"],
                                linha_cliente["Município"],
                            )
                        )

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
                        {EXPR_TELEFONE_CONTATO} AS "Telefone",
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

            # Toggle nativo (rodada 2): mesmo switch dos demais. O
            # padrão inicial continua sendo "ligado" quando já existe
            # retorno salvo para este lead.
            _chave_agendar = f"agendar_retorno_{cnpj_atual_form}"
            if _chave_agendar not in st.session_state:
                st.session_state[_chave_agendar] = retorno_anterior_date is not None
            agendar_retorno = st.toggle(
                "Agendar data de retorno (follow-up)",
                key=_chave_agendar,
            )
            with st.form(key=f"form_contato_{cnpj_atual_form}"):
                status_escolhido = st.selectbox(
                    "Resultado do Contato (Visível apenas para você)",
                    options=status_opcoes,
                    index=idx_status_padrao
                )
                data_ret_input = st.date_input(
                    "Data do próximo retorno",
                    value=retorno_anterior_date if retorno_anterior_date else date.today(),
                    format="DD/MM/YYYY",
                    disabled=not agendar_retorno,
                    help="Só fica ativo quando o Agendar data de retorno (follow-up), acima, está ligado.",
                )
                obs_texto = st.text_area(
                    "Observação Privada",
                    value=obs_anterior,
                    height=80,
                    placeholder="Ex.: Falado com sócio, retornar na quinta-feira..."
                )
                btn_salvar = st.form_submit_button("Registrar atendimento", icon=":material/save:", type="primary", use_container_width=True)

                if btn_salvar and status_escolhido == "Selecione o resultado":
                    st.warning("Selecione o resultado do contato antes de salvar.")
                elif btn_salvar:
                    data_ret_str = data_ret_input.strftime("%d/%m/%Y") if agendar_retorno else ""
                    with st.spinner("Salvando na sua conta..."):
                        salvar_contato_usuario(
                            cnpj=cnpj_atual_form,
                            empresa=linha_cliente["Empresa"],
                            status=status_escolhido,
                            data_retorno_str=data_ret_str,
                            observacao=obs_texto
                        )
                    st.toast("Atendimento salvo!", icon="✅")
                    st.success("Tarefa salva exclusivamente na sua conta!")
                    st.rerun()
        else:
            st.info("Nenhum lead encontrado para os filtros selecionados.")

# ==============================================================================
# VISÃO: PARAMETRIZAÇÃO DA MENSAGEM PADRÃO DO WHATSAPP
# ==============================================================================
elif visao_atual == "Mensagem":
    st.subheader("Mensagem de abordagem")
    st.caption("Defina o texto padrão que será preenchido automaticamente ao clicar no botão WhatsApp do atendimento. Ele fica salvo na sua conta e volta no próximo login.")

    # Os widgets usam chaves próprias inicializadas da conta, para os
    # botões de modelo e o salvar funcionarem por callback (que roda
    # antes do corpo e pode trocar o valor dos widgets sem erro).
    if "wpp_template_input" not in st.session_state:
        st.session_state["wpp_template_input"] = config_wpp.get("template", MENSAGEM_WPP_PADRAO)
    if "wpp_habilitado_input" not in st.session_state:
        st.session_state["wpp_habilitado_input"] = bool(config_wpp.get("habilitado", True))

    def _salvar_mensagem_padrao():
        _nova = {
            "habilitado": bool(st.session_state.get("wpp_habilitado_input", True)),
            "template": str(st.session_state.get("wpp_template_input", "")).strip(),
        }
        st.session_state["config_wpp"] = _nova
        st.session_state["_wpp_msg_salva_conta"] = bool(
            salvar_config_wpp(user_id_atual, _nova)
        )

    _MODELOS_WPP = [
        ("Abordagem direta", "Olá {socio}, tudo bem? Falo com o responsável pela {empresa}? Trabalho ajudando empresas de {bairro} a encontrar clientes novos e queria te mostrar, em 2 minutos, como isso funciona na prática. Pode ser?"),
        ("Empresa recém-aberta", "Olá {socio}, tudo bem? Vi que a {empresa} abriu recentemente em {bairro}. Parabéns pela nova fase. Trabalho ajudando empresas da região a conquistar os primeiros clientes e queria trocar uma ideia rápida com você. Pode ser?"),
        ("Retorno rápido", "Olá {socio}, tudo bem? Retornando nosso contato sobre a {empresa}. Ficou alguma dúvida que eu possa ajudar a resolver? Consigo te atender rapidinho por aqui."),
    ]

    with st.container(border=True):
        wpp_habilitado_ui = st.toggle(
            "Habilitar mensagem inicial automática ao abrir o WhatsApp",
            key="wpp_habilitado_input",
        )

        st.markdown("**Modelos prontos** (toque para preencher o texto e edite como quiser):")
        # Pills compactos no lugar de 3 botões gigantes empilhados.
        # A pill escolhida preenche o texto uma única vez (guarda em
        # _ultimo_pill_wpp); a escrita acontece antes do text_area ser
        # desenhado neste rerun, então o valor novo já nasce no campo.
        _sel_modelo_wpp = st.pills(
            "Modelos prontos",
            [_nome_mw for _nome_mw, _ in _MODELOS_WPP],
            selection_mode="single",
            key="pills_modelos_wpp",
            label_visibility="collapsed",
        )
        if _sel_modelo_wpp and st.session_state.get("_ultimo_pill_wpp") != _sel_modelo_wpp:
            st.session_state["_ultimo_pill_wpp"] = _sel_modelo_wpp
            st.session_state["wpp_template_input"] = dict(_MODELOS_WPP)[_sel_modelo_wpp]
        elif not _sel_modelo_wpp:
            st.session_state["_ultimo_pill_wpp"] = None

        wpp_template_ui = st.text_area(
            "Texto da mensagem inicial",
            key="wpp_template_input",
            height=200,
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
            st.info(f"**Prévia da mensagem para {formatar_nome_pt(ex_emp)}:**\n\n{previa_msg}")
        else:
            st.warning("Função desabilitada: ao clicar em WhatsApp, a conversa abrirá sem texto preenchido.")

        if st.button("Salvar mensagem padrão", icon=":material/save:", type="primary", use_container_width=True, on_click=_salvar_mensagem_padrao):
            pass
        if "_wpp_msg_salva_conta" in st.session_state:
            _salva_conta = st.session_state.pop("_wpp_msg_salva_conta")
            st.toast("Mensagem salva na sua conta!")
            if _salva_conta:
                st.success("Mensagem padrão salva na sua conta! Ela volta automaticamente no próximo login.")
            else:
                st.success("Mensagem padrão atualizada para a sua sessão! (A gravação na conta está indisponível no momento.)")

# ==============================================================================
# VISÃO: FILA DO DIA, KANBAN, EXPORTAÇÃO (PRO) & TAREFAS
# ==============================================================================
elif visao_atual == "Fila do dia":
    # --- FILA DO DIA: Prioridade A ainda sem atendimento, no filtro atual ---
    st.subheader("Fila do dia")
    st.caption("Os 20 leads de Prioridade A mais fortes do filtro atual que você ainda não atendeu. Comece por aqui.")
    _cond_fila = f"{clausula_where} AND ({expr_score_sql}) >= 75"
    _params_fila = list(params)
    if cnpjs_contatados_lista:
        _placeholders_fila = ", ".join(["?"] * len(cnpjs_contatados_lista))
        _cond_fila += f" AND cnpj NOT IN ({_placeholders_fila})"
        _params_fila.extend(cnpjs_contatados_lista)
    try:
        df_fila = query_df(f"""
            SELECT
                cnpj AS "CNPJ",
                nome_exibicao AS "Empresa",
                {expr_score_sql} AS score_pts,
                socio_administrador AS "Sócio",
                {EXPR_TELEFONE_CONTATO} AS "Telefone",
                bairro AS "Bairro",
                cidade AS "Município"
            FROM '{ARQUIVO_PARQUET}'
            WHERE {_cond_fila}
            ORDER BY score_pts DESC, nome_exibicao
            LIMIT 20
        """, _params_fila)
    except Exception:
        df_fila = pd.DataFrame()

    if "fila_retorno_snapshot" in st.session_state:
        st.info("Você está atendendo um lead da fila, por isso a lista está filtrada nele.")
        st.button(
            "Voltar para fila", key="voltar_fila_carteira",
            on_click=voltar_para_fila, use_container_width=True,
        )
        st.caption("Restaura os filtros da fila para ver os demais leads. O resultado salvo continua no kanban abaixo.")

    if df_fila.empty:
        st.info("Nenhum lead de Prioridade A pendente neste filtro. Ajuste bairro ou segmento para montar a fila de hoje.")
    else:
        for _i_fila, _lead_fila in df_fila.iterrows():
            with st.container(border=True):
                # Nomes em capitalização natural só na exibição; o link
                # e o atendimento seguem com os dados originais.
                st.markdown(
                    f"**{formatar_nome_pt(_lead_fila['Empresa'])}**  \n"
                    f"Prioridade A · {int(_lead_fila['score_pts'])} pontos · "
                    f"{formatar_nome_pt(_lead_fila['Bairro'])}, {formatar_nome_pt(_lead_fila['Município'])} · Sócio: {formatar_nome_pt(_lead_fila['Sócio'])}"
                )
                _link_wpp_fila = montar_link_whatsapp(
                    _lead_fila["Telefone"], _lead_fila["Empresa"],
                    _lead_fila["Sócio"], _lead_fila["Bairro"], _lead_fila["Município"],
                )
                # Botões enxutos lado a lado (metade da largura cada),
                # confortáveis no celular e no desktop.
                _col_wpp_fila, _col_atender_fila = st.columns(2)
                if _link_wpp_fila:
                    _col_wpp_fila.markdown(f'<a href="{_link_wpp_fila}" target="_blank" rel="noopener noreferrer" class="btn-acao-wpp">{SVG_WHATSAPP}<span>WhatsApp</span></a>', unsafe_allow_html=True)
                else:
                    _col_wpp_fila.caption("Sem WhatsApp")
                _col_atender_fila.button(
                    "Atender", key=f"atender_fila_{_lead_fila['CNPJ']}",
                    on_click=atender_lead_da_fila, args=(_lead_fila["CNPJ"],),
                    use_container_width=True,
                )
        st.caption("Ao tocar em Atender, a busca filtra para esse lead e ele abre no atendimento da visão Leads. Use Voltar para fila para rever os demais leads, sem perder o resultado salvo no kanban.")

    st.divider()

    # --- KANBAN DA CARTEIRA: tarefas por status ---
    st.subheader("Kanban da carteira")
    st.caption("Suas tarefas agrupadas por resultado. Para mudar um cartão de coluna, abra o lead no atendimento e salve o novo resultado.")
    _status_kanban = [
        "Contatado - Em Negociação",
        "Contatado - Retornar Depois",
        "Fechado / Cliente",
        "Contatado - Sem Interesse",
        "Contatado - Número Inexistente",
    ]
    if df_contatos.empty:
        st.info("Nenhuma tarefa registrada ainda. Atenda um lead da fila do dia para o primeiro cartão aparecer aqui.")
    else:
        with st.container(key="tz_kanban"):
            _colunas_kanban = st.columns(len(_status_kanban))
            for _col_kanban, _status_kanban_atual in zip(_colunas_kanban, _status_kanban):
                with _col_kanban:
                    _cartoes = df_contatos[df_contatos["status"] == _status_kanban_atual]
                    st.markdown(f"**{_status_kanban_atual}** ({len(_cartoes)})")
                    if _cartoes.empty:
                        st.caption("Nenhum cartão.")
                    for _, _cartao in _cartoes.head(30).iterrows():
                        with st.container(border=True):
                            st.markdown(f"**{_cartao['empresa']}**")
                            if str(_cartao["data_retorno"]).strip():
                                st.caption(f"Retorno: {_cartao['data_retorno']}")
                            if str(_cartao["observacao"]).strip():
                                st.caption(str(_cartao["observacao"])[:120])
                    if len(_cartoes) > 30:
                        st.caption(f"E mais {len(_cartoes) - 30} cartão(ões) nesta coluna.")

    st.divider()
    st.subheader("Exportação da Base Filtrada (Lotes de até 50 Leads)")
    st.caption("Arquivos CSV (separador ;) ou Excel com CNPJ, empresa, prioridade, sócio, telefone, atividade, porte, abertura, capital, bairro, município e endereço, além do seu status/observação quando houver.")

    if not usuario["pode_exportar"]:
        with st.container(border=True):
            st.warning("🔒 **Recurso Exclusivo para Assinantes do Plano PRO**")
            st.write(
                "Durante o período de teste gratuito de 7 dias, você pode navegar livremente pelo mapa, "
                "aplicar todos os filtros, registrar suas tarefas e abordar leads no WhatsApp. "
                "O download de planilhas em **CSV e Excel** (até 50 leads por exportação) é liberado imediatamente ao ativar o **Plano PRO** na visão **Plano**."
            )
    else:
        LIMITE_EXPORTACAO = 50
        qtd_exportar = min(int(total_tabela), LIMITE_EXPORTACAO)

        if total_tabela > LIMITE_EXPORTACAO:
            st.info(
                f"O filtro atual possui **{total_tabela:,}** empresas. Para manter a agilidade operacional, "
                f"cada exportação gera os **{LIMITE_EXPORTACAO} leads mais bem ranqueados** do filtro atual "
                f"(use os filtros de Rua, Bairro ou Prioridade para segmentar lotes específicos).".replace(",", ".")
            )

        if qtd_exportar == 0:
            st.warning("Nenhum lead encontrado para exportar com os filtros atuais.")
        else:
            col_b1, col_b2, _ = st.columns([1.2, 1.2, 2.6])
            with col_b1:
                if st.button(f"Preparar CSV ({qtd_exportar} leads)", icon=":material/table_view:", use_container_width=True):
                    df_exp = query_df(f"""
                        SELECT
                            cnpj AS "CNPJ", nome_exibicao AS "Empresa", {expr_score_sql} AS "Prioridade (0-100)",
                            socio_administrador AS "Sócio-Administrador",
                            {EXPR_TELEFONE_CONTATO} AS "Telefone", atividade_principal AS "Atividade Principal",
                            classificacao AS "Porte / Regime", natureza_juridica AS "Natureza Jurídica",
                            data_abertura AS "Data de Abertura", capital_social AS "Capital Social",
                            bairro AS "Bairro", cidade AS "Município", endereco AS "Endereço Completo"
                        FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}
                        ORDER BY {clausula_order}
                        LIMIT {LIMITE_EXPORTACAO}
                    """, params)
                    if not df_exp.empty:
                        pass
                    if not df_contatos.empty:
                        df_exp = df_exp.merge(
                            df_contatos[["cnpj", "status", "data_contato", "data_retorno", "observacao"]],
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
                if st.button(f"Preparar Excel ({qtd_exportar} leads)", icon=":material/description:", use_container_width=True):
                    df_exp = query_df(f"""
                        SELECT
                            cnpj AS "CNPJ", nome_exibicao AS "Empresa", {expr_score_sql} AS "Prioridade (0-100)",
                            socio_administrador AS "Sócio-Administrador",
                            {EXPR_TELEFONE_CONTATO} AS "Telefone", atividade_principal AS "Atividade Principal",
                            classificacao AS "Porte / Regime", natureza_juridica AS "Natureza Jurídica",
                            data_abertura AS "Data de Abertura", capital_social AS "Capital Social",
                            bairro AS "Bairro", cidade AS "Município", endereco AS "Endereço Completo"
                        FROM '{ARQUIVO_PARQUET}' WHERE {clausula_tabela}
                        ORDER BY {clausula_order}
                        LIMIT {LIMITE_EXPORTACAO}
                    """, params)
                    if not df_exp.empty:
                        pass
                    if not df_contatos.empty:
                        df_exp = df_exp.merge(
                            df_contatos[["cnpj", "status", "data_contato", "data_retorno", "observacao"]],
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

    st.divider()
    st.subheader("Retornos de hoje e atrasados")
    if df_contatos.empty:
        st.info("Nenhum retorno agendado ainda.")
    else:
        df_retornos = df_contatos[df_contatos["data_retorno"].apply(retorno_vencido_ou_hoje)]
        if df_retornos.empty:
            st.success("Nenhum retorno vencendo hoje. 🎉")
        else:
            st.dataframe(
                df_retornos.rename(columns={
                    "empresa": "Empresa", "cnpj": "CNPJ", "status": "Status",
                    "data_retorno": "Retorno", "observacao": "Observação",
                })[["Empresa", "CNPJ", "Status", "Retorno", "Observação"]],
                use_container_width=True, hide_index=True,
            )
            st.caption("Use o filtro “Meus Contatos (Status)” → “Retornos Pendentes” na lista para abrir e abordar esses leads.")

    st.divider()
    st.subheader("Minhas Tarefas & Histórico Privado de Contatos")
    st.caption("Apenas você visualiza as informações abaixo.")
    if df_contatos.empty:
        st.info("Você ainda não registrou nenhum atendimento. Selecione um lead na visão Leads para começar.")
    else:
        c_res1, c_res2 = st.columns([1, 2])
        with c_res1:
            st.markdown("**Resumo por Status**")
            df_st_grp = df_contatos["status"].value_counts().reset_index()
            df_st_grp.columns = ["Status", "Quantidade"]
            st.dataframe(df_st_grp, use_container_width=True, hide_index=True)
        with c_res2:
            st.markdown("**Meus Contatos Registrados**")
            st.dataframe(
                df_contatos.rename(columns={
                    "cnpj": "CNPJ",
                    "empresa": "Empresa",
                    "status": "Status",
                    "data_retorno": "Retorno Agendado",
                    "observacao": "Observação",
                    "data_contato": "Data do Registro"
                }),
                use_container_width=True,
                hide_index=True
            )

# ==============================================================================
# VISÃO: MEU PLANO & ASSINATURA (CARTÃO, PIX, DCC E CANCELAMENTO)
# ==============================================================================
elif visao_atual == "Plano":
    st.subheader("Seu plano")
    renderizar_checkout_pro(usuario, user_id_atual, chave_prefixo="aba_plano")

gc.collect()
