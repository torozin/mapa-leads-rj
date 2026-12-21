import urllib.request
import urllib.error
import json
from datetime import datetime, timezone, timedelta
import streamlit as st
from auth_db import get_supabase

VALOR_CHEIO_PRO = 59.90
VALOR_PROMO_PRO = 29.90
VALOR_PRO_POS_PROMO = 39.90
PROMO_ATE = datetime(2026, 12, 31).date()  # ultimo dia da promocao de lancamento


def valor_mensal_pro() -> float:
    """Preco para NOVAS assinaturas: R$ 29,90 ate 31/12/2026 e R$ 39,90
    a partir de 01/01/2027 (data de Brasilia). Quem assina na promocao
    trava o preco por 12 meses: a assinatura nasce no Asaas com o valor
    do dia e a plataforma nunca altera assinaturas existentes."""
    try:
        from zoneinfo import ZoneInfo

        hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    except Exception:
        hoje = datetime.now().date()
    return VALOR_PROMO_PRO if hoje <= PROMO_ATE else VALOR_PRO_POS_PROMO


def promo_vigente() -> bool:
    return valor_mensal_pro() == VALOR_PROMO_PRO


VALOR_MENSAL_PRO = valor_mensal_pro()
PERCENTUAL_DESCONTO = round(((VALOR_CHEIO_PRO - VALOR_MENSAL_PRO) / VALOR_CHEIO_PRO) * 100)


def _asaas_request(endpoint: str, method: str = "GET", payload: dict | None = None) -> tuple[bool, dict]:
    api_key = st.secrets.get("ASAAS_API_KEY", "")
    ambiente = st.secrets.get("ASAAS_ENV", "sandbox")  # "sandbox" ou "production"
    base_url = (
        "https://api.asaas.com/v3"
        if ambiente == "production"
        else "https://sandbox.asaas.com/api/v3"
    )

    if not api_key:
        return False, {
            "error": "Gateway de pagamento em configuração (chave ASAAS_API_KEY ainda não cadastrada nos Secrets)."
        }

    url = f"{base_url}{endpoint}"
    headers = {
        "Content-Type": "application/json",
        "access_token": api_key,
        "User-Agent": "TorozinSaaS/1.0",
    }
    data_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            corpo = resp.read().decode("utf-8")
            return True, json.loads(corpo) if corpo else {}
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", errors="ignore")
        return False, {"error": f"Erro no gateway ({e.code}): {detalhe}"}
    except Exception as e:
        return False, {"error": f"Falha de comunicação com o gateway: {e}"}


def _nao_encontrado(res: dict) -> bool:
    return "404" in str(res.get("error", ""))


def _limpar_ids_gateway(perfil: dict) -> None:
    """Apaga IDs gravados de outro ambiente (ex.: sandbox) do perfil."""
    perfil["id_cliente_gateway"] = None
    perfil["id_assinatura_gateway"] = None
    try:
        supabase = get_supabase()
        supabase.table("perfis_usuarios").update(
            {"id_cliente_gateway": None, "id_assinatura_gateway": None}
        ).eq("id", perfil["id"]).execute()
    except Exception:
        pass


def garantir_cliente_gateway(perfil: dict) -> tuple[bool, str]:
    if perfil.get("id_cliente_gateway"):
        ok, res = _asaas_request(f"/customers/{perfil['id_cliente_gateway']}", method="GET")
        if ok:
            return True, perfil["id_cliente_gateway"]
        if _nao_encontrado(res):
            # ID criado em outro ambiente (sandbox): limpa e recria abaixo.
            _limpar_ids_gateway(perfil)
        else:
            return False, res.get("error", "Não foi possível validar o cliente no gateway.")

    cpf_cnpj = "".join(c for c in str(perfil.get("cpf_cnpj") or "") if c.isdigit())
    whatsapp = "".join(c for c in str(perfil.get("whatsapp") or "") if c.isdigit())
    if len(cpf_cnpj) not in (11, 14) or len(whatsapp) < 10:
        return False, "Complete nome, CPF/CNPJ e WhatsApp na aba Plano antes de assinar."

    payload = {
        "name": perfil.get("nome") or perfil.get("email"),
        "cpfCnpj": cpf_cnpj,
        "email": perfil["email"],
        "mobilePhone": whatsapp,
        "externalReference": perfil["id"],
        "notificationDisabled": False,
    }
    ok, res = _asaas_request("/customers", method="POST", payload=payload)
    if not ok or "id" not in res:
        return False, res.get("error", "Não foi possível registrar o cliente no gateway.")

    customer_id = res["id"]
    supabase = get_supabase()
    supabase.table("perfis_usuarios").update(
        {"id_cliente_gateway": customer_id}
    ).eq("id", perfil["id"]).execute()

    return True, customer_id


