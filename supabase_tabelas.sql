-- Torozin: tabelas de persistencia por usuario
-- Rode este arquivo no painel do Supabase, em SQL Editor, uma unica vez.
-- Sem estas tabelas o app continua funcionando, mas alertas de busca e
-- CNPJs excluidos ficam apenas na sessao do navegador.

create extension if not exists pgcrypto;

-- Alertas de busca salvos pelo usuario.
-- dados: {"cidade": "...", "bairro": "...", "termo": "...", "atividade": "..."}
create table if not exists public.alertas_busca (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    dados jsonb not null,
    criado_em timestamptz not null default now()
);

create index if not exists idx_alertas_busca_user
    on public.alertas_busca (user_id, criado_em);

-- CNPJs da carteira do usuario que devem sair das buscas.
-- Uma linha por CNPJ. dados: {"cnpj": "00000000000000"}
create table if not exists public.cnpjs_excluidos (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    dados jsonb not null,
    criado_em timestamptz not null default now()
);

create index if not exists idx_cnpjs_excluidos_user
    on public.cnpjs_excluidos (user_id, criado_em);

create unique index if not exists uq_cnpjs_excluidos_user_cnpj
    on public.cnpjs_excluidos (user_id, (dados ->> 'cnpj'));

-- Seguranca por linha: cada usuario so enxerga e altera os proprios dados.
alter table public.alertas_busca enable row level security;
alter table public.cnpjs_excluidos enable row level security;

drop policy if exists "alertas_busca: dono le" on public.alertas_busca;
create policy "alertas_busca: dono le"
    on public.alertas_busca for select
    using (auth.uid() = user_id);

drop policy if exists "alertas_busca: dono grava" on public.alertas_busca;
create policy "alertas_busca: dono grava"
    on public.alertas_busca for insert
    with check (auth.uid() = user_id);

drop policy if exists "alertas_busca: dono apaga" on public.alertas_busca;
create policy "alertas_busca: dono apaga"
    on public.alertas_busca for delete
    using (auth.uid() = user_id);

drop policy if exists "cnpjs_excluidos: dono le" on public.cnpjs_excluidos;
create policy "cnpjs_excluidos: dono le"
    on public.cnpjs_excluidos for select
    using (auth.uid() = user_id);

drop policy if exists "cnpjs_excluidos: dono grava" on public.cnpjs_excluidos;
create policy "cnpjs_excluidos: dono grava"
    on public.cnpjs_excluidos for insert
    with check (auth.uid() = user_id);

drop policy if exists "cnpjs_excluidos: dono apaga" on public.cnpjs_excluidos;
create policy "cnpjs_excluidos: dono apaga"
    on public.cnpjs_excluidos for delete
    using (auth.uid() = user_id);

-- Mensagem padrao do WhatsApp por usuario (aba Mensagem do app).
-- Uma linha por usuario. dados: {"habilitado": true, "template": "..."}
-- Peso: texto de poucas centenas de caracteres, menos de 1 KB por usuario.
create table if not exists public.config_wpp (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null unique references auth.users (id) on delete cascade,
    dados jsonb not null,
    atualizado_em timestamptz not null default now()
);

alter table public.config_wpp enable row level security;

drop policy if exists "config_wpp: dono le" on public.config_wpp;
create policy "config_wpp: dono le"
    on public.config_wpp for select
    using (auth.uid() = user_id);

drop policy if exists "config_wpp: dono grava" on public.config_wpp;
create policy "config_wpp: dono grava"
    on public.config_wpp for insert
    with check (auth.uid() = user_id);

drop policy if exists "config_wpp: dono atualiza" on public.config_wpp;
create policy "config_wpp: dono atualiza"
    on public.config_wpp for update
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

drop policy if exists "config_wpp: dono apaga" on public.config_wpp;
create policy "config_wpp: dono apaga"
    on public.config_wpp for delete
    using (auth.uid() = user_id);

-- Semente: mensagem atrativa para prospectar contadores na conta do Erick
-- (primeiro cliente, login padrao da plataforma). So grava se ainda nao
-- houver mensagem salva para ele; nao sobrescreve edicoes futuras.
insert into public.config_wpp (user_id, dados)
select p.id,
       '{"habilitado": true, "template": "Olá {socio}, tudo bem? Toda semana abrem empresas novas em {bairro} e a maioria ainda não escolheu um contador. Quem chega primeiro, fecha o contrato. No Torozin você encontra essas empresas por bairro, com CNPJ, telefone e WhatsApp prontos para abordar, numa base com mais de 1 milhão de empresas do RJ. Dá para montar sua lista em minutos e falar direto com o dono, com mensagem personalizável para o seu escritório. Quer testar grátis por 7 dias, sem cartão? Depois continua a partir de R$ 29,90 por mês. Posso montar agora uma amostra de empresas novas em {bairro} para você ver?"}'::jsonb
  from public.perfis_usuarios p
 where lower(p.email) = 'derladie@gmail.com'
