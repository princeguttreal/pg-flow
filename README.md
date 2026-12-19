# PG Flow — Prince' Gutt

Painel interno mobile-first para operação artística, comercial, áudio, digital e financeira.

## Deploy gratuito no Render
O Blueprint `render.yaml` cria um Web Service no plano **Free**, sem disco persistente e sem banco gerenciado. Ele usa SQLite em `/tmp/pgflow.db` e um único worker. Para persistência gratuita entre reinicializações, configure `GITHUB_TOKEN` com acesso **Contents: Read and write** ao repositório privado `princeguttreal/PG-Prospeccao`; o PG Flow sincroniza o estado completo em `database/pgflow-state.json` e importa a carteira histórica `database/leads-rj.json` na primeira inicialização. Sem esse token, o painel sinaliza modo temporário e os dados podem se perder.

**Limitação importante:** o filesystem do Render Free é efêmero. Arquivos e o banco SQLite podem ser apagados em reinicializações, novos deploys ou reciclagem da instância. Não use esta modalidade como armazenamento definitivo nem como único registro financeiro/CRM. Para persistência, migre para PostgreSQL (ou outro banco gerenciado) e contrate o recurso compatível somente quando aprovado.

## Configuração de acesso
No painel Render, em **Environment**, configure:
- `SECRET_KEY`: segredo forte aleatório (pode usar Generate).
- `PGFLOW_USER`: `prince` (ou o identificador desejado).
- `PGFLOW_PASSWORD`: senha provisória para primeiro acesso.
- `GITHUB_TOKEN`: token fine-grained privado com Contents Read/Write em `princeguttreal/PG-Prospeccao` (necessário para importar os 50 leads e manter dados persistentes sem banco pago). Digite um segredo forte temporário diretamente no campo Secret do Render; não o envie no chat. O app também aceita `PGFLOW_PASSWORD_HASH` para instalações antigas, mas prefira `PGFLOW_PASSWORD`.

Para definir a senha pessoal definitiva: entre com a senha temporária, depois altere o valor de `PGFLOW_PASSWORD` no painel Render para a senha escolhida por Prince' e salve. Reinicie/redeploy o serviço. A senha fica como variável secreta no Render, não no GitHub. Faça isso em sessão privada e não reutilize a senha temporária.

## Rodar localmente
```bash
pip install -r requirements.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export PGFLOW_USER=prince
export PGFLOW_PASSWORD='defina-uma-senha-local'
python app.py
```

## Segurança e integrações
- Sessões HTTP-only e SameSite=Lax; cookie Secure em produção.
- Nunca coloque chaves/tokens de Meta, WhatsApp ou OpenAI no código ou no frontend.
- Meta/Instagram Graph API, WhatsApp Cloud API e OpenAI exigem credenciais, permissões, OAuth/webhooks e configuração no servidor.
- O painel oferece CRUD para leads, histórico de contatos, transações, tarefas, agenda e curadoria. Com `GITHUB_TOKEN`, essas alterações são sincronizadas ao repositório privado; sem ele, permanecem apenas no SQLite efêmero. Envio automático e publicação não estão ativos sem APIs aprovadas.
- Para persistência real e escala, migrar SQLite para PostgreSQL e manter backups.

## Rotinas iniciais
Tarefas diárias para os três horários de Reels, prospecção, follow-up e produção. Às segundas, tarefa de lançamento musical. Clínica Perfeita / Curitiba é carregada como lead aguardando resposta; confira histórico antes de nova abordagem.