def iniciar_assinatura_pro(perfil: dict, modalidade: str) -> tuple[bool, dict]:
    """
    modalidade: 'CREDIT_CARD', 'PIX' ou 'DEBIT_ACCOUNT' (DCC)
    Gera assinatura recorrente mensal no valor promocional (R$ 29,90) e devolve link de pagamento hospedado.
    """
    ok_cli, customer_id_ou_erro = garantir_cliente_gateway(perfil)
    if not ok_cli:
        return False, {"error": customer_id_ou_erro}

    # Se existir assinatura anterior ainda não ativa, cancela antes de gerar a nova
    if perfil.get("id_assinatura_gateway") and perfil.get("status_assinatura") != "active":
        _asaas_request(f"/subscriptions/{perfil['id_assinatura_gateway']}", method="DELETE")

    hoje_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    descricoes = {
        "CREDIT_CARD": "Torozin PRO - Assinatura Mensal Promocional (Cartão de Crédito)",
        "PIX": "Torozin PRO - Assinatura Mensal Promocional (Pix)",
        "DEBIT_ACCOUNT": "Torozin PRO - Assinatura Mensal Promocional (Débito em Conta - DCC)",
    }

    payload_sub = {
        "customer": customer_id_ou_erro,
        "billingType": modalidade,
        "value": valor_mensal_pro(),
        "nextDueDate": hoje_str,
        "cycle": "MONTHLY",
        "description": descricoes.get(modalidade, "Torozin PRO - Assinatura Mensal"),
        "externalReference": perfil["id"],
    }

    ok_sub, res_sub = _asaas_request("/subscriptions", method="POST", payload=payload_sub)
    if not ok_sub or "id" not in res_sub:
        return False, {"error": res_sub.get("error", "Falha ao criar assinatura no gateway.")}

    sub_id = res_sub["id"]

    # Busca a primeira cobrança gerada para capturar a URL de pagamento (invoiceUrl)
    ok_pay, res_pay = _asaas_request(f"/subscriptions/{sub_id}/payments", method="GET")
    cobranca = (res_pay.get("data") or [{}])[0] if ok_pay else {}

    supabase = get_supabase()
    supabase.table("perfis_usuarios").update(
        {
            "id_assinatura_gateway": sub_id,
            "forma_pagamento": modalidade,
        }
    ).eq("id", perfil["id"]).execute()

    return True, {
        "subscription_id": sub_id,
        "payment_id": cobranca.get("id"),
        "invoice_url": cobranca.get("invoiceUrl"),
        "status": cobranca.get("status"),
    }