on conflict (user_id) do nothing;

-- Cadastro curto: CPF/CNPJ e WhatsApp sao opcionais no teste gratis e
-- completados antes da assinatura. Rode uma vez para o perfil gravar NULL
-- nesses campos enquanto estiverem pendentes (o app tem fallback sem isto).
alter table public.perfis_usuarios alter column cpf_cnpj drop not null;
alter table public.perfis_usuarios alter column whatsapp drop not null;

-- Jornada de e-mails (rotina diaria aprovada em 2026-12-18).
-- Controle de envios das 5 pecas: boas-vindas, funcionalidades, vencimento,
-- cliente-pro e winback. Quem le e grava aqui e a Edge Function
-- "jornada-emails", com a chave service_role; nenhum usuario acessa direto.
create table if not exists public.emails_jornada (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    email text not null,
    peca text not null,
    enviado_em timestamptz not null default now(),
    unique (user_id, peca)
);

create index if not exists idx_emails_jornada_user
    on public.emails_jornada (user_id, peca);

-- RLS ligado e sem politicas publicas de proposito: so a service_role
-- (Edge Function) toca nesta tabela.
alter table public.emails_jornada enable row level security;

-- Sessao unica e registro de acessos (2026-12-18).
-- Cada conta tem uma unica sessao ativa: no login (senha ou cookie) o app
-- grava um token novo em sessao_token; a sessao anterior confere o token
-- no banco (no maximo 1 vez a cada 60 segundos) e e encerrada se divergir.
-- Rode uma unica vez. Enquanto nao rodar, o app segue sem sessao unica
-- (as gravacoes falham em silencio e o login nao e bloqueado).
alter table public.perfis_usuarios
    add column if not exists sessao_token text;
alter table public.perfis_usuarios
    add column if not exists sessao_atualizada_em timestamptz;

-- Registro de acessos: uma linha por login bem sucedido, com IP,
-- User-Agent, tipo (login_senha ou cookie) e horario. Serve para
-- seguranca e para identificar compartilhamento de conta.
create table if not exists public.acessos_usuario (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    email text,
    ip text,
    user_agent text,
    tipo text not null,
    criado_em timestamptz not null default now()
);

create index if not exists idx_acessos_usuario_user
    on public.acessos_usuario (user_id, criado_em);

-- RLS ligado e sem politicas publicas de proposito: quem le e grava aqui
-- e o backend do app (chave dos Secrets), nenhum usuario acessa direto.
alter table public.acessos_usuario enable row level security;

grant select, insert on public.acessos_usuario to service_role;

-- 2FA por e-mail (2026-12-19).
-- Codigos de verificacao: uma linha por usuario, codigo guardado como hash
-- SHA-256 (nunca texto puro), validade de 10 minutos, maximo de 5 tentativas
-- e intervalo minimo de 60 segundos entre envios. Quem le e grava e a Edge
-- Function codigo-2fa (service_role).
create table if not exists public.codigos_2fa (
    user_id uuid primary key references auth.users (id) on delete cascade,
    email text,
    codigo_hash text not null,
    expira_em timestamptz not null,
    tentativas int not null default 0,
    criado_em timestamptz not null default now()
);

alter table public.codigos_2fa enable row level security;

grant select, insert, update, delete on public.codigos_2fa to service_role;

-- Aparelhos confiaveis: um registro por aparelho/navegador reconhecido da
-- conta. O cookie do navegador guarda o token do aparelho; aqui fica so o
-- hash. confianca_ate marca o fim da janela de 24h sem codigo. exige_codigo
-- volta a true quando outro aparelho assume a sessao (anti-revezamento) ou
-- quando a janela vence. Quem le e grava e o backend do app.
create table if not exists public.dispositivos_confiaveis (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    token_hash text not null,
    user_agent text,
    confianca_ate timestamptz not null,
    exige_codigo boolean not null default false,
    criado_em timestamptz not null default now(),
    atualizado_em timestamptz not null default now(),
    unique (user_id, token_hash)
);

create index if not exists idx_dispositivos_user
    on public.dispositivos_confiaveis (user_id);

alter table public.dispositivos_confiaveis enable row level security;

grant select, insert, update, delete on public.dispositivos_confiaveis to service_role;
