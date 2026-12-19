# PG Flow — Prince' Gutt

Painel interno mobile-first para operação artística, comercial, áudio, digital e financeira.

## Rodar localmente
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export PGFLOW_USER=prince
export PGFLOW_PASSWORD_HASH="$(python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('troque-esta-senha'))")"
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python app.py
```
Abra http://127.0.0.1:8000. Use senha forte e exclusiva.

## Deploy
`render.yaml` descreve um serviço web Render com disco persistente para SQLite e health check em `/health`. Para publicar, conecte este repositório/branch ao Render como Blueprint e informe `PGFLOW_PASSWORD_HASH` no painel. O Render gera `SECRET_KEY` automaticamente.

**Importante:** não há credenciais de hospedagem conectadas nesta sessão; o manifesto prepara o deploy, mas não cria nem valida um endereço público. Não considere produção até testar health check público e login.

## Segurança e integrações
- Login por sessão Flask; configure `SECRET_KEY` e `PGFLOW_PASSWORD_HASH` apenas como variáveis de ambiente.
- Nunca armazene tokens no navegador, no código ou no Git.
- Meta/Instagram Graph API, WhatsApp Cloud API e OpenAI exigem credenciais, permissões, OAuth/webhooks e configuração no servidor.
- O painel oferece CRUD para leads, histórico de interações, tarefas, eventos, pesquisas, transações e metas. Publicação e envio automático de mensagens não estão ativos sem APIs aprovadas.
- SQLite usa disco persistente no manifesto Render. Para múltiplas instâncias/escala, migrar para PostgreSQL.

## Rotinas iniciais
Tarefas diárias para os três horários de Reels, prospecção, follow-up e produção. Às segundas, tarefa de lançamento musical. Clínica Perfeita / Curitiba é carregada como lead aguardando resposta; confira histórico antes de nova abordagem.
