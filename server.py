import multiplayer
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from http.cookies import SimpleCookie, CookieError
import hashlib,hmac,json,secrets,sqlite3,time,re,os,threading
ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('HUNTER_DB',ROOT/'players.sqlite'))
ADMIN_CODE=os.environ.get('HUNTER_ADMIN_CODE','')
PANEL_CODE=os.environ.get('HUNTER_PANEL_CODE','')
PUBLIC_ADMIN=os.environ.get('HUNTER_PUBLIC_ADMIN')=='1'
PUBLIC_HOST=os.environ.get('HUNTER_BIND','127.0.0.1')
def code_bytes(data):
 return str(data.get('password','')).encode()
def digest(code):
 return hashlib.sha256(code.replace('-','').strip().upper().encode()).hexdigest()
def init():
 with sqlite3.connect(DB) as db:
  db.executescript('''CREATE TABLE IF NOT EXISTS players(id INTEGER PRIMARY KEY,name TEXT UNIQUE COLLATE NOCASE,secret TEXT UNIQUE,banned INTEGER DEFAULT 0,last INTEGER DEFAULT 0);
  CREATE TABLE IF NOT EXISTS finds(uid INTEGER,area TEXT,kind INTEGER,day INTEGER,amount INTEGER,PRIMARY KEY(uid,area,kind));
  CREATE TABLE IF NOT EXISTS failures(source TEXT PRIMARY KEY,tries INTEGER,until_ts INTEGER);
  CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER,expires INTEGER);''')
def api(d,local,guest='',source='local',world=None):
 if world is None:return transact(d,local,guest,source,set())
 # Serialize deletion with WebSocket admission. Always acquire the world lock before SQLite.
 if d.get('op')=='sync':
  return world.poll(digest(str(d.get('token',''))),local or PUBLIC_ADMIN,d.get('commands',[]))
 with world.lock:
  world.expire_http()
  if d.get('op')=='logout':
   key=digest(str(d.get('token','')))
   for p in list(world.players.values()):
    if getattr(p,'http_token',None)==key:world.players.pop(p.id,None)
  active={p.uid for p in world.players.values()}
  if d.get('op')=='delete':return transact(d,local,guest,source,active)
 return transact(d,local,guest,source,active)

def transact(d,local,guest,source,active):
 now=int(time.time())
 with sqlite3.connect(DB,timeout=5) as db:
  db.execute('BEGIN IMMEDIATE')
  op=d.get('op')
  token=digest(str(d.get('token','')))
  db.execute('delete from sessions where expires<?',(now,))
  if op=='login':
   role=d.get('role')
   name=d.get('username')
   if not isinstance(name,str):return dict(error='Masukkan username.')
   name=name.strip()
   if role=='admin':
    if not ADMIN_CODE or not (local or PUBLIC_ADMIN):
     return dict(error='Login Admin belum diaktifkan.')
    db.execute('delete from failures where until_ts<=?',(now,))
    fail=db.execute('select tries from failures where source=?',(source,)).fetchone()
    if fail and fail[0]>=6:return dict(error='Terlalu banyak percobaan. Coba lagi dalam satu menit.')
    if name!='admin' or not hmac.compare_digest(code_bytes(d),ADMIN_CODE.encode()):
     db.execute('insert or replace into failures values(?,?,?)',(source,1+fail[0] if fail else 1,now+60))
     return dict(error='masukkan kode lagi!')
    db.execute('delete from failures where source=?',(source,))
    uid=0
   elif role=='player':
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,23}',name):
     return dict(error='Gunakan 1–24 karakter. Awali dengan huruf atau angka.')
    if name.lower()=='admin':return dict(error='Nama admin khusus untuk pemilik.')
    # A shared browser may own multiple usernames. Never rename a different account.
    if not re.fullmatch('[0-9a-f]{64}',guest):guest=secrets.token_hex(32)
    legacy=digest('browser:'+guest)
    key=hashlib.sha256(('player:'+guest+':'+name.lower()).encode()).hexdigest()
    account=db.execute('select id,banned,secret from players where name=?',(name,)).fetchone()
    if account:
     uid,banned,owner=account
     if banned:return dict(banned=True)
     if owner not in (key,legacy):
      return dict(error='Username sudah dipakai. Pilih nama lain.')
    else:
     uid=db.execute('insert into players(name,secret) values(?,?)',(name,key)).lastrowid
   else:return dict(error='Pilih tab Admin atau Player.')
   if uid:db.execute('update players set last=? where id=?',(now,uid))
   raw=secrets.token_hex(32)
   db.execute('insert into sessions values(?,?,?)',(digest(raw),uid,now+28800))
   result=dict(token=raw,admin=uid==0)
   if uid:result['_guest']=guest
   return result
  row=db.execute('select uid from sessions where token=?',(token,)).fetchone()
  if not row:return dict(expired=True)
  uid=row[0]
  if op=='logout':
   db.execute('delete from sessions where token=?',(token,))
   return dict(expired=True)
  if uid:
   name,banned=db.execute('select name,banned from players where id=?',(uid,)).fetchone()
   if banned:return dict(banned=True)
   if op!='ping':return dict(error='Khusus Admin')
   db.execute('update players set last=? where id=?',(now,uid))
   return dict(name=name)
  if not (local or PUBLIC_ADMIN):return dict(expired=True)
  if op=='panel':
   return dict(granted=bool(PANEL_CODE) and d.get('code')==PANEL_CODE)
  if op in ('ban','unban') and type(d.get('id'))==int:
   db.execute('update players set banned=?,last=0 where id=?',(int(op=='ban'),d['id']))
   if op=='unban':db.execute('delete from sessions where uid=? and uid>0',(d['id'],))
  result=dict(admin=True,panelHint='Kodenya adalah '+PANEL_CODE if PANEL_CODE else 'Kode panel belum diatur di server.')
  if op=='delete':
   target=d.get('id')
   if type(target)!=int or not 0<target<2**63:return dict(error='ID pemain tidak valid.')
   row=db.execute('select name,banned,last,secret from players where id=?',(target,)).fetchone()
   if not row or row[0]!=d.get('name') or digest(row[3])!=d.get('version'):
    result['error']='Data pemain berubah. Periksa daftar lagi.'
   elif row[1]:
    result['error']='Pemain yang diban tidak dapat dihapus.'
   elif target in active or row[2]>=now-8:
    result['error']='Pemain sudah online. Akun tidak dihapus.'
   else:
    db.execute('delete from sessions where uid=?',(target,))
    db.execute('delete from finds where uid=?',(target,))
    db.execute('delete from players where id=?',(target,))
    result['deleted']=row[0]
  rows=db.execute('select id,name,banned,last,secret from players order by banned,last desc,name')
  result['players']=[dict(id=i,name=n,banned=bool(b),online=i in active or t>=now-8,version=digest(secret)) for i,n,b,t,secret in rows]
  return result
