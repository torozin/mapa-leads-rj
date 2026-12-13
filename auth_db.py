import re
from datetime import datetime, timezone, timedelta
import streamlit as st
from supabase import create_client, Client


@st.cache_resource
def get_supabase() -> Client:
    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_KEY"]
    return create_client(url, key)


def limpar_numeros(valor: str) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def validar_cpf(cpf: str) -> bool:
    cpf = limpar_numeros(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False

    soma1 = sum(int(cpf[i]) * (10 - i) for i in range(9))
    digito1 = (soma1 * 10 % 11) % 10

    soma2 = sum(int(cpf[i]) * (11 - i) for i in range(10))
    digito2 = (soma2 * 10 % 11) % 10

    return cpf[-2:] == f"{digito1}{digito2}"


def validar_cnpj(cnpj: str) -> bool:
    cnpj = limpar_numeros(cnpj)
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False

    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma1 = sum(int(cnpj[i]) * pesos1[i] for i in range(12))
    resto1 = soma1 % 11
    digito1 = 0 if resto1 < 2 else 11 - resto1

    pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma2 = sum(int(cnpj[i]) * pesos2[i] for i in range(13))
    resto2 = soma2 % 11
    digito2 = 0 if resto2 < 2 else 11 - resto2

    return cnpj[-2:] == f"{digito1}{digito2}"


def validar_cpf_ou_cnpj(documento: str) -> tuple[bool, str]:
    doc_limpo = limpar_numeros(documento)
    if len(doc_limpo) == 11:
        return (validar_cpf(doc_limpo), doc_limpo)
    if len(doc_limpo) == 14:
        return (validar_cnpj(doc_limpo), doc_limpo)
    return (False, doc_limpo)


def validar_formato_email(email: str) -> bool:
    padrao = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return bool(re.match(padrao, email.strip()))


def cadastrar_usuario(
    nome: str, email: str, cpf_cnpj: str, whatsapp: str, senha: str
) -> tuple[bool, str]:
    supabase = get_supabase()
    email_limpo = email.strip().lower()
    whats_limpo = limpar_numeros(whatsapp)

    if not validar_formato_email(email_limpo):
        return False, "Informe um endereço de e-mail válido."

    doc_valido, doc_limpo = validar_cpf_ou_cnpj(cpf_cnpj)
    if not doc_valido:
        return False, "CPF ou CNPJ inválido. Verifique os números digitados."

    if len(whats_limpo) < 10:
        return False, "Informe um WhatsApp válido com DDD."

    if len(senha) < 6:
        return False, "A senha deve ter pelo menos 6 caracteres."

    # 1. Garante que o CPF/CNPJ nunca foi usado em outra conta grátis
    doc_existente = (
        supabase.table("perfis_usuarios")
        .select("id")
        .eq("cpf_cnpj", doc_limpo)
        .execute()
    )
    if doc_existente.data:
        return False, "Este CPF/CNPJ já possui cadastro na plataforma."

    # 2. Cria o usuário no Supabase Auth (envia e-mail de confirmação automaticamente)
    try:
        auth_res = supabase.auth.sign_up(
            {
                "email": email_limpo,
                "password": senha,
                "options": {
                    "data": {
                        "nome": nome.strip(),
                        "cpf_cnpj": doc_limpo,
                        "whatsapp": whats_limpo,
                    }
                },
            }
        )
    except Exception as e:
        msg_erro = str(e).lower()
        if "already registered" in msg_erro or "user already exists" in msg_erro:
            return False, "Este e-mail já está cadastrado. Verifique sua caixa de entrada ou faça login."
        return False, f"Erro ao cadastrar: {e}"

    if not auth_res.user:
        return False, "Não foi possível concluir o cadastro. Verifique os dados."

    # 3. Grava o perfil comercial com 7 dias de teste gratuito
    agora = datetime.now(timezone.utc)
    validade_trial = agora + timedelta(days=7)

    novo_perfil = {
        "id": auth_res.user.id,
        "nome": nome.strip(),
        "email": email_limpo,
        "cpf_cnpj": doc_limpo,
        "whatsapp": whats_limpo,
        "plano": "free_trial",
        "status_assinatura": "trial",
        "data_cadastro": agora.isoformat(),
        "validade_acesso": validade_trial.isoformat(),
    }

    supabase.table("perfis_usuarios").insert(novo_perfil).execute()

    return (
        True,
        "Cadastro criado! Enviamos um link de confirmação para o seu e-mail. "
        "Clique no link recebido antes de fazer seu primeiro login.",
    )


def autenticar_usuario(email: str, senha: str) -> tuple[bool, dict | str]:
    supabase = get_supabase()
    email_limpo = email.strip().lower()

    try:
        auth_res = supabase.auth.sign_in_with_password(
            {"email": email_limpo, "password": senha}
        )
    except Exception as e:
        msg_erro = str(e).lower()
        if "email not confirmed" in msg_erro:
            return (
                False,
                "Seu e-mail ainda não foi confirmado. Verifique sua caixa de entrada (e spam) e clique no link de ativação.",
            )
        return False, "E-mail ou senha incorretos."

    if not auth_res.user:
        return False, "E-mail ou senha incorretos."

    perfil_res = (
        supabase.table("perfis_usuarios")
        .select("*")
        .eq("id", auth_res.user.id)
        .execute()
    )

    if not perfil_res.data:
        return False, "Perfil de usuário não encontrado. Entre em contato com o suporte."

    return True, verificar_status_acesso(perfil_res.data[0])


def reenviar_email_confirmacao(email: str) -> tuple[bool, str]:
    supabase = get_supabase()
    try:
        supabase.auth.resend({"type": "signup", "email": email.strip().lower()})
        return True, "Novo link de confirmação enviado! Confira sua caixa de entrada e spam."
    except Exception:
        return False, "Não foi possível reenviar agora. Aguarde alguns instantes e tente novamente."


def verificar_status_acesso(usuario: dict) -> dict:
    agora = datetime.now(timezone.utc)
    validade = datetime.fromisoformat(usuario["validade_acesso"].replace("Z", "+00:00"))
    dias_restantes = max(0, (validade - agora).days)

    acesso_liberado = agora <= validade and usuario["plano"] in ("free_trial", "pro")
    pode_exportar = acesso_liberado and (usuario["plano"] == "pro")

    if not acesso_liberado and usuario["plano"] == "free_trial":
        supabase = get_supabase()
        supabase.table("perfis_usuarios").update({"plano": "expirado"}).eq("id", usuario["id"]).execute()
        usuario["plano"] = "expirado"

    usuario["acesso_liberado"] = acesso_liberado
    usuario["pode_exportar"] = pode_exportar
    usuario["dias_restantes"] = dias_restantes
    return usuario


# ==============================================================================
# CONTROLE DE TAREFAS ISOLADO POR USUÁRIO
# ==============================================================================

def listar_tarefas_usuario(user_id: str) -> list[dict]:
    supabase = get_supabase()
    res = (
        supabase.table("tarefas_leads")
        .select("*")
        .eq("user_id", user_id)
        .order("atualizado_em", desc=True)
        .execute()
    )
    return res.data or []


def salvar_tarefa_usuario(
    user_id: str,
    cnpj: str,
    nome_empresa: str,
    status_contato: str,
    data_retorno: str | None,
    observacao: str,
) -> bool:
    supabase = get_supabase()
    payload = {
        "user_id": user_id,
        "cnpj": cnpj.strip(),
        "nome_empresa": nome_empresa.strip(),
        "status_contato": status_contato,
        "data_retorno": data_retorno if data_retorno else None,
        "observacao": observacao.strip(),
        "atualizado_em": datetime.now(timezone.utc).isoformat(),
    }

    res = (
        supabase.table("tarefas_leads")
        .upsert(payload, on_conflict="user_id,cnpj")
        .execute()
    )
    return bool(res.data)

def remover_tarefa_usuario(user_id: str, cnpj: str) -> bool:
    supabase = get_supabase()
    res = supabase.table("tarefas_leads").delete().eq("user_id", user_id).eq("cnpj", cnpj.strip()).execute()
    return True
