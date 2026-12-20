import re
import uuid
from datetime import datetime, timedelta, timezone
import streamlit as st
try:
    from supabase import create_client
except Exception:
    create_client = None
try:
    from supabase import Client
except Exception:
    Client = object


def get_supabase() -> Client:
    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_KEY"]
    return create_client(url, key)


def limpar_numeros(texto: str) -> str:
    return re.sub(r"\D", "", str(texto or ""))


def validar_cpf(cpf: str) -> bool:
    cpf = limpar_numeros(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    soma1 = sum(int(cpf[i]) * (10 - i) for i in range(9))
    dig1 = (soma1 * 10) % 11
    dig1 = 0 if dig1 == 10 else dig1
    soma2 = sum(int(cpf[i]) * (11 - i) for i in range(10))
    dig2 = (soma2 * 10) % 11
    dig2 = 0 if dig2 == 10 else dig2
    return cpf[-2:] == f"{dig1}{dig2}"


def validar_cnpj(cnpj: str) -> bool:
    cnpj = limpar_numeros(cnpj)
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma1 = sum(int(cnpj[i]) * pesos1[i] for i in range(12))
    resto1 = soma1 % 11
    dig1 = 0 if resto1 < 2 else 11 - resto1
    pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma2 = sum(int(cnpj[i]) * pesos2[i] for i in range(13))
    resto2 = soma2 % 11
    dig2 = 0 if resto2 < 2 else 11 - resto2
    return cnpj[-2:] == f"{dig1}{dig2}"


def validar_cpf_ou_cnpj(doc: str) -> tuple[bool, str]:
    num = limpar_numeros(doc)
    if len(num) == 11:
        return (True, num) if validar_cpf(num) else (False, "CPF inválido.")
    elif len(num) == 14:
        return (True, num) if validar_cnpj(num) else (False, "CNPJ inválido.")
    return False, "Informe um CPF (11 dígitos) ou CNPJ (14 dígitos) válido."


def validar_formato_email(email: str) -> bool:
    padrao = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return bool(re.match(padrao, str(email or "").strip()))


def _nome_a_partir_do_email(email: str) -> str:
    local = str(email or "").split("@", 1)[0]
    nome = re.sub(r"[._+\-]+", " ", local).strip()
    nome = re.sub(r"\s+", " ", nome)
    return nome.title() if len(nome) >= 3 else "Usuário Torozin"


def cadastrar_usuario(
    nome: str = "",
    email: str = "",
    cpf_cnpj: str = "",
    whatsapp: str = "",
    senha: str = "",
    aceite_termo_versao: str = "",
    aceite_termo_em: str = "",
) -> tuple[bool, str]:
    """Cadastro curto: só e-mail e senha são obrigatórios.

    Nome, CPF/CNPJ e WhatsApp são opcionais nesta etapa e podem ser
    completados depois, antes da assinatura. Quando CPF/CNPJ é informado,
    ele é validado e continua único entre as contas. O aceite do Termo
    (versão e data/hora da confirmação de leitura) é obrigatório e fica
    registrado nos metadados do usuário no Supabase Auth.
    """
    if not str(aceite_termo_versao or "").strip():
        return False, (
            "Para concluir o cadastro, confirme que leu e concorda com o "
            "Termo de Aceite."
        )
    supabase = get_supabase()
    email_limpo = str(email or "").strip().lower()
    nome_limpo = str(nome or "").strip() or _nome_a_partir_do_email(email_limpo)
    whats_limpo = limpar_numeros(whatsapp)
    doc_informado = bool(str(cpf_cnpj or "").strip())

    if len(nome_limpo) < 3:
        nome_limpo = _nome_a_partir_do_email(email_limpo)
    if not validar_formato_email(email_limpo):
        return False, "Informe um endereço de e-mail válido."
    if len(str(senha or "")) < 6:
        return False, "A senha deve ter no mínimo 6 caracteres."

    doc_limpo = None
    if doc_informado:
        ok_doc, doc_ou_erro = validar_cpf_ou_cnpj(cpf_cnpj)
        if not ok_doc:
            return False, doc_ou_erro
        doc_limpo = doc_ou_erro

    if whats_limpo and (len(whats_limpo) < 10 or len(whats_limpo) > 13):
        return False, "Informe um número de WhatsApp válido com DDD ou deixe o campo em branco."

    if doc_limpo:
        doc_existente = (
            supabase.table("perfis_usuarios")
            .select("id")
            .eq("cpf_cnpj", doc_limpo)
            .execute()
        )
        if doc_existente.data:
            return False, "Este CPF ou CNPJ já possui uma conta cadastrada no Torozin."

    email_existente = (
        supabase.table("perfis_usuarios")
        .select("id")
        .eq("email", email_limpo)
        .execute()
    )
    if email_existente.data:
        return False, "Este e-mail já está cadastrado. Tente entrar ou recuperar sua senha."

    try:
        res_auth = supabase.auth.sign_up(
            {
                "email": email_limpo,
                "password": senha,
                "options": {
                    "email_redirect_to": "https://mapa-leads-rj-torozin.streamlit.app/",
                    "data": {
                        "aceite_termo_versao": str(aceite_termo_versao).strip(),
                        "aceite_termo_em": (
                            str(aceite_termo_em or "").strip()
                            or datetime.now(timezone.utc).isoformat()
                        ),
                    },
                },
            }
        )
        if not res_auth.user:
            return False, "Não foi possível criar o usuário. Tente novamente."

        perfil = {
            "id": res_auth.user.id,
            "nome": nome_limpo,
            "email": email_limpo,
            "cpf_cnpj": doc_limpo,
            "whatsapp": whats_limpo or None,
            "plano": "free_trial",
            "status_assinatura": "trial",
            "validade_acesso": (
                datetime.now(timezone.utc) + timedelta(days=7)
            ).isoformat(),
        }
        try:
            supabase.table("perfis_usuarios").insert(perfil).execute()
        except Exception as erro_perfil:
            # Compatibilidade com bancos antigos em que cpf_cnpj/whatsapp
            # ainda são NOT NULL: grava marcadores pendentes e únicos para
            # não deixar o usuário do Auth sem perfil. A tela de assinatura
            # pede os dados reais antes de qualquer cobrança.
            texto_erro = str(erro_perfil).lower()
            if "23502" not in texto_erro and "not-null" not in texto_erro and "not null" not in texto_erro:
                raise
            perfil_compativel = dict(perfil)
            if not perfil_compativel.get("cpf_cnpj"):
                perfil_compativel["cpf_cnpj"] = f"pendente-{res_auth.user.id}"
            if not perfil_compativel.get("whatsapp"):
                perfil_compativel["whatsapp"] = ""
            supabase.table("perfis_usuarios").insert(perfil_compativel).execute()

        return (
            True,
            "Cadastro realizado! Enviamos um link de confirmação para o seu e-mail. "
            "Clique nele para ativar seus 7 dias grátis.",
        )
    except Exception as e:
        msg_erro = str(e).lower()
        if "already registered" in msg_erro or "already exists" in msg_erro:
            return False, "Este e-mail já está registrado. Verifique sua caixa de entrada ou redefina a senha."
        return False, f"Erro ao concluir cadastro: {e}"


def completar_perfil_usuario(
    user_id: str, nome: str, cpf_cnpj: str, whatsapp: str
) -> tuple[bool, str]:
    """Completa os dados pedidos só na assinatura, mantendo CPF/CNPJ único."""
    nome_limpo = str(nome or "").strip()
    whats_limpo = limpar_numeros(whatsapp)
    if len(nome_limpo) < 3:
        return False, "Informe seu nome completo ou razão social."
    ok_doc, doc_ou_erro = validar_cpf_ou_cnpj(cpf_cnpj)
    if not ok_doc:
        return False, doc_ou_erro
    if len(whats_limpo) < 10 or len(whats_limpo) > 13:
        return False, "Informe um número de WhatsApp válido com DDD."

    supabase = get_supabase()
    doc_existente = (
        supabase.table("perfis_usuarios")
        .select("id")
        .eq("cpf_cnpj", doc_ou_erro)
        .neq("id", user_id)
        .execute()
    )
    if doc_existente.data:
        return False, "Este CPF ou CNPJ já possui uma conta cadastrada no Torozin."

    try:
        supabase.table("perfis_usuarios").update(
            {
                "nome": nome_limpo,
                "cpf_cnpj": doc_ou_erro,
                "whatsapp": whats_limpo,
            }
        ).eq("id", user_id).execute()
        return True, "Dados completados. Agora você já pode assinar o PRO."
    except Exception as e:
        if "duplicate" in str(e).lower() or "unique" in str(e).lower():
            return False, "Este CPF ou CNPJ já possui uma conta cadastrada no Torozin."
        return False, "Não foi possível salvar seus dados agora. Tente novamente."

def autenticar_usuario(email: str, senha: str) -> tuple[bool, dict | str]:
    supabase = get_supabase()
    email_limpo = str(email or "").strip().lower()

    try:
        res_auth = supabase.auth.sign_in_with_password(
            {"email": email_limpo, "password": senha}
        )
        if not res_auth.user:
            return False, "E-mail ou senha inválidos."

        # Instancia cliente limpo com a chave do backend para ler o perfil sem bloqueio de sessão
        sb_admin = get_supabase()
        perfil_res = (
            sb_admin.table("perfis_usuarios")
            .select("*")
            .eq("id", res_auth.user.id)
            .execute()
        )
        if not perfil_res.data:
            return False, "Perfil de usuário não encontrado. Entre em contato com o suporte."

        perfil = perfil_res.data[0]
        resultado = verificar_status_acesso(perfil)
        try:
            resultado["_refresh_token"] = res_auth.session.refresh_token
        except Exception:
            pass
        try:
            resultado["_access_token"] = res_auth.session.access_token
        except Exception:
            pass
        try:
            resultado["_conta_criada_em"] = str(res_auth.user.created_at or "")
        except Exception:
            pass
        return True, resultado
    except Exception as e:
        msg_erro = str(e).lower()
        if "email not confirmed" in msg_erro:
            return False, "Seu e-mail ainda não foi confirmado. Clique no link enviado para sua caixa de entrada."
        if "invalid login credentials" in msg_erro:
            return False, "E-mail ou senha incorretos."
        return False, f"Falha ao autenticar: {e}"


def reenviar_email_confirmacao(email: str) -> tuple[bool, str]:
    supabase = get_supabase()
    email_limpo = str(email or "").strip().lower()
    if not validar_formato_email(email_limpo):
        return False, "Informe um e-mail válido."
    try:
        supabase.auth.resend(
            {
                "type": "signup",
                "email": email_limpo,
                "options": {
                    "email_redirect_to": "https://mapa-leads-rj-torozin.streamlit.app/"
                },
            }
        )
        return True, "Novo e-mail de confirmação enviado! Verifique sua caixa de entrada e spam."
    except Exception:
        return False, "Não foi possível reenviar agora. Aguarde 1 minuto e tente novamente."


def solicitar_recuperacao_senha(email: str) -> tuple[bool, str]:
    supabase = get_supabase()
    email_limpo = str(email or "").strip().lower()

    if not validar_formato_email(email_limpo):
        return False, "Informe um endereço de e-mail válido."

    try:
        supabase.auth.reset_password_for_email(
            email_limpo,
            options={"redirect_to": "https://mapa-leads-rj-torozin.streamlit.app/"},
        )
        return (
            True,
            "Se este e-mail estiver cadastrado, enviamos um link de recuperação. "
            "Verifique sua caixa de entrada e spam.",
        )
    except Exception:
        return False, "Não foi possível enviar o e-mail agora. Aguarde alguns instantes e tente novamente."


def concluir_redefinicao_senha(
    codigo_ou_token: str, nova_senha: str, eh_pkce_code: bool = True
) -> tuple[bool, str]:
    if len(str(nova_senha or "")) < 6:
        return False, "A nova senha deve ter pelo menos 6 caracteres."

    supabase = get_supabase()
    try:
        if eh_pkce_code:
            res = supabase.auth.exchange_code_for_session({"auth_code": codigo_ou_token})
        else:
            res = supabase.auth.verify_otp(
                {"token_hash": codigo_ou_token, "type": "recovery"}
            )

        if not res.user:
            return False, "Link de recuperação inválido ou expirado. Solicite um novo."

        supabase.auth.update_user({"password": nova_senha})
        return True, "Senha redefinida com sucesso! Você já pode entrar com sua nova senha."
    except Exception:
        return False, "Link expirado ou já utilizado. Solicite uma nova recuperação de senha."


def _normalizar_texto(valor) -> str:
    import unicodedata

    texto = unicodedata.normalize("NFKD", str(valor or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).strip().lower()


def verificar_status_acesso(perfil: dict) -> dict:
    plano = _normalizar_texto(perfil.get("plano", "free_trial"))
    status_ass = _normalizar_texto(perfil.get("status_assinatura", "trial"))
    vitalicio = plano in ("vitalicio", "pro_vitalicio", "lifetime") or status_ass in (
        "vitalicio",
        "pro_vitalicio",
        "lifetime",
    )
    validade_str = perfil.get("validade_acesso")

    dias_restantes = 0
    acesso_liberado = False
    pode_exportar = False
    data_fim_fmt = "não informada"

    dt_val = None
    if validade_str:
        try:
            dt_val = datetime.fromisoformat(str(validade_str).replace("Z", "+00:00"))
            if dt_val.tzinfo is None:
                dt_val = dt_val.replace(tzinfo=timezone.utc)
            data_fim_fmt = dt_val.astimezone().strftime("%d/%m/%Y")
        except Exception:
            dt_val = None

    agora = datetime.now(timezone.utc)
    validade_vigente = dt_val is not None and dt_val > agora
    if validade_vigente:
        delta = dt_val - agora
        dias_restantes = max(1, delta.days + (1 if delta.seconds > 0 else 0))
        acesso_liberado = True

    # PRO ativo ou cancelado ainda dentro do período pago mantém os benefícios.
    if plano == "pro" and status_ass in ("active", "canceled_pending_end"):
        if validade_vigente or dt_val is None:
            acesso_liberado = True
            pode_exportar = True
            if dt_val is None:
                dias_restantes = 999

    # Acesso vitalicio: PRO permanente, sem data de fim e sem renovacao.
    if vitalicio:
        acesso_liberado = True
        pode_exportar = True
        dias_restantes = 9999
        data_fim_fmt = "sem vencimento"

    perfil_atualizado = dict(perfil)
    perfil_atualizado["vitalicio"] = vitalicio
    perfil_atualizado["plano_exibicao"] = "Plano Vitalício" if vitalicio else None
    perfil_atualizado["acesso_liberado"] = acesso_liberado
    perfil_atualizado["pode_exportar"] = pode_exportar
    perfil_atualizado["dias_restantes"] = dias_restantes
    perfil_atualizado["data_fim_fmt"] = data_fim_fmt
    return perfil_atualizado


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
):
    supabase = get_supabase()
    payload = {
        "user_id": user_id,
        "cnpj": str(cnpj).strip(),
        "nome_empresa": str(nome_empresa).strip(),
        "status_contato": str(status_contato).strip(),
        "data_retorno": data_retorno,
        "observacao": str(observacao or "").strip(),
        "atualizado_em": datetime.now(timezone.utc).isoformat(),
    }
    supabase.table("tarefas_leads").upsert(
        payload, on_conflict="user_id,cnpj"
    ).execute()


def remover_tarefa_usuario(user_id: str, cnpj: str):
    supabase = get_supabase()
    (
        supabase.table("tarefas_leads")
        .delete()
        .eq("user_id", user_id)
        .eq("cnpj", str(cnpj).strip())
        .execute()
    )


# ==============================================================================
# PERSISTENCIA POR USUARIO: ALERTAS DE BUSCA E CNPJS EXCLUIDOS
# Tabelas criadas pelo SQL em supabase_tabelas.sql. Todas as funcoes tem
# fallback gracioso: se a tabela ainda nao existir (ou qualquer erro de
# rede/permissao), retornam None/False e o app segue usando a sessao.
# ==============================================================================

def listar_alertas_busca(user_id: str) -> list[dict] | None:
    """Retorna os alertas salvos do usuario, ou None se indisponivel."""
    try:
        supabase = get_supabase()
        res = (
            supabase.table("alertas_busca")
            .select("dados")
            .eq("user_id", user_id)
            .order("criado_em", desc=False)
            .execute()
        )
        alertas = []
        for linha in res.data or []:
            dados = linha.get("dados")
            if isinstance(dados, dict) and dados.get("cidade"):
                alertas.append(dados)
        return alertas
    except Exception:
        return None


def salvar_alerta_busca(user_id: str, alerta: dict) -> bool:
    """Grava um alerta. Retorna False se a persistencia estiver indisponivel."""
    try:
        supabase = get_supabase()
        supabase.table("alertas_busca").insert(
            {"user_id": user_id, "dados": dict(alerta)}
        ).execute()
        return True
    except Exception:
        return False


def remover_alerta_busca(user_id: str, alerta: dict) -> bool:
    """Remove o alerta identico ao informado. False se indisponivel."""
    try:
        supabase = get_supabase()
        (
            supabase.table("alertas_busca")
            .delete()
            .eq("user_id", user_id)
            .eq("dados", dict(alerta))
            .execute()
        )
        return True
    except Exception:
        return False


def listar_cnpjs_excluidos(user_id: str) -> list[str] | None:
    """Retorna os CNPJs excluidos do usuario, ou None se indisponivel."""
    try:
        supabase = get_supabase()
        res = (
            supabase.table("cnpjs_excluidos")
            .select("dados")
            .eq("user_id", user_id)
            .order("criado_em", desc=False)
            .execute()
        )
        cnpjs = []
        for linha in res.data or []:
            dados = linha.get("dados") or {}
            cnpj = limpar_numeros(dados.get("cnpj", "")) if isinstance(dados, dict) else ""
            if len(cnpj) == 14:
                cnpjs.append(cnpj)
        return sorted(set(cnpjs))
    except Exception:
        return None


def salvar_cnpjs_excluidos(user_id: str, cnpjs: list[str]) -> bool:
    """Substitui o conjunto de CNPJs excluidos do usuario pelo informado."""
    try:
        supabase = get_supabase()
        supabase.table("cnpjs_excluidos").delete().eq("user_id", user_id).execute()
        unicos = sorted({limpar_numeros(c) for c in cnpjs if len(limpar_numeros(c)) == 14})
        for inicio in range(0, len(unicos), 500):
            lote = [
                {"user_id": user_id, "dados": {"cnpj": cnpj}}
                for cnpj in unicos[inicio:inicio + 500]
            ]
            if lote:
                supabase.table("cnpjs_excluidos").insert(lote).execute()
        return True
    except Exception:
        return False


def limpar_cnpjs_excluidos(user_id: str) -> bool:
    """Apaga todos os CNPJs excluidos do usuario."""
    return salvar_cnpjs_excluidos(user_id, [])


# ==============================================================================
# PERSISTENCIA POR USUARIO: MENSAGEM PADRAO DO WHATSAPP
# Tabela config_wpp (SQL em supabase_tabelas.sql): uma linha por usuario,
# dados = {"habilitado": bool, "template": str}. Peso desprezivel: o texto
# tem poucas centenas de caracteres (menos de 1 KB por usuario), uma unica
# leitura no login e uma unica gravacao ao clicar em Aplicar. Nao toca no
# parquet nem nas consultas DuckDB.
# Fallback gracioso igual ao dos alertas: tabela ausente ou erro retorna
# None/False e o app segue com a mensagem apenas na sessao.
# ==============================================================================

def obter_config_wpp(user_id: str) -> dict | None:
    """Retorna {"habilitado": bool, "template": str} salvo, ou None."""
    try:
        supabase = get_supabase()
        res = (
            supabase.table("config_wpp")
            .select("dados")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        for linha in res.data or []:
            dados = linha.get("dados")
            if isinstance(dados, dict) and isinstance(dados.get("template"), str):
                return {
                    "habilitado": bool(dados.get("habilitado", True)),
                    "template": dados["template"],
                }
        return None
    except Exception as _e:
        print(f"[config_wpp] obter falhou: {_e}")
        return None


def salvar_config_wpp(user_id: str, config: dict) -> bool:
    """Grava (upsert por user_id) a mensagem padrao. False se indisponivel."""
    dados = {
        "habilitado": bool((config or {}).get("habilitado", True)),
        "template": str((config or {}).get("template", "")).strip(),
    }
    if not dados["template"]:
        return False
    try:
        supabase = get_supabase()
        supabase.table("config_wpp").upsert(
            {"user_id": user_id, "dados": dados},
            on_conflict="user_id",
        ).execute()
        return True
    except Exception as _e:
        print(f"[config_wpp] salvar upsert falhou: {_e}")
    # Fallback para ambientes sem upsert por conflito: apaga e insere.
    try:
        supabase = get_supabase()
        supabase.table("config_wpp").delete().eq("user_id", user_id).execute()
        supabase.table("config_wpp").insert(
            {"user_id": user_id, "dados": dados}
        ).execute()
        return True
    except Exception:
        return False


def restaurar_sessao(refresh_token: str):
    """Renova a sessao pelo refresh token do cookie (7 dias)."""
    if not refresh_token:
        return False, "sem token"
    try:
        supabase = get_supabase()
        res = supabase.auth.refresh_session(refresh_token)
        if not res.user:
            return False, "sessao invalida"
        perfil_res = get_supabase().table("perfis_usuarios").select("*").eq("id", res.user.id).execute()
        if not perfil_res.data:
            return False, "perfil nao encontrado"
        resultado = verificar_status_acesso(perfil_res.data[0])
        try:
            resultado["_refresh_token"] = res.session.refresh_token
        except Exception:
            pass
        return True, resultado
    except Exception as e:
        return False, str(e)


# ==============================================================================
# SESSAO UNICA E REGISTRO DE ACESSOS
# ==============================================================================
# Cada conta tem uma unica sessao ativa: um novo login (senha ou cookie)
# grava um token novo em perfis_usuarios.sessao_token e a sessao anterior,
# ao conferir o token no banco, e encerrada. Cada login tambem grava uma
# linha em acessos_usuario (IP, User-Agent, tipo e horario) para seguranca.
# Depende do SQL em supabase_tabelas.sql (colunas sessao_token e
# sessao_atualizada_em em perfis_usuarios e tabela acessos_usuario).
# Enquanto o SQL nao roda, as funcoes falham em silencio e o login segue
# normal, sem sessao unica (o app trata token None como "indisponivel").

def registrar_acesso(user_id: str, email: str, ip: str, user_agent: str, tipo: str) -> bool:
    """Grava uma linha em acessos_usuario (IP, User-Agent, tipo e horario).

    Nao toca no sessao_token: serve para eventos pontuais, como o momento
    em que o usuario gera a cobranca do pagamento. Nunca levanta excecao:
    retorna True se gravou e False se falhou (tabela ausente, rede etc.).
    """
    try:
        supabase = get_supabase()
        supabase.table("acessos_usuario").insert(
            {
                "user_id": user_id,
                "email": str(email or "").strip().lower(),
                "ip": str(ip or "desconhecido"),
                "user_agent": str(user_agent or ""),
                "tipo": tipo,
            }
        ).execute()
        return True
    except Exception as _e:
        print(f"[acessos] registrar acesso falhou: {_e}")
        return False


def registrar_sessao_unica(user_id: str, email: str, ip: str, user_agent: str, tipo: str) -> str | None:
    """Torna esta a sessao ativa da conta e registra o acesso.

    Retorna o token gerado, ou None se nao foi possivel gravar o token
    (nesse caso o login continua, apenas sem controle de sessao unica).
    Falha ao gravar o registro de acesso nao impede o retorno do token.
    """
    token = str(uuid.uuid4())
    try:
        supabase = get_supabase()
        supabase.table("perfis_usuarios").update(
            {
                "sessao_token": token,
                "sessao_atualizada_em": datetime.now(timezone.utc).isoformat(),
            }
        ).eq("id", user_id).execute()
    except Exception as _e:
        print(f"[sessao_unica] registrar token falhou: {_e}")
        return None
    registrar_acesso(user_id, email, ip, user_agent, tipo)
    return token


def obter_sessao_token(user_id: str) -> tuple[bool, str | None]:
    """Le o token da sessao ativa no banco.

    Retorna (True, token) quando a consulta funciona (token pode ser None
    se ninguem esta logado) e (False, None) quando a consulta falha, para
    o app nao derrubar o usuario por indisponibilidade do banco.
    """
    try:
        supabase = get_supabase()
        res = (
            supabase.table("perfis_usuarios")
            .select("sessao_token")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        if not res.data:
            return False, None
        return True, res.data[0].get("sessao_token")
    except Exception as _e:
        print(f"[sessao_unica] obter token falhou: {_e}")
        return False, None


def limpar_sessao_unica(user_id: str) -> bool:
    """Limpa o token da sessao ativa (logout manual). True se gravou."""
    try:
        supabase = get_supabase()
        supabase.table("perfis_usuarios").update(
            {
                "sessao_token": None,
                "sessao_atualizada_em": datetime.now(timezone.utc).isoformat(),
            }
        ).eq("id", user_id).execute()
        return True
    except Exception as _e:
        print(f"[sessao_unica] limpar token falhou: {_e}")
        return False


# ==============================================================================
# 2FA POR E-MAIL E APARELHOS CONFIÁVEIS (2026-12-19)
# ==============================================================================
# Complementa a sessão única contra o compartilhamento de conta:
# - O navegador guarda um cookie próprio de aparelho (token aleatório);
#   no banco (dispositivos_confiaveis) fica só o hash desse token.
# - Login por senha em aparelho reconhecido e dentro da janela de confiança
#   de 24h entra sem código. Aparelho novo, janela vencida ou aparelho que
#   perdeu a sessão para outro (anti-revezamento) pede código de 6 dígitos
#   enviado ao e-mail do titular pela Edge Function codigo-2fa.
# - Conta nova (criada há menos de 24h) cadastra o primeiro aparelho sem
#   código, porque acabou de confirmar o e-mail. Conta existente sem
#   aparelho cadastrado pede código já no primeiro login após a ativação.
# - Como na sessão única, falha de banco/função não bloqueia o login:
#   as funções retornam "sem código" quando a infraestrutura falha.

import hashlib
import json
import urllib.request


def _hash_dispositivo(token: str) -> str:
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def _parse_iso(valor) -> datetime | None:
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except Exception:
        return None


def avaliar_dispositivo(
    user_id: str, token_dispositivo: str | None, conta_criada_em: str = ""
) -> tuple[bool, bool]:
    """Decide se o login por senha precisa de código 2FA.

    Retorna (precisa_codigo, primeiro_aparelho):
    - primeiro_aparelho True quando é o cadastro do primeiro aparelho de
      uma conta nova (sem código; o app registra o aparelho em seguida).
    - Em qualquer falha de consulta, retorna (False, False): o login segue
      sem código, como acontece com a sessão única indisponível.
    """
    try:
        supabase = get_supabase()
        res = (
            supabase.table("dispositivos_confiaveis")
            .select("*")
            .eq("user_id", user_id)
            .execute()
        )
        linhas = res.data or []
    except Exception as _e:
        print(f"[2fa] avaliar dispositivo falhou: {_e}")
        return False, False

    token_hash = _hash_dispositivo(token_dispositivo) if token_dispositivo else None
    agora = datetime.now(timezone.utc)
    for linha in linhas:
        if token_hash and linha.get("token_hash") == token_hash:
            confianca_ate = _parse_iso(linha.get("confianca_ate"))
            vencida = confianca_ate is None or agora > confianca_ate
            precisa = bool(linha.get("exige_codigo")) or vencida
            return precisa, False

    if not linhas:
        criada = _parse_iso(conta_criada_em)
        if criada is not None and (agora - criada) < timedelta(hours=24):
            return False, True
        return True, False

    return True, False


def registrar_dispositivo(user_id: str, token_dispositivo: str, user_agent: str) -> bool:
    """Cadastra/renova o aparelho como confiável por 24h, sem exigir código."""
    if not token_dispositivo:
        return False
    agora = datetime.now(timezone.utc)
    try:
        supabase = get_supabase()
        supabase.table("dispositivos_confiaveis").upsert(
            {
                "user_id": user_id,
                "token_hash": _hash_dispositivo(token_dispositivo),
                "user_agent": str(user_agent or ""),
                "confianca_ate": (agora + timedelta(hours=24)).isoformat(),
                "exige_codigo": False,
                "atualizado_em": agora.isoformat(),
            },
            on_conflict="user_id,token_hash",
        ).execute()
        return True
    except Exception as _e:
        print(f"[2fa] registrar dispositivo falhou: {_e}")
        return False


def marcar_outros_dispositivos_exigem_codigo(user_id: str, token_dispositivo: str | None) -> bool:
    """Anti-revezamento: quando este aparelho assume a sessão, os demais
    aparelhos da conta voltam a exigir código no próximo login por senha."""
    if not token_dispositivo:
        return False
    try:
        supabase = get_supabase()
        supabase.table("dispositivos_confiaveis").update(
            {
                "exige_codigo": True,
                "atualizado_em": datetime.now(timezone.utc).isoformat(),
            }
        ).eq("user_id", user_id).neq(
            "token_hash", _hash_dispositivo(token_dispositivo)
        ).execute()
        return True
    except Exception as _e:
        print(f"[2fa] marcar outros dispositivos falhou: {_e}")
        return False


def _chamar_funcao_2fa(access_token: str, corpo: dict) -> tuple[bool, dict]:
    """Chama a Edge Function codigo-2fa com o JWT do próprio usuário."""
    url = str(st.secrets["SUPABASE_URL"]).rstrip("/") + "/functions/v1/codigo-2fa"
    dados = json.dumps(corpo).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=dados,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}",
            "apikey": str(st.secrets["SUPABASE_KEY"]),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return True, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return False, json.loads(e.read().decode("utf-8") or "{}")
        except Exception:
            return False, {"erro": f"HTTP {e.code}"}
    except Exception as e:
        return False, {"erro": str(e)}


def solicitar_codigo_2fa(access_token: str) -> tuple[bool, str]:
    """Pede o envio do código ao e-mail do titular. (ok, mensagem)."""
    if not access_token:
        return False, "Sessão inválida para enviar o código."
    ok, resp = _chamar_funcao_2fa(access_token, {"acao": "solicitar"})
    if ok and resp.get("ok"):
        return True, "Código enviado para o seu e-mail."
    return False, str(resp.get("erro") or "Não foi possível enviar o código.")


def verificar_codigo_2fa(access_token: str, codigo: str) -> tuple[bool, str]:
    """Confere o código digitado. (ok, mensagem)."""
    if not access_token:
        return False, "Sessão inválida para conferir o código."
    ok, resp = _chamar_funcao_2fa(
        access_token, {"acao": "verificar", "codigo": str(codigo or "").strip()}
    )
    if ok and resp.get("ok"):
        return True, "Código confirmado."
    return False, str(resp.get("erro") or "Código incorreto.")
