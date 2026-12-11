if not df_previa.empty:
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
        for _, c_row in df_contatos.iterrows():
            st_curto = nomes_curtos_status.get(c_row["status"], c_row["status"])
            mapa_status[c_row["cnpj"]] = st_curto
            # Mostra apenas DD/MM/AA na tabela para economizar largura
            dt_bruta = str(c_row["data_contato"]).split(" ")[0]
            mapa_data[c_row["cnpj"]] = dt_bruta[:6] + dt_bruta[8:10] if len(dt_bruta) == 10 else dt_bruta
            ret_bruta = str(c_row["data_retorno"]).strip()
            mapa_retorno[c_row["cnpj"]] = ret_bruta[:6] + ret_bruta[8:10] if len(ret_bruta) == 10 else "-"
            mapa_obs[c_row["cnpj"]] = c_row["observacao"]

        # Coloca Status e Data de forma compacta logo após Empresa e Telefone
        df_previa.insert(2, "Status", df_previa["CNPJ"].map(mapa_status).fillna("Pendente"))
        df_previa.insert(3, "Contato", df_previa["CNPJ"].map(mapa_data).fillna("-"))
        df_previa.insert(4, "Retorno", df_previa["CNPJ"].map(mapa_retorno).fillna("-"))
        df_previa.insert(5, "Obs.", df_previa["CNPJ"].map(mapa_obs).fillna(""))
        # Move CNPJ para depois do Endereço para priorizar leitura comercial na tela
        col_cnpj = df_previa.pop("CNPJ")
        df_previa.insert(7, "CNPJ", col_cnpj)

    col_tabela, col_atendimento = st.columns([1.45, 1])

    with col_tabela:
        st.subheader(f"Leads ({total_tabela:,})".replace(",", "."))
        st.caption("Selecione a caixa à esquerda de uma linha para abrir o atendimento ao lado.")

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
                "Status": st.column_config.TextColumn("Status", width="small"),
                "Contato": st.column_config.TextColumn("Contato", width="small"),
                "Retorno": st.column_config.TextColumn("Retorno", width="small"),
                "Obs.": st.column_config.TextColumn("Obs.", width="small"),
                "Sócio-Administrador": st.column_config.TextColumn("Sócio", width="medium"),
                "Telefone": st.column_config.TextColumn("Telefone", width="small"),
                "Endereço Completo": st.column_config.TextColumn("Endereço", width="large"),
            }
        )
