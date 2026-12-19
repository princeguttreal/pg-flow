import os, sqlite3, json
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, request, jsonify, session, redirect, render_template, abort
from werkzeug.security import check_password_hash, generate_password_hash

app=Flask(__name__)
app.secret_key=os.environ.get("SECRET_KEY") or os.urandom(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")) or os.environ.get("FLASK_ENV")=="production")
DB=os.environ.get("DATABASE_PATH","/tmp/pgflow.db")

def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def init():
 c=db()
 c.executescript("""
 CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, name TEXT NOT NULL, channel TEXT, category TEXT, city TEXT, uf TEXT, stage TEXT DEFAULT 'Novo', contact TEXT, next_followup TEXT, notes TEXT, last_contact TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS interactions(id INTEGER PRIMARY KEY, lead_id INTEGER, date TEXT, channel TEXT, summary TEXT, outcome TEXT, FOREIGN KEY(lead_id) REFERENCES leads(id));
 CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY, kind TEXT, description TEXT, service TEXT, amount REAL, due_date TEXT, status TEXT DEFAULT 'Pendente', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT, category TEXT, due_date TEXT, due_time TEXT, priority TEXT DEFAULT 'Média', done INTEGER DEFAULT 0, details TEXT);
 CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT, date TEXT, time TEXT, place TEXT, notes TEXT);
 CREATE TABLE IF NOT EXISTS research(id INTEGER PRIMARY KEY, date TEXT, category TEXT, finding TEXT, action TEXT, status TEXT DEFAULT 'Virou tarefa');
 CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
 """)
 cols={r[1] for r in c.execute("PRAGMA table_info(leads)")}
 if "proposal_value" not in cols: c.execute("ALTER TABLE leads ADD COLUMN proposal_value REAL")
 c.execute("INSERT OR IGNORE INTO settings VALUES('monthly_goal','3500')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('travel_goal','0')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('instagram_goal','10000')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('instagram_start','2026-12-19')")
 c.execute("INSERT OR IGNORE INTO leads(name,channel,category,city,uf,stage,contact,notes,next_followup) VALUES(?,?,?,?,?,?,?,?,?)",("Clínica Perfeita","WhatsApp","Clínica","Curitiba","PR","Aguardando resposta","","Lead informado pelo usuário; não abordar novamente antes do follow-up.","2026-12-19"))

 now=date.today().isoformat()
 daily=[("Publicar Reel 1 — Aprendendo Guarani","Conteúdo","12:30","Alta"),("Publicar Reel 2 — artístico / bastidores / rotina","Conteúdo","18:30","Alta"),("Publicar Reel 3 — autoral / PARTY / humor","Conteúdo","21:30","Alta"),("Prospecção diária — registrar novos leads no CRM","Comercial","09:30","Alta"),("Revisar respostas e follow-ups, sem duplicar abordagem","Comercial","16:30","Alta"),("Bloco de produção / entrega prioritária","Produção","17:30","Média")]
 if date.today().weekday()==0: daily.append(("Lançamento / música nova da semana","Lançamento","18:30","Alta"))
 for title,cat,tim,prio in daily:
  c.execute("INSERT INTO tasks(title,category,due_date,due_time,priority,details) SELECT ?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM tasks WHERE title=? AND due_date=?)",(title,cat,now,tim,prio,"Rotina diária gerada pelo PG Flow.",title,now))
 c.execute("INSERT INTO tasks(title,category,due_date,due_time,priority,details) SELECT ?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM tasks WHERE title=? AND due_date=?)",("Ofensiva remota de prospecção — Sul + SP","Comercial",now,"10:00","Média","Frente comercial ativa informada pelo usuário.","Ofensiva remota de prospecção — Sul + SP",now))
 if date.today().weekday() in (0,2,4):
  title="Ofensiva de operador de áudio — seg/qua/sex"
  c.execute("INSERT INTO tasks(title,category,due_date,due_time,priority,details) SELECT ?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM tasks WHERE title=? AND due_date=?)",(title,"Áudio",now,"11:00","Média","Ofensiva de operador às segundas, quartas e sextas.",title,now))
 c.commit(); c.close()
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
 data["summary"]={}
 data["summary"]["income"]=c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Receita' AND status='Recebido' AND substr(due_date,1,7)=?",(today[:7],)).fetchone()[0]
 data["summary"]["expenses"]=c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Despesa' AND status='Pago' AND substr(due_date,1,7)=?",(today[:7],)).fetchone()[0]
 data["summary"]["receivable"]=c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Receita' AND status!='Recebido'").fetchone()[0]
 data["summary"]["payable"]=c.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE kind='Despesa' AND status!='Pago'").fetchone()[0]
 data["summary"]["goal"]=float(data["settings"].get("monthly_goal",3500))
 data["summary"]["remaining"]=max(0,data["summary"]["goal"]-data["summary"]["income"])
 data["summary"]["by_service"]=[dict(x) for x in c.execute("SELECT service,kind,SUM(amount) AS total FROM transactions WHERE substr(due_date,1,7)=? GROUP BY service,kind ORDER BY total DESC",(today[:7],)).fetchall()]
 c.close(); return jsonify(data)
TABLES={"leads":{"name","channel","category","city","uf","stage","contact","next_followup","notes","last_contact","proposal_value"},"transactions":{"kind","description","service","amount","due_date","status"},"tasks":{"title","category","due_date","due_time","priority","done","details"},"events":{"title","date","time","place","notes"},"research":{"date","category","finding","action","status"}}
@app.post("/api/<table>")
@auth
def create(table):
 if table not in TABLES: abort(404)
 d=request.get_json(force=True); fields=[k for k in d if k in TABLES[table]]
 if not fields: return jsonify(error="Nenhum campo válido"),400
 c=db(); cur=c.execute("INSERT INTO "+table+" ("+",".join(fields)+") VALUES ("+",".join("?" for _ in fields)+")",[d[k] for k in fields])
 if table=="research" and d.get("action"):
  c.execute("INSERT INTO tasks(title,category,due_date,priority,details) VALUES(?,?,?,?,?)",(d["action"],"Inteligência",d.get("date") or date.today().isoformat(),"Alta","Tarefa gerada automaticamente a partir da curadoria diária."))
 c.commit(); row=dict(c.execute("SELECT * FROM "+table+" WHERE id=?",(cur.lastrowid,)).fetchone()); c.close(); return jsonify(row),201
@app.patch("/api/<table>/<int:i>")
@auth
def update(table,i):
 if table not in TABLES: abort(404)
 d=request.get_json(force=True); fields=[k for k in d if k in TABLES[table]]
 if not fields: return jsonify(error="Nenhum campo válido"),400
 c=db(); c.execute("UPDATE "+table+" SET "+",".join(k+"=?" for k in fields)+" WHERE id=?",[*[d[k] for k in fields],i]); c.commit(); c.close(); return jsonify(ok=True)
@app.delete("/api/<table>/<int:i>")
@auth
def delete(table,i):
 if table not in TABLES: abort(404)
 c=db(); c.execute("DELETE FROM "+table+" WHERE id=?",(i,)); c.commit(); c.close(); return jsonify(ok=True)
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
 c.commit(); c.close(); return jsonify(ok=True),201
@app.post("/api/settings")
@auth
def settings():
 d=request.get_json(force=True); c=db()
 for k,v in d.items(): c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(k,str(v)))
 c.commit(); c.close(); return jsonify(ok=True)
@app.get("/health")
def health(): return jsonify(status="ok",app="PG Flow",database=os.path.exists(DB))
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",8000)))
