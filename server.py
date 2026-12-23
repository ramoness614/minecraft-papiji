from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from http.cookies import SimpleCookie, CookieError
import hashlib,hmac,json,secrets,sqlite3,time,re,os,threading,html
ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('HUNTER_DB',ROOT/'players.sqlite'))
ADMIN_CODE=os.environ.get('HUNTER_ADMIN_CODE','').strip() or secrets.token_hex(12).upper()
PLAY_PASSWORD=os.environ.get('HUNTER_PLAY_PASSWORD','').encode()
PUBLIC_HOST=os.environ.get('HUNTER_BIND','127.0.0.1')
def code_bytes(data):
 return str(data.get('code','')).strip().encode()
def digest(code):
 return hashlib.sha256(code.replace('-','').strip().upper().encode()).hexdigest()
def init():
 with sqlite3.connect(DB) as db:
  db.executescript('''CREATE TABLE IF NOT EXISTS players(id INTEGER PRIMARY KEY,name TEXT UNIQUE COLLATE NOCASE,secret TEXT UNIQUE,banned INTEGER DEFAULT 0,last INTEGER DEFAULT 0);
  CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER,expires INTEGER);''')
def api(d,local,guest=''):
 now=int(time.time())
 with sqlite3.connect(DB,timeout=5) as db:
  db.execute('BEGIN IMMEDIATE')
  op=d.get('op')
  token=digest(str(d.get('token','')))
  db.execute('delete from sessions where expires<?',(now,))
  if op=='login':
   key=digest(str(d.get('code','')))
   if local and hmac.compare_digest(code_bytes(d),ADMIN_CODE.encode()):uid=0
   elif d.get('adminOnly'):
    return dict(error='masukkan kode lagi!')
   elif PLAY_PASSWORD and hmac.compare_digest(code_bytes(d),PLAY_PASSWORD):
    guest_key=digest('browser:'+guest) if re.fullmatch('[0-9a-f]{64}',guest) else None
    account=db.execute('select id,banned from players where secret=?',(guest_key,)).fetchone()
    if account:
     if account[1]:return dict(banned=True)
     uid=account[0]
    else:
     guest=secrets.token_hex(32)
     name='Pemain '+secrets.token_hex(5).upper()
     uid=db.execute('insert into players(name,secret) values(?,?)',(name,digest('browser:'+guest))).lastrowid
    raw=secrets.token_hex(32)
    db.execute('insert into sessions values(?,?,?)',(digest(raw),uid,now+28800))
    return dict(token=raw,admin=False,_guest=guest)
   else:
    row=db.execute('select id,banned from players where secret=?',(key,)).fetchone()
    if not row:return dict(error='masukkan kode lagi!')
    if row[1]:return dict(banned=True)
    uid=row[0]
   raw=secrets.token_hex(32)
   db.execute('insert into sessions values(?,?,?)',(digest(raw),uid,now+28800))
   return dict(token=raw,admin=uid==0)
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
  if not local:return dict(expired=True)
  if op=='create':
   name=str(d.get('name','')).strip()
   if not re.fullmatch(r'[\w .-]{1,24}',name) or name.lower()=='admin':return dict(error='Gunakan nama lain, maksimal 24 karakter.')
   raw=secrets.token_hex(10).upper()
   try:db.execute('insert into players(name,secret) values(?,?)',(name,digest(raw)))
   except sqlite3.IntegrityError:return dict(error='Nama sudah digunakan.')
   return dict(invite=raw)
  if op in ('ban','unban') and type(d.get('id'))==int:
   db.execute('update players set banned=?,last=0 where id=?',(int(op=='ban'),d['id']))
   if op=='unban':db.execute('delete from sessions where uid=? and uid>0',(d['id'],))
  rows=db.execute('select id,name,banned,last from players order by banned,last desc,name')
  return dict(admin=True,players=[dict(id=i,name=n,banned=bool(b),online=t>=now-8) for i,n,b,t in rows])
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
  if self.path.split('?')[0]!='/':return self.send_error(404)
  hint=('<strong style="color:#ffcf66;margin:12px 0">kodenya adalah '+html.escape(ADMIN_CODE)+'</strong>') if self.is_owner_host() else ''
  self.send_data((ROOT/'game.html').read_bytes().replace(b'<!--OWNER_HINT-->',hint.encode()),'text/html')
 def do_POST(self):
  if self.path!='/api' or self.headers.get_content_type()!='application/json':return self.send_error(403)
  if self.headers.get('Origin') not in (None,'http://'+self.headers.get('Host',''),'https://'+self.headers.get('Host','')):return self.send_error(403)
  try:
   size=int(self.headers.get('Content-Length',0))
   if not 0<size<=2048:raise ValueError
   data=json.loads(self.rfile.read(size))
   if not isinstance(data,dict):raise ValueError
   cookies=SimpleCookie()
   try:cookies.load(self.headers.get('Cookie',''))
   except CookieError:cookies.clear()
   result=api(data,self.is_owner_host(),cookies['hunter_guest'].value if 'hunter_guest' in cookies else '')
   guest=result.pop('_guest',None)
  except ValueError:return self.send_error(400)
  self.send_data(json.dumps(result).encode(),'application/json',guest)
 def log_message(self,*args):pass
def serve():
 init()
 with ThreadingHTTPServer(('127.0.0.1',8766),Handler) as owner, ThreadingHTTPServer((PUBLIC_HOST,8765),Handler) as players:
  owner.owner=True
  threading.Thread(target=owner.serve_forever,daemon=True).start()
  print('Admin http://127.0.0.1:8766/ | Pemain http://'+PUBLIC_HOST+':8765/',flush=True)
  try:players.serve_forever()
  except KeyboardInterrupt:pass
  finally:owner.shutdown()
if __name__=='__main__':serve()