def sincronizar_status_assinatura_asaas(perfil: dict) -> tuple[bool, str]:
    """
    Consulta diretamente o Asaas pela assinatura (ou cliente) do usuário.
    Se houver cobrança CONFIRMED ou RECEIVED ainda não contabilizada, ativa o Plano PRO (+30 dias).
    """
    sub_id = perfil.get("id_assinatura_gateway")
    cli_id = perfil.get("id_cliente_gateway")

    if sub_id:
        ok, res = _asaas_request(f"/subscriptions/{sub_id}/payments", method="GET")
        if not ok and _nao_encontrado(res):
            # Assinatura de outro ambiente (sandbox): trata como sem assinatura.
            _limpar_ids_gateway(perfil)
            return False, "Nenhuma assinatura gerada nesta conta ainda."
    elif cli_id:
        ok, res = _asaas_request(f"/payments?customer={cli_id}", method="GET")
        if not ok and _nao_encontrado(res):
            _limpar_ids_gateway(perfil)
            return False, "Nenhuma assinatura gerada nesta conta ainda."
    else:
        return False, "Nenhuma assinatura gerada nesta conta ainda."

    if not ok:
        return False, res.get("error", "Falha ao consultar pagamentos no Asaas.")

    pagamentos = res.get("data") or []
    pagos = [p for p in pagamentos if p.get("status") in ("CONFIRMED", "RECEIVED")]
    if not pagos:
        st_atual = pagamentos[0].get("status", "PENDING") if pagamentos else "SEM_COBRANCA"
        return False, f"O pagamento ainda consta como pendente no Asaas (Status: {st_atual})."

    # Pega o pagamento confirmado mais recente
    pag_ok = pagos[0]
    payment_id = pag_ok.get("id")
    valor_pago = float(pag_ok.get("value") or VALOR_MENSAL_PRO)
    forma_pag = pag_ok.get("billingType") or perfil.get("forma_pagamento") or "CREDIT_CARD"

    supabase = get_supabase()

    # Verifica se esse payment_id já foi registrado no histórico para não duplicar dias
    ja_existe = (
        supabase.table("pagamentos_historico")
        .select("id")
        .eq("id_pagamento_gateway", payment_id)
        .execute()
        .data
    )

    if not ja_existe:
        agora = datetime.now(timezone.utc)
        base_dt = agora
        if perfil.get("validade_acesso"):
            try:
                dt_atual = datetime.fromisoformat(str(perfil["validade_acesso"]).replace("Z", "+00:00"))
                if dt_atual > agora:
                    base_dt = dt_atual
            except ValueError:
                pass

        nova_validade = base_dt + timedelta(days=30)

        supabase.table("pagamentos_historico").insert(
            {
                "user_id": perfil["id"],
                "id_pagamento_gateway": payment_id,
                "id_assinatura_gateway": pag_ok.get("subscription") or sub_id,
                "forma_pagamento": forma_pag,
                "valor": valor_pago,
                "status": pag_ok.get("status"),
                "data_pagamento": agora.isoformat(),
                "inicio_ciclo": base_dt.isoformat(),
                "fim_ciclo": nova_validade.isoformat(),
            }
        ).execute()

        supabase.table("perfis_usuarios").update(
            {
                "plano": "pro",
                "status_assinatura": "active",
                "renovacao_automatica": True,
                "validade_acesso": nova_validade.isoformat(),
                "forma_pagamento": forma_pag,
            }
        ).eq("id", perfil["id"]).execute()

        return True, "Pagamento confirmado! Seu plano Torozin PRO foi ativado por 30 dias."

    return True, "Assinatura sincronizada e ativa!"


def cancelar_assinatura_mantendo_vigencia(perfil: dict) -> tuple[bool, str]:
    """
    Cancela a renovação futura no gateway, mas PRESERVA validade_acesso
    para que o cliente continue usando até o último dia do período já pago.
    """
    sub_id = perfil.get("id_assinatura_gateway")
    if sub_id:
        ok, res = _asaas_request(f"/subscriptions/{sub_id}", method="DELETE")
        if not ok and "404" not in str(res.get("error", "")):
            return False, res.get("error", "Não foi possível cancelar a assinatura no gateway agora.")

    agora_iso = datetime.now(timezone.utc).isoformat()
    supabase = get_supabase()
    supabase.table("perfis_usuarios").update(
        {
            "status_assinatura": "canceled_pending_end",
            "renovacao_automatica": False,
            "data_cancelamento": agora_iso,
        }
    ).eq("id", perfil["id"]).execute()

    dt_fim_fmt = ""
    if perfil.get("validade_acesso"):
        try:
            dt_val = datetime.fromisoformat(str(perfil["validade_acesso"]).replace("Z", "+00:00"))
            dt_fim_fmt = dt_val.strftime("%d/%m/%Y às %H:%M")
        except ValueError:
            dt_fim_fmt = str(perfil["validade_acesso"])[:10]

    return (
        True,
        f"Assinatura cancelada! Nenhuma nova cobrança será feita. "
        f"Como o ciclo atual já está pago, seu acesso PRO permanece ativo até **{dt_fim_fmt}**.",
    )


def listar_pagamentos_usuario(user_id: str) -> list[dict]:
    supabase = get_supabase()
    res = (
        supabase.table("pagamentos_historico")
        .select("*")
        .eq("user_id", user_id)
        .order("data_pagamento", desc=True)
        .execute()
    )
    return res.data or []
