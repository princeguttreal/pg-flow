import os, sqlite3, json, base64, threading, urllib.request, urllib.error
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, request, jsonify, session, redirect, render_template, abort
from werkzeug.security import check_password_hash, generate_password_hash

app=Flask(__name__)
app.secret_key=os.environ.get("SECRET_KEY") or os.urandom(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")) or os.environ.get("FLASK_ENV")=="production")
DB=os.environ.get("DATABASE_PATH","/tmp/pgflow.db")
GITHUB_TOKEN=os.environ.get("GITHUB_TOKEN","")
GITHUB_OWNER=os.environ.get("GITHUB_OWNER","princeguttreal")
GITHUB_REPO=os.environ.get("GITHUB_REPO","PG-Prospeccao")
GITHUB_BRANCH=os.environ.get("GITHUB_BRANCH","main")
STATE_PATH="database/pgflow-state.json"
STATE_LOCK=threading.Lock()
PERSISTENCE_OK=False

def github_request(method,path,payload=None):
 if not GITHUB_TOKEN: return None
 url="https://api.github.com/repos/"+GITHUB_OWNER+"/"+GITHUB_REPO+"/contents/"+path
 if method=="GET": url+="?ref="+GITHUB_BRANCH
 headers={"Authorization":"Bearer "+GITHUB_TOKEN,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"PG-Flow"}
 data=json.dumps(payload).encode("utf-8") if payload is not None else None
 req=urllib.request.Request(url,data=data,headers=headers,method=method)
 try:
  with urllib.request.urlopen(req,timeout=20) as response: return json.loads(response.read().decode("utf-8"))
 except urllib.error.HTTPError as e:
  if e.code==404 and method=="GET": return None
  raise

def restore_state(c):
 if not GITHUB_TOKEN: return False
 try:
  remote=github_request("GET",STATE_PATH)
  if not remote: return False
  state=json.loads(base64.b64decode(remote.get("content","")).decode("utf-8"))
  for table in ["leads","interactions","transactions","tasks","events","research","settings"]:
   rows=state.get("tables",{}).get(table,[])
   c.execute("DELETE FROM "+table)
   allowed={r[1] for r in c.execute("PRAGMA table_info("+table+")")}
   for row in rows:
    fields=[k for k in row if k in allowed]
    if fields: c.execute("INSERT INTO "+table+" ("+",".join(fields)+") VALUES ("+",".join("?" for _ in fields)+")",[row[k] for k in fields])
  print("PG Flow: estado restaurado do repositório privado.")
  return True
 except Exception as e:
  print("PG Flow: falha ao restaurar estado privado:",str(e))
  return False

def import_legacy_leads(c):
 if not GITHUB_TOKEN: return 0
 try:
  remote=github_request("GET","database/leads-rj.json")
  if not remote: return 0
  legacy_data=json.loads(base64.b64decode(remote.get("content","")).decode("utf-8"))
  imported=0
  for lead in legacy_data.get("leads",[]):
   city=lead.get("city") or ""
   contact=" · ".join(x for x in [lead.get("phone"),lead.get("email"),lead.get("website")] if x)
   notes="\\n\\n".join(x for x in [lead.get("diagnosis"),lead.get("opportunity"),lead.get("recommendedApproach"),lead.get("evidence"),"Próxima ação: "+str(lead.get("nextAction") or "")] if x)
   c.execute("""INSERT OR IGNORE INTO leads(name,channel,category,city,uf,stage,contact,notes,legacy_id,segment,region,address,service,score,phone,email,website,diagnosis,opportunity,recommended_approach,evidence,source_label,source_url,next_action)
   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(lead.get("name") or "Lead sem nome","Pesquisa pública",lead.get("segment") or lead.get("service"),city,"RJ",lead.get("stage") or "Novo",contact,notes,lead.get("id"),lead.get("segment"),lead.get("region"),lead.get("address"),lead.get("service"),lead.get("score"),lead.get("phone"),lead.get("email"),lead.get("website"),lead.get("diagnosis"),lead.get("opportunity"),lead.get("recommendedApproach"),lead.get("evidence"),lead.get("sourceLabel"),lead.get("sourceUrl"),lead.get("nextAction")))
   imported+=1
  print("PG Flow: carteira privada importada:",imported,"leads.")
  return imported
 except Exception as e:
  print("PG Flow: falha ao importar carteira privada:",str(e))
  return 0

def persist_state():
 if not GITHUB_TOKEN: return False
 with STATE_LOCK:
  c=db()
  state={"version":1,"tables":{}}
  for table in ["leads","interactions","transactions","tasks","events","research","settings"]:
   state["tables"][table]=[dict(row) for row in c.execute("SELECT * FROM "+table).fetchall()]
  c.close()
  raw=json.dumps(state,ensure_ascii=False,separators=(",",":")).encode("utf-8")
  current=github_request("GET",STATE_PATH)
  payload={"message":"Sincroniza dados do PG Flow","content":base64.b64encode(raw).decode("ascii"),"branch":GITHUB_BRANCH}
  if current and current.get("sha"): payload["sha"]=current["sha"]
  github_request("PUT",STATE_PATH,payload)
  global PERSISTENCE_OK
  PERSISTENCE_OK=True
  return True

def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def init():
 c=db()
 c.executescript("""
 CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, name TEXT NOT NULL, channel TEXT, category TEXT, city TEXT, uf TEXT, stage TEXT DEFAULT 'Novo', contact TEXT, next_followup TEXT, notes TEXT, last_contact TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, legacy_id TEXT UNIQUE, segment TEXT, region TEXT, address TEXT, service TEXT, score INTEGER, phone TEXT, email TEXT, website TEXT, diagnosis TEXT, opportunity TEXT, recommended_approach TEXT, evidence TEXT, source_label TEXT, source_url TEXT, next_action TEXT);
 CREATE TABLE IF NOT EXISTS interactions(id INTEGER PRIMARY KEY, lead_id INTEGER, date TEXT, channel TEXT, summary TEXT, outcome TEXT, FOREIGN KEY(lead_id) REFERENCES leads(id));
 CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY, kind TEXT, description TEXT, service TEXT, amount REAL, due_date TEXT, status TEXT DEFAULT 'Pendente', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT, category TEXT, due_date TEXT, due_time TEXT, priority TEXT DEFAULT 'Média', done INTEGER DEFAULT 0, details TEXT);
 CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT, date TEXT, time TEXT, place TEXT, notes TEXT);
 CREATE TABLE IF NOT EXISTS research(id INTEGER PRIMARY KEY, date TEXT, category TEXT, finding TEXT, action TEXT, status TEXT DEFAULT 'Virou tarefa');
 CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
 """)
 cols={r[1] for r in c.execute("PRAGMA table_info(leads)")}
 lead_columns={"proposal_value":"REAL","legacy_id":"TEXT","segment":"TEXT","region":"TEXT","address":"TEXT","service":"TEXT","score":"INTEGER","phone":"TEXT","email":"TEXT","website":"TEXT","diagnosis":"TEXT","opportunity":"TEXT","recommended_approach":"TEXT","evidence":"TEXT","source_label":"TEXT","source_url":"TEXT","next_action":"TEXT"}
 for column,decl in lead_columns.items():
  if column not in cols: c.execute("ALTER TABLE leads ADD COLUMN "+column+" "+decl)
 c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_leads_legacy_id ON leads(legacy_id)")
 c.execute("INSERT OR IGNORE INTO settings VALUES('monthly_goal','3500')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('travel_goal','0')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('instagram_goal','10000')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('instagram_start','2026-12-19')")
 if c.execute("SELECT COUNT(*) FROM leads").fetchone()[0] == 0:
  restored=restore_state(c)
  if not restored: import_legacy_leads(c)
 if not c.execute("SELECT 1 FROM leads WHERE name=? AND city=? AND uf=? LIMIT 1",("Clínica Perfeita","Curitiba","PR")).fetchone():
  c.execute("INSERT INTO leads(name,channel,category,city,uf,stage,contact,notes,next_followup) VALUES(?,?,?,?,?,?,?,?,?)",("Clínica Perfeita","WhatsApp","Clínica","Curitiba","PR","Aguardando resposta","","Lead informado pelo usuário; não abordar novamente antes do follow-up.","2026-12-19"))

 now=date.today().isoformat()
 daily=[
  ("Curadoria diária — perfil, mercado e concorrentes","Inteligência","08:30","Alta","Abra os insights do Instagram; compare alcance, retenção, salvamentos e visitas dos últimos 7 dias; registre um achado e transforme-o em uma tarefa com prazo."),
  ("Prospecção diária — pesquisar e cadastrar 10 empresas","Comercial","09:30","Alta","Pesquise 10 empresas aderentes; confira se já existem no CRM; valide site, contato e cidade; cadastre origem, categoria, próxima ação e follow-up. Não repita abordagem."),
  ("Publicar Reel 1 — Aprendendo Guarani","Conteúdo","12:30","Alta","Escolha uma palavra ou frase; abra com uma pergunta/curiosidade; grave, legende, revise e publique; responda comentários e registre visualizações após 24h."),
  ("Revisar respostas e follow-ups","Comercial","16:30","Alta","Abra o histórico antes de escrever; responda quem retornou; atualize estágio e próxima data. Clínica Perfeita permanece aguardando resposta no WhatsApp: não iniciar nova abordagem sem motivo."),
  ("Bloco de produção / entrega prioritária","Produção","17:30","Média","Escolha a entrega com prazo mais próximo; confirme arquivos e referências; execute, exporte, confira áudio/vídeo e registre o envio ou pendência."),
  ("Publicar Reel 2 — artístico / bastidores / rotina","Conteúdo","18:30","Alta","Publique performance, bastidor, basquete ou rotina; use gancho nos 2 primeiros segundos; marque colaboradores quando pertinente e encerre com CTA."),
  ("Publicar Reel 3 — autoral / PARTY / humor","Conteúdo","21:30","Alta","Use trecho autoral ou conteúdo PARTY; edite em formato vertical; marque Jovem Ben e SKILO22 quando aplicável; publique e direcione para ouvir/seguir.")
 ]
 if date.today().weekday()==0: daily.append(("Lançamento / música nova da semana","Lançamento","18:30","Alta","Toda segunda: preparar teaser, publicar a música nova às 18h30 e atualizar links oficiais quando existirem."))
 for title,cat,tim,prio,details in daily:
  c.execute("INSERT INTO tasks(title,category,due_date,due_time,priority,details) SELECT ?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM tasks WHERE title=? AND due_date=?)",(title,cat,now,tim,prio,details,title,now))
  c.execute("UPDATE tasks SET details=?,priority=? WHERE title=? AND due_date=?",(details,prio,title,now))
 title="Ofensiva remota — Curitiba/PR, Santa Catarina, Porto Alegre/RS e São Paulo/SP"
 details="Pesquise empresas, produtoras, casas de eventos e negócios com aderência aos serviços; valide decisor e canal público; cadastre no CRM e personalize cada primeira mensagem."
 c.execute("INSERT INTO tasks(title,category,due_date,due_time,priority,details) SELECT ?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM tasks WHERE title=? AND due_date=?)",(title,"Comercial",now,"10:00","Média",details,title,now))
 if date.today().weekday() in (0,2,4):
  title="Ofensiva de operador de áudio — RJ e SP (seg/qua/sex)"
  details="Mapeie casas, produtoras, empresas de sonorização e eventos no RJ e em SP; confirme escala/necessidade; apresente portfólio técnico e disponibilidade; registre retorno e follow-up."
  c.execute("INSERT INTO tasks(title,category,due_date,due_time,priority,details) SELECT ?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM tasks WHERE title=? AND due_date=?)",(title,"Áudio",now,"11:00","Média",details,title,now))
 c.commit(); c.close()
 if GITHUB_TOKEN:
  try: persist_state()
  except Exception as e: print("PG Flow: não foi possível gravar snapshot inicial:",str(e))
init()
def auth(f):
 @wraps(f)
 def w(*a,**k):
  if not session.get("ok"): return jsonify(error="Autenticação necessária"),401
  return f(*a,**k)
 return w
@app.get("/login")
def login_page(): return render_template("login.html")
@app.post("/login")
def login():
 user=os.environ.get("PGFLOW_USER","prince")
 pw=os.environ.get("PGFLOW_PASSWORD")
 pw_hash=os.environ.get("PGFLOW_PASSWORD_HASH")
 if not pw and not pw_hash: return render_template("login.html",error="Configure PGFLOW_PASSWORD e SECRET_KEY nas variáveis de ambiente."),503
 data=request.form
 password=data.get("password","")
 valid=(password==pw) if pw else check_password_hash(pw_hash,password)
 if data.get("username")==user and valid:
  session["ok"]=True; session.permanent=True; return redirect("/")
 return render_template("login.html",error="Usuário ou senha inválidos."),401
@app.post("/logout")
def logout(): session.clear(); return redirect("/login")
@app.get("/")
def home():
 if not session.get("ok"): return redirect("/login")
 return render_template("index.html")
@app.get("/api/bootstrap")
@auth
def bootstrap():
 c=db()
 data={}
 for table in ["leads","interactions","transactions","tasks","events","research","settings"]:
  data[table]=[dict(x) for x in c.execute("SELECT * FROM "+table+" ORDER BY id DESC").fetchall()] if table!="settings" else {x["key"]:x["value"] for x in c.execute("SELECT * FROM settings")}
 today=date.today().isoformat()
 data["today"]=today
 data["persistence"]="github" if PERSISTENCE_OK else "ephemeral"
 data["summary"]={}
 data["summary"]["income"]=c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Receita' AND status='Recebido' AND substr(due_date,1,7)=?",(today[:7],)).fetchone()[0]
 data["summary"]["expenses"]=c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Despesa' AND status='Pago' AND substr(due_date,1,7)=?",(today[:7],)).fetchone()[0]
 data["summary"]["receivable"]=c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Receita' AND status!='Recebido'").fetchone()[0]
 data["summary"]["payable"]=c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Despesa' AND status!='Pago'").fetchone()[0]
 data["summary"]["goal"]=float(data["settings"].get("monthly_goal",3500))
 data["summary"]["remaining"]=max(0,data["summary"]["goal"]-data["summary"]["income"])
 data["summary"]["by_service"]=[dict(x) for x in c.execute("SELECT service,kind,SUM(amount) AS total FROM transactions WHERE substr(due_date,1,7)=? GROUP BY service,kind ORDER BY total DESC",(today[:7],)).fetchall()]
 c.close(); return jsonify(data)
TABLES={"leads":{"name","channel","category","city","uf","stage","contact","next_followup","notes","last_contact","proposal_value","segment","region","address","service","score","phone","email","website","diagnosis","opportunity","recommended_approach","evidence","source_label","source_url","next_action"},"transactions":{"kind","description","service","amount","due_date","status"},"tasks":{"title","category","due_date","due_time","priority","done","details"},"events":{"title","date","time","place","notes"},"research":{"date","category","finding","action","status"}}
@app.post("/api/<table>")
@auth
def create(table):
 if table not in TABLES: abort(404)
 d=request.get_json(force=True); fields=[k for k in d if k in TABLES[table]]
 if not fields: return jsonify(error="Nenhum campo válido"),400
 c=db(); cur=c.execute("INSERT INTO "+table+" ("+",".join(fields)+") VALUES ("+",".join("?" for _ in fields)+")",[d[k] for k in fields])
 if table=="research" and d.get("action"):
  c.execute("INSERT INTO tasks(title,category,due_date,priority,details) VALUES(?,?,?,?,?)",(d["action"],"Inteligência",d.get("date") or date.today().isoformat(),"Alta","Tarefa gerada automaticamente a partir da curadoria diária."))
 c.commit(); row=dict(c.execute("SELECT * FROM "+table+" WHERE id=?",(cur.lastrowid,)).fetchone()); c.close()
 if GITHUB_TOKEN and not persist_state(): return jsonify(error="Falha ao sincronizar os dados no repositório privado."),503
 return jsonify(row),201
@app.patch("/api/<table>/<int:i>")
@auth
def update(table,i):
 if table not in TABLES: abort(404)
 d=request.get_json(force=True); fields=[k for k in d if k in TABLES[table]]
 if not fields: return jsonify(error="Nenhum campo válido"),400
 c=db(); c.execute("UPDATE "+table+" SET "+",".join(k+"=?" for k in fields)+" WHERE id=?",[*[d[k] for k in fields],i]); c.commit(); c.close()
 if GITHUB_TOKEN and not persist_state(): return jsonify(error="Falha ao sincronizar os dados no repositório privado."),503
 return jsonify(ok=True)
@app.delete("/api/<table>/<int:i>")
@auth
def delete(table,i):
 if table not in TABLES: abort(404)
 c=db(); c.execute("DELETE FROM "+table+" WHERE id=?",(i,)); c.commit(); c.close()
 if GITHUB_TOKEN and not persist_state(): return jsonify(error="Falha ao sincronizar os dados no repositório privado."),503
 return jsonify(ok=True)
@app.post("/api/leads/<int:i>/interactions")
@auth
def interaction(i):
 d=request.get_json(force=True); c=db()
 lead=c.execute("SELECT * FROM leads WHERE id=?",(i,)).fetchone()
 if not lead: c.close(); return jsonify(error="Lead não encontrado"),404
 contact_date=d.get("date",date.today().isoformat()); channel=d.get("channel",lead["channel"])
 duplicate=c.execute("SELECT 1 FROM interactions WHERE lead_id=? AND date=? AND channel=? LIMIT 1",(i,contact_date,channel)).fetchone()
 if duplicate:
  c.close()
  return jsonify(error="Já existe uma abordagem registrada para este lead neste canal e data. Consulte o histórico antes de tentar novamente."),409
 c.execute("INSERT INTO interactions(lead_id,date,channel,summary,outcome) VALUES(?,?,?,?,?)",(i,contact_date,channel,d.get("summary",""),d.get("outcome","")))
 c.execute("UPDATE leads SET last_contact=?,next_followup=? WHERE id=?",(d.get("date",date.today().isoformat()),d.get("next_followup"),i))
 c.commit(); c.close()
 if GITHUB_TOKEN and not persist_state(): return jsonify(error="Falha ao sincronizar os dados no repositório privado."),503
 return jsonify(ok=True),201
@app.post("/api/settings")
@auth
def settings():
 d=request.get_json(force=True); c=db()
 for k,v in d.items(): c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(k,str(v)))
 c.commit(); c.close()
 if GITHUB_TOKEN and not persist_state(): return jsonify(error="Falha ao sincronizar os dados no repositório privado."),503
 return jsonify(ok=True)
@app.get("/health")
def health(): return jsonify(status="ok",app="PG Flow",database=os.path.exists(DB))
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",8000)))