class Handler(BaseHTTPRequestHandler):
 def send_data(self,data,mime,guest=None):
  self.send_response(200)
  self.send_header('Content-Type',mime+'; charset=utf-8')
  self.send_header('Content-Length',str(len(data)))
  self.send_header('Cache-Control','no-store')
  self.send_header('X-Frame-Options','DENY')
  if guest:
   secure='; Secure' if self.headers.get('Origin','').startswith('https://') else ''
   self.send_header('Set-Cookie','hunter_guest='+guest+'; Max-Age=31536000; Path=/api; HttpOnly; SameSite=Strict'+secure)
  self.end_headers()
  self.wfile.write(data)
 def is_owner_host(self):
  return getattr(self.server,'owner',False) and self.client_address[0]=='127.0.0.1' and self.headers.get('Host','').split(':')[0] in ('localhost','127.0.0.1')
 def do_GET(self):
  if self.path=="/live":return multiplayer.connect(self,self.server.world,digest,self.is_owner_host() or PUBLIC_ADMIN)
  if self.path.split('?')[0]!='/':return self.send_error(404)
  self.send_data((ROOT/'game.html').read_bytes(),'text/html')
 def do_POST(self):
  if self.path!='/api' or self.headers.get_content_type()!='application/json':return self.send_error(403)
  if self.headers.get('Origin') not in (None,'http://'+self.headers.get('Host',''),'https://'+self.headers.get('Host','')):return self.send_error(403)
  try:
   size=int(self.headers.get('Content-Length',0))
   if not 0<size<=16384:raise ValueError
   data=json.loads(self.rfile.read(size))
   if not isinstance(data,dict):raise ValueError
   cookies=SimpleCookie()
   try:cookies.load(self.headers.get('Cookie',''))
   except CookieError:cookies.clear()
   source=self.client_address[0]
   if source=='127.0.0.1':
    source=self.headers.get('X-Forwarded-For',source).split(',')[-1].strip()
   result=api(data,self.is_owner_host(),cookies['hunter_guest'].value if 'hunter_guest' in cookies else '',digest(source),getattr(self.server,'world',None))
   guest=result.pop('_guest',None)
  except ValueError:return self.send_error(400)
  self.send_data(json.dumps(result).encode(),'application/json',guest)
 def log_message(self,*args):pass
def serve():
 init()
 with ThreadingHTTPServer(('127.0.0.1',8766),Handler) as owner, ThreadingHTTPServer((PUBLIC_HOST,8765),Handler) as players:
  owner.world=players.world=multiplayer.World(DB)
  owner.owner=True
  threading.Thread(target=owner.serve_forever,daemon=True).start()
  print('Admin http://127.0.0.1:8766/ | Pemain http://'+PUBLIC_HOST+':8765/',flush=True)
  try:players.serve_forever()
  except KeyboardInterrupt:pass
  finally:owner.shutdown()
if __name__=='__main__':serve()
