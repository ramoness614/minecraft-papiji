"""One shared island and two co-op encounters. Only the socket thread does network I/O."""
import json
import math
import secrets
import select
import sqlite3
import threading
import time
from collections import deque
from functools import lru_cache
from websockets.frames import Opcode
from websockets.server import ServerProtocol

# Append new keys to preserve existing boss HP. Display order lives in the client.
REALMS = ('forest', 'river', 'desert', 'wild', 'snow', 'volcano', 'abyss', 'ancient', 'cosmos', 'sakura', 'temple', 'angel', 'hell', 'eclipse', 'magic', 'alien', 'stormlands', 'tundra')
ROYAL='ajaib'
ROYAL_WAVES=4
ROYAL_WAVE=3
ROYAL_MONSTERS=ROYAL_WAVES*ROYAL_WAVE
ROYAL_TOTAL=ROYAL_MONSTERS+1
BAZOOKA, ROCKET, MISSILE = 20, 21, 22
STANDARD=('prism',) + REALMS
DUNGEONS=STANDARD+(ROYAL,)
# 0 removes a block, 11 is simulated water. Each realm adds four solid blocks.
BUILDABLE = frozenset(range(11)) | frozenset(range(12,24+4*(len(REALMS)+1)))
AREAS = ('explore', 'vs') + DUNGEONS
ORDER = (14,11,12,13,0,1,2,3,4,5,6,7,8,9,10,15,16,21,22)
# Exploration-only slots, independent of Vs Monster and portal campaigns.
REX_SPAWNS={19:(23,-6.5,5.5),20:(24,.5,8.5),21:(25,7.5,5.5)}
FORM_IDS = frozenset((99,100,101)) | frozenset(ORDER) | frozenset(range(17,21)) | frozenset(range(23,23+4*(len(DUNGEONS)-1)))
DELAYS = (0,1.15,1.65,.16,.28,.42,.15,1.2,.55,.84,.25,6,.18,.16,.16,.16,.16,.1,.2,.85,1.5,.45,2.4)
RANGES = (0,32,32,32,8,5,6,6,7,6,32,32,8,8,7,8,12,32,15,18,32,32,36)
LIMIT = 20
TICK = .1


def loot_day():
    return int((time.time()+8*3600)//86400)  # WITA


@lru_cache(maxsize=4)
def royal_drops(day):
    points=[]
    for ring,(n,r) in enumerate(((12,10),(19,20),(26,30))):
        for j in range(n):
            angle=2*math.pi*j/n+ring*.5+day%360*.07
            points.append((100000000+day*100+len(points),
                           round(r*math.sin(angle))+.5,round(r*math.cos(angle))+.5))
    return points


def daily_tools(area,day):
    if area==ROYAL:
        yield from royal_drops(day)
        return
    # Reserve 0..6 for legacy tools. DUNGEONS is append-only.
    seed=DUNGEONS.index(area)
    for i,radius in enumerate((9,16,24)):
        kind=7+day*100+seed*3+i
        angle=(day%360)*1.13+seed*2.4+i*2.1
        yield kind,round(radius*math.sin(angle))+.5,round(-radius*math.cos(angle))+.5


def valid_pos(p):
    return (isinstance(p,list) and len(p)==3 and
            all(type(n) in (int,float) and abs(n)<10000000 for n in p) and 4<=p[1]<=44)


def blueprint(kind,tile):
    # Local coordinates: positive z points away from the builder.
    cells={}
    def put(x,y,z,t=tile):
        cells[x,y,z]=t
    if kind=='blok':
        put(0,0,0)
    elif kind=='pohon':
        for y in range(5):
            put(0,y,0,3)
        for x in range(-2,3):
            for z in range(-2,3):
                for y in range(4,7):
                    if abs(x)+abs(z)+y<=8:
                        put(x,y,z,4 if tile==3 else tile)
    elif kind=='jembatan':
        for z in range(-3,4):
            for x in range(-1,2):
                put(x,0,z)
            for x in (-2,2):
                put(x,0,z)
                put(x,1,z,14 if z in (-3,3) else tile)
    elif kind=='piramida':
        for y in range(4):
            for x in range(y-3,4-y):
                for z in range(y-3,4-y):
                    put(x,y,z,14 if y==3 else tile)
    elif kind in ('rumah','menara'):
        h=4 if kind=='rumah' else 7
        for x in range(-2,3):
            for z in range(-2,3):
                put(x,0,z)
                if max(abs(x),abs(z))==2:
                    for y in range(1,h):
                        if x==0 and z==-2 and y<=2:
                            continue
                        if y in (2,5) and (x==0 or z==0):
                            continue
                        put(x,y,z,3 if abs(x)==abs(z)==2 else tile)
                put(x,h,z,6 if kind=='rumah' else tile)
                if kind=='menara' and max(abs(x),abs(z))==2 and (x+z)%2==0:
                    put(x,h+1,z,14)
                if kind=='rumah' and abs(x)<2:
                    put(x,h+1,z,6)
                    if x==0:
                        put(x,h+2,z,6)
        put(0,3,-2,14)
    return cells


class Player:
    def __init__(self, uid, name):
        self.uid, self.name = uid, name
        self.id = secrets.token_hex(5)
        self.events = deque(maxlen=512)
        self.area = ''
        self.roaming=False
        self.finds={}
        self.day=None
        self.pos = [.5,9,.5]
        self.hp = 100
        self.regen_at=None
        self.bag_revision=0
        self.next_sync=0
        self.god = uid==0
        self.freeze = False
        self.armor_mask = 15
        self.next_area = 0
        self.next_shot = self.next_chat = self.next_edit = self.next_jump = 0
        self.form = None
        self.last_build = None
        self.missile = None
        self.epoch = 0
        self.last_move = time.monotonic()
        self.yaw = 0
        self.weapon = 0

    def damage(self,amount,now):
        if amount>0:
            self.hp=max(0,self.hp-amount)
            self.regen_at=now+3 if self.hp else None

    def recover(self,now):
        if self.regen_at is None or now<self.regen_at or not self.hp:
            return
        ticks=1+int(now-self.regen_at)
        self.hp=min(100,self.hp+5*ticks)
        self.regen_at=self.regen_at+ticks if self.hp<100 else None

    def note(self, text):
        self.events.append(dict(note=text))

    def public(self):
        return [self.id,self.name,self.area,self.pos,self.hp,self.uid==0,self.yaw,self.weapon,self.armor_mask]


class World:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.players = {}
        self.chat = deque(maxlen=35)
        self.last = time.monotonic()
        self.blocks = {a:{} for a in AREAS}
        with sqlite3.connect(path) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS terrain(area TEXT, cell TEXT, tile INTEGER, PRIMARY KEY(area,cell));
            CREATE TABLE IF NOT EXISTS campaign(area TEXT PRIMARY KEY, state TEXT);
            """)
            for area,key,tile in db.execute('SELECT * FROM terrain'):
                self.blocks[area][key] = tile
            self.state = {a:{} for a in AREAS}
            for a,data in db.execute('SELECT * FROM campaign'):
                self.state[a] = json.loads(data)
            old=self.state[ROYAL]
            if old and 'cleared' not in old:
                # The old format stored ten opponents per wave and no final boss.
                base=old.get('base',0)
                done=min(base//10,ROYAL_WAVES)*ROYAL_WAVE
                if base>=18000:
                    done=ROYAL_TOTAL
                elif done<ROYAL_MONSTERS:
                    done+=sum(k!='base' and hp==0 for k,hp in old.items())*ROYAL_WAVE//10
                start=done if done==ROYAL_TOTAL else done-done%ROYAL_WAVE
                self.state[ROYAL]={'cleared':start,**{str(i):0 for i in range(start,done)}}
                db.execute('UPDATE campaign SET state=? WHERE area=?',
                           (json.dumps(self.state[ROYAL]),ROYAL))
        self.pvp = False
        self.mobs = {}
        self.respawn = {a:0 for a in AREAS}
        for a in AREAS:
            self.wave(a)

    def expire_http(self):
        now=time.monotonic()
        for key,p in list(self.players.items()):
            if getattr(p,'http_until',now)<now:
                self.players.pop(key,None)

    def poll(self,token,admin_allowed,commands):
        if not isinstance(commands,list) or len(commands)>16 or not all(isinstance(c,dict) for c in commands):
            return dict(error='Permintaan tidak valid.')
        with self.lock:
            self.expire_http()
            row=identity(self.path,token,admin_allowed)
            if not row:
                return dict(expired=True)
            now=time.monotonic()
            p=next((p for p in self.players.values() if getattr(p,'http_token',None)==token),None)
            if not p:
                p=Player(row[0],row[1] or 'Admin')
                error=self.join(p)
                if error:return dict(error=error)
                p.http_token=token
            p.http_until=now+20
            for command in commands:
                self.handle(p,command,now)
            self.step(now)
            return self.snapshot(p)

    def join(self, p):
        self.expire_http()
        if len(self.players)>=LIMIT:
            return 'Server penuh (20 pemain).'
        if any(q.uid==p.uid for q in self.players.values()):
            return 'Akun sudah aktif di tab lain. Tutup tab itu dulu.'
        with sqlite3.connect(self.path) as db:
            p.finds={(a,k):(day,n) for a,k,day,n in db.execute(
                'SELECT area,kind,day,amount FROM finds WHERE uid=? ORDER BY rowid',(p.uid,))}
        self.players[p.id] = p
        p.events.append(dict(welcome=p.id,history=list(self.chat)))
        self.travel(p,'explore')
        return ''

    def loot_update(self,p,found=None,refresh=False):
        if not refresh:
            p.bag_revision+=1
        remaining=[]
        if p.area in DUNGEONS:
            remaining=[row for row in daily_tools(p.area,p.day)
                       if (p.area,row[0]) not in p.finds]
        p.events.append(dict(remaining=remaining,found=found,bagRevision=p.bag_revision,
                             bag=[[a,k,n] for (a,k),(_,n) in p.finds.items()]))

    def collect(self,p):
        if p.area not in DUNGEONS:
            return
        for k,x,z in daily_tools(p.area,p.day):
            if math.hypot(p.pos[0]-x,p.pos[2]-z)>1.9:
                continue
            key=(p.area,k)
            if key in p.finds:
                continue
            with sqlite3.connect(self.path) as db:
                result=db.execute('INSERT OR IGNORE INTO finds VALUES(?,?,?,?,1)',
                                  (p.uid,p.area,k,p.day))
            if not result.rowcount:
                continue
            p.finds[key]=(p.day,1)
            self.loot_update(p,k)

    def travel(self,p,a,friend=None,roaming=False):
        roaming=a in DUNGEONS and (friend.roaming if friend else roaming)
        if a=='vs' and self.killed(a)==len(ORDER):
            p.note('Semua monster Vs Monster sudah dikalahkan!')
            a,friend='explore',None
        # Only a new arrival can restart a completed fight. Keep terrain and active waves.
        replay=not roaming and a in DUNGEONS and (p.area!=a or p.roaming) and self.killed(a)==(ROYAL_TOTAL if a==ROYAL else 16)
        if replay:
            with sqlite3.connect(self.path) as db:
                db.execute('DELETE FROM campaign WHERE area=?',(a,))
            self.state[a].clear()
            self.respawn[a]=0
            self.wave(a)
        p.missile=None
        p.epoch+=1
        p.area=a
        p.roaming=roaming
        if not a:
            p.events.append(dict(area='',epoch=p.epoch))
            return
        if p.hp<=0:
            p.hp=100
        p.last_move=time.monotonic()
        if friend:
            x,y,z=friend.pos
            p.pos=[round(x,2),y,round(z+2,2)]
        else:
            used=[q.pos for q in self.players.values() if q!=p and q.area==a]
            spots=[[.5,9,.5],[-.5,9,-2.5],[1.5,9,-2.5]]+[[.5+dx,9,.5+dz] for dz in (0,-2,2,4) for dx in (0,-2,2,-4,4)]
            p.pos=next((s for s in spots if all(math.dist(s,v)>1.4 for v in used)),spots[0])
        view=0
        if a=='explore' and not friend and p.pos[2]<0:
            view=math.atan2(.5-p.pos[0],p.pos[2]-.5)
        p.events.append(dict(area=a,roaming=roaming,pos=p.pos,view=view,epoch=p.epoch,blocks=self.blocks[a].copy()))

        p.day=loot_day()
        self.loot_update(p)
        if replay:
            for q in self.players.values():
                if q.area==a and not q.roaming:
                    q.note('Pertarungan dimulai lagi! Gelombang 1 dari 4.' if a==ROYAL else 'Pertarungan dimulai lagi! Gelombang 1 dari 3.')

    def royal_counts(self):
        # Completed waves are compacted. Only active HP and the offset are saved.
        state=self.state[ROYAL]
        done=state.get('cleared',0)+sum(v==0 for k,v in state.items() if k!='cleared')
        return [min(done,ROYAL_MONSTERS),int(done==ROYAL_TOTAL)]

    def killed(self,a):
        if a==ROYAL:
            return sum(self.royal_counts())
        return sum(v==0 for v in self.state[a].values())

    def wave(self,a):
        dead=self.state[a]
        self.mobs[a]={}
        if a==ROYAL:
            start=dead.setdefault('cleared',0)
            for j in range(ROYAL_WAVE):
                k=start+j
                if k>=ROYAL_TOTAL or dead.get(str(k))==0:
                    continue
                king=k==ROYAL_MONSTERS
                i=20 if king else 17+j
                angle=0 if king else (j-1)*.63
                radius=14 if king else 9
                hp=dead.get(str(k),3000 if king else 120)
                self.mobs[a][k]=[k,i,round(.5+radius*math.sin(angle),2),round(.5-radius*math.cos(angle),2),hp,'']
            return
        if a=='explore':
            # A completed legacy campaign keeps its original 17 enemies defeated.
            done=self.killed('vs')
            ids=(*range(0 if done<17 else done,len(ORDER)),*REX_SPAWNS)
        elif a=='vs':
            ids=[self.killed(a)] if self.killed(a)<len(ORDER) else []
        else:
            start=self.killed(a)//5*5
            ids=range(start,min(start+5,16))
        for k in ids:
            if str(k) in dead and dead[str(k)]==0:
                continue
            i=k if a=='explore' else ORDER[k] if a=='vs' else 20 if k==15 else 17+k%3
            if a=='explore' and k in REX_SPAWNS:
                i,x,z=REX_SPAWNS[k]
                self.mobs[a][k]=[k,i,x,z,dead.get(str(k),100+10*i),'']
                continue
            if a=='explore' and k>=17:
                # Slots 17 and 18 use distinct non-portal species IDs.
                i=ORDER[k]
                self.mobs[a][k]=[k,i,-7.5 if i==21 else 8.5,-17.5,dead.get(str(k),100+10*i),'']
                continue
            angle=k*2.4 if a=='explore' else (0,-.55,.55,-1.12,1.12)[k%5] if a in DUNGEONS else 0
            dist=15+k%4 if a=='explore' else 12
            hp=100+10*i if a=='explore' else 180+35*i if a=='vs' else 500 if i==20 else 80+30*(k//5)
            if a in REALMS and i==20:
                hp=600+100*(REALMS.index(a)%4)
            self.mobs[a][k]=[k,i,round(.5+dist*math.sin(angle),2),round(.5-dist*math.cos(angle),2),dead.get(str(k),hp),'']

    def step(self,now):
        self.expire_http()
        if now-self.last<TICK*.85:
            return
        dt=min(.25,now-self.last)
        self.last=now
        for player in self.players.values():
            player.recover(now)
            if player.missile and now>=player.missile[0]:
                _,target=player.missile
                player.missile=None
                mobs=self.mobs[player.area]
                # Check object identity so a new wave cannot inherit an old lock.
                if mobs.get(target[0]) is target:
                    nearby=[k for k,m in mobs.items() if math.hypot(m[2]-target[2],m[3]-target[3])<=12]
                    self.apply_hits(player,'hit',MISSILE,nearby,now)
        for a in AREAS:
            if self.respawn[a] and now>=self.respawn[a]:
                self.respawn[a]=0
                self.wave(a)
            team=[p for p in self.players.values() if p.area==a and p.hp and not p.roaming]
            if not team or any(p.freeze for p in team):
                continue
            for m in self.mobs[a].values():
                def distance(p):
                    return math.hypot(p.pos[0]-m[2],p.pos[2]-m[3])
                q=min(team,key=distance)
                d=distance(q)
                m[5]=q.id
                if a=='explore' and m[0] in REX_SPAWNS:
                    _,x,z=REX_SPAWNS[m[0]]
                    phase=now*.48+m[0]
                    m[2],m[3]=x+.65*math.sin(phase),z+.4*math.cos(phase)
                    continue
                if a=='explore' and m[1] in (21,22):
                    continue
                if d>26:
                    m[2],m[3]=q.pos[0]+(m[0]%5-2)*4,q.pos[2]-13
                elif (a!='explore' and d>5) or (a=='explore' and m[1]==0 and d>10):
                    speed=(1.35+.085*m[1])*dt
                    if a in REALMS:
                        if a in ('wild','hell','volcano'):speed*=1.35
                        if m[1]==20 and m[4]<=300:speed*=1.5
                    m[2]+=(q.pos[0]-m[2])*speed/d
                    m[3]+=(q.pos[2]-m[3])*speed/d
                elif a=='explore' and m[1] not in (0,8,10,11):
                    m[2]+=math.cos(now*.52+m[1])*dt*.8
                    m[3]+=math.sin(now*.52+m[1])*dt*.65

    def snapshot(self,p):
        day=loot_day()
        if day!=p.day:
            p.day=day
            self.loot_update(p)
        team=list(self.players.values())
        mobs=[[k,i,round(x,2),round(z,2),hp,target] for k,i,x,z,hp,target in self.mobs.get(p.area,{}).values()]
        events=list(p.events)
        p.events.clear()
        return dict(forms={q.id:q.form for q in team if q.form is not None},events=events,bagRevision=p.bag_revision,players=[q.public() for q in team],pvp=self.pvp,
                    mobs=[] if p.roaming else mobs,frozen=any(q.freeze and not q.roaming and q.area==p.area for q in team),
                    vs=self.killed('vs'),progress={a:self.killed(a) for a in DUNGEONS},
                    royal=self.royal_counts(),
                    slain=0 if p.area==ROYAL else sum(1<<int(k) for k,v in self.state.get(p.area,{}).items() if not v))

    def create(self,p,d,now):
        if p.uid or now<p.next_edit:
            return
        a=p.area
        if d['op']=='undoBuild':
            if not p.last_build or p.last_build[0]!=a:
                return p.note('Tidak ada bangunan terakhir di dunia ini.')
            _,before,after=p.last_build
            if any(self.blocks[a].get(k)!=v for k,v in after.items()):
                return p.note('Bangunan sudah diedit. Perubahan pemain tetap disimpan.')
            with sqlite3.connect(self.path) as db:
                db.executemany('DELETE FROM terrain WHERE area=? AND cell=?',[(a,k) for k in before])
                db.executemany('INSERT INTO terrain VALUES(?,?,?)',[(a,k,v) for k,v in before.items() if v is not None])
            for k,v in before.items():
                if v is None:
                    self.blocks[a].pop(k,None)
                else:
                    self.blocks[a][k]=v
            p.last_build=None
            for q in self.players.values():
                if q.area==a:
                    q.events.append(dict(restore=before))
            return p.note('Pembuatan terakhir dibatalkan.')
        kind,tile,origin,turn=(d.get(k) for k in ('kind','tile','origin','turn'))
        if (not isinstance(kind,str) or type(tile)!=int or not tile or tile not in BUILDABLE
                or type(turn)!=int or not 0<=turn<4 or not valid_pos(origin)
                or any(type(v)!=int for v in origin)):
            return
        dx,dz=((0,-1),(1,0),(0,1),(-1,0))[turn]
        rows=[]
        for (u,y,v),t in blueprint(kind,tile).items():
            x,z=origin[0]-dz*u+dx*v,origin[2]+dx*u+dz*v
            if (a=='explore' and (10<=math.hypot(x,z)<=14 or abs(x)<=2 and -9<=z<=0)
                    or a in DUNGEONS and -5<=x<=-1 and -9<=z<=-6):
                return p.note('Terlalu dekat dengan gerbang.')
            if self.blocks[a].get(f'{x},{origin[1]+y},{z}'):
                return p.note('Sudah ada blok pemain di sana.')
            rows.append([x,origin[1]+y,z,t])
        if rows:
            self.edit(p,rows,now,building=True)

    def edit(self,p,rows,now,building=False):
        if not isinstance(rows,list) or not 1<=len(rows)<=(160 if building else 25) or now<p.next_edit:
            return
        a=p.area
        edits={}
        for row in rows:
            if not isinstance(row,list) or len(row)!=4 or not all(type(v)==int for v in row):
                return
            x,y,z,t=row
            if not (abs(x)<10000020 and abs(z)<10000020 and 6<=y<32 and t in BUILDABLE and math.dist(p.pos,[x,y,z])<=17):
                return
            if t and a=='explore' and x==0 and -9<=z<=0 and y in range(9,13):
                p.note('Jaga jalan menuju portal tetap terbuka.')
                return
            if t and any(q.area==a and abs(q.pos[0]-x-.5)<.79 and abs(q.pos[2]-z-.5)<.79 and y<q.pos[1]+1.78 and y+1>q.pos[1] for q in self.players.values()):
                p.note('Ada pemain di sana.')
                return
            edits[f'{x},{y},{z}']=t
        if len(self.blocks[a])+len(edits)>60000:
            p.note('Penyimpanan area penuh.')
            return
        with sqlite3.connect(self.path) as db:
            db.executemany('INSERT OR REPLACE INTO terrain VALUES(?,?,?)',[(a,k,t) for k,t in edits.items()])
        if building:
            p.last_build=(a,{k:self.blocks[a].get(k) for k in edits},edits)
            p.note('Bangunan muncul di depanmu.')
        self.blocks[a].update(edits)
        for q in self.players.values():
            if q.area==a:
                q.events.append(dict(edit=edits))
        p.next_edit=now+.035

    def strike(self,p,d,now):
        a=p.area
        w=p.weapon
        op=d['op']
        if p.roaming:
            return
        if op=='vanish':
            if p.uid:
                return
        elif op=='reflect':
            if a=='explore' or now<getattr(p,'next_return',0):
                return
            p.next_return=now+.25
        elif not w or now<p.next_shot:
            return
        else:
            p.next_shot=now+DELAYS[w]*.9
        if op=='duel':
            q=self.players.get(str(d.get('id')))
            if not (self.pvp and q and q!=p and q.area==a and q.hp and not q.god and not q.roaming):
                return
            dx,dy,dz=[b-c for b,c in zip(q.pos,p.pos)]
            if math.dist(p.pos,q.pos)>RANGES[w]+.6 or dx*math.sin(p.yaw)-dz*math.cos(p.yaw)<.88*math.hypot(dx,dz):
                return
            loss=100 if not p.uid else 65 if w in (1,2,11,16) else 25
            pieces=bin(q.armor_mask).count("1")
            q.damage(loss*(8-pieces)//8,now)
            q.note('Diserang '+p.name+' • '+str(q.hp)+' HP')
            p.note(q.name+' • '+str(q.hp)+' HP')
            return
        targets=d.get('targets')
        if not isinstance(targets,list) or not targets or len(targets)>len(ORDER)+len(REX_SPAWNS) or not all(type(k)==int for k in targets):
            return
        if op!='vanish' and (op=='reflect' or w in (1,3,10,17)):
            targets=targets[:1]
        if op=='hit' and w==MISSILE:
            target=self.mobs[a].get(targets[0])
            if target and math.hypot(target[2]-p.pos[0],target[3]-p.pos[2])<=RANGES[w]:
                p.missile=(now+.6,target)
            return
        self.apply_hits(p,op,w,targets,now)

    def apply_hits(self,p,op,w,targets,now):
        a=p.area
        hit=False
        for k in set(targets):
            m=self.mobs[a].get(k)
            if not m:
                continue
            if op!='vanish' and not (op=='hit' and w==MISSILE) and math.hypot(m[2]-p.pos[0],m[3]-p.pos[2])>(36 if op=='reflect' else RANGES[w]+5):
                continue
            if op=='reflect' and m[5]!=p.id:
                continue
            hit=True
            loss=m[4] if op=='vanish' else 100 if m[1]==20 else 9 if op=='reflect' and a in DUNGEONS else 19+m[1] if op=='reflect' else m[4]
            if op=='hit' and m[1]==20:
                loss={18:300,19:500,BAZOOKA:750,ROCKET:200,MISSILE:1200}.get(w,100)
            m[4]=max(0,m[4]-loss)
            self.state[a][str(k)]=m[4]
            if not m[4]:
                del self.mobs[a][k]
        if not hit:
            return
        if a==ROYAL and not self.mobs[a]:
            self.state[a]={'cleared':self.killed(a)}
        if w==9 and op=='hit':
            p.hp=min(100,p.hp+25)
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT OR REPLACE INTO campaign VALUES(?,?)',(a,json.dumps(self.state[a])))
        if not self.mobs[a]:
            if a=='vs' and self.killed(a)==len(ORDER):
                for slot in range(len(ORDER)):
                    self.mobs['explore'].pop(slot,None)
                for q in self.players.values():
                    if q.area=='vs':
                        self.travel(q,'explore')
                        q.note('Selamat! Anda sudah mengalahkan semua monster!')
            elif a in DUNGEONS and self.killed(a)==(ROYAL_TOTAL if a==ROYAL else 16):
                for q in self.players.values():
                    if q.area==a and not q.roaming:
                        q.note('Menang! 12 monster dan Raja Mahkota dikalahkan!' if a==ROYAL else 'Boss dikalahkan! Tekan P lalu masuk lagi untuk mengulang.')
            elif a!='explore':
                self.respawn[a]=now+1.2

    def handle(self,p,d,now):
        op=d.get('op')
        if op=='inventory' and now>=p.next_sync:
            p.next_sync=now+.5
            self.loot_update(p,refresh=True)
        elif op=='chat':
            msg=d.get('text')
            if isinstance(msg,str) and msg.strip() and now>=p.next_chat:
                p.next_chat=now+.55
                line=[p.name,' '.join(msg.split())[:160]]
                if not p.uid and p.form is not None:
                    line.append(p.form)
                self.chat.append(line)
                for q in self.players.values():
                    q.events.append(dict(chat=line))
        elif op=='area' and d.get('area') in (*AREAS,'') and (
                now>=p.next_area or (p.area in DUNGEONS and d['area']=='explore')):
            p.next_area=now+.16
            self.travel(p,d['area'],roaming=d.get('roaming') is True)
        elif op=='pvp' and not p.uid:
            self.pvp=d.get('on') is True
            for q in self.players.values():
                q.note('PvP aktif!' if self.pvp else 'PvP nonaktif')
        elif op in ('follow','summon') and now>=p.next_jump:
            q=self.players.get(str(d.get('id')))
            if not q or q==p or not q.area or not q.hp:
                return p.note('Teman belum berada di dunia.')
            if op=='summon':
                if p.uid or not p.area or not p.hp:
                    return
                p.next_jump=now+.35
                p,q=q,p
            p.next_jump=now+.35
            self.travel(p,q.area,q)
            p.note('Teleport ke '+q.name)
        elif d.get('epoch')==p.epoch and p.area and p.hp:
            if op=='move':
                pos=d.get('pos')
                if not valid_pos(pos):
                    return
                dist=math.dist(pos,p.pos)
                if dist>3+(25 if p.uid else 70)*min(2,now-p.last_move) and not (p.pos[0]==pos[0] and p.pos[2]==pos[2] and pos[1]>p.pos[1]):
                    p.events.append(dict(correct=p.pos))
                    return
                p.pos=pos
                day=loot_day()
                if day!=p.day:
                    p.day=day
                    self.loot_update(p)
                self.collect(p)
                p.last_move=now
                mask=d.get('armorMask')
                p.armor_mask=mask if type(mask)==int and 0<=mask<=15 else (15 if d.get('armor') is True else 0)
                if not p.uid:
                    p.god=d.get('god') is True
                    p.freeze=d.get('freeze') is True
                w,y=d.get('weapon'),d.get('yaw')
                if type(w)==int and 0<=w<len(DELAYS):
                    p.weapon=w
                if type(y) in (float,int) and abs(y)<1e6:
                    p.yaw=y
            elif op in ('create','undoBuild') and not p.uid:
                self.create(p,d,now)
            elif op=='devour' and not p.uid and p.form is not None:
                q=self.players.get(str(d.get('id')))
                if not q or not q.uid or q.area!=p.area or not q.hp or q.god:
                    return
                dx,_,dz=[b-a for a,b in zip(p.pos,q.pos)]
                if math.dist(p.pos,q.pos)>4.5 or dx*math.sin(p.yaw)-dz*math.cos(p.yaw)<.72*math.hypot(dx,dz):
                    return p.note('Dekati pemain dan hadap ke arahnya.')
                q.damage(q.hp,now)
                q.events.append(dict(devoured=True))
                p.note('Kamu menelan '+q.name+'!')
            elif op=='morph' and not p.uid:
                form=d.get('form')
                if form is None or type(form)==int and form in FORM_IDS:
                    p.form=form
            elif op=='edit':
                self.edit(p,d.get('rows'),now)
            elif op in ('hit','reflect','duel','vanish'):
                self.strike(p,d,now)
            elif op=='hurt' and not p.god and type(d.get('amount'))==int:
                p.damage(min(75,d['amount']),now)
            elif op=='heal' and not p.uid:
                p.hp=100


def identity(path,token,local):
    with sqlite3.connect(path) as db:
        row=db.execute("""SELECT s.uid,p.name FROM sessions s LEFT JOIN players p ON s.uid=p.id
          WHERE s.token=? AND s.expires>? AND ((s.uid=0 AND ?) OR p.banned=0)""",
          (token,int(time.time()),local)).fetchone()
        return row


def connect(handler,world,digest,admin_allowed):
    # HTTPServer already consumed the request headers. Let websockets validate the upgrade.
    handler.close_connection=True
    host=handler.headers.get('Host','')
    if not host or handler.headers.get('Origin') not in ('https://'+host,'http://'+host):
        return handler.send_error(403)
    ws=ServerProtocol(max_size=4096)
    # HTTPMessage.__bytes__ folds long browser headers as if they were email.
    # Preserve HTTP field boundaries and reject embedded line breaks.
    headers=bytearray(handler.raw_requestline)
    for name,value in handler.headers.raw_items():
        if '\r' in value or '\n' in value:
            return handler.send_error(400)
        headers.extend(f'{name}: {value}\r\n'.encode('latin-1'))
    ws.receive_data(bytes(headers)+b'\r\n')
    req=ws.events_received()
    if not req:
        return handler.send_error(400)
    response=ws.accept(req[0])
    ws.send_response(response)
    sock=handler.connection
    sock.settimeout(4)

    def flush():
        for data in ws.data_to_send():
            if data:
                sock.sendall(data)

    def send(packet):
        ws.send_text(json.dumps(packet,separators=(',',':'),ensure_ascii=False).encode())
        flush()

    p=None
    try:
        flush()
        if response.status_code!=101:
            return
        start=last_input=next_tick=window=time.monotonic()
        check=start+1
        count=0
        while True:
            now=time.monotonic()
            if now-last_input>40 or (not p and now-start>5):
                break
            if p and now>=check:
                if not identity(world.path,token,admin_allowed):
                    break
                check=now+1
            if p and now>=next_tick:
                with world.lock:
                    world.step(now)
                    packet=world.snapshot(p)
                send(packet)
                next_tick=now+TICK
            if not select.select([sock],[],[],max(0,next_tick-now) if p else 1)[0]:
                continue
            buf=handler.rfile.read1(16384)
            if not buf:
                break
            ws.receive_data(buf)
            flush()
            for frame in ws.events_received():
                if frame.opcode==Opcode.CLOSE:
                    return
                if frame.opcode in (Opcode.PING,Opcode.PONG):
                    continue
                if frame.opcode!=Opcode.TEXT or not frame.fin:
                    return
                last_input=time.monotonic()
                if last_input-window>=1:
                    window,count=last_input,0
                count+=1
                if count>80:
                    return
                d=json.loads(frame.data.decode())
                if type(d)!=dict:
                    return
                if not p:
                    token=digest(str(d.get('token','')))
                    with world.lock:
                        row=identity(world.path,token,admin_allowed)
                        if not row:
                            return
                        p=Player(row[0],row[1] or 'Admin')
                        error=world.join(p)
                    if error:
                        send(dict(error=error))
                        return
                else:
                    with world.lock:
                        world.handle(p,d,last_input)
        ws.send_close(1000)
        flush()
    except (OSError,ValueError,OverflowError,RecursionError):
        pass
    finally:
        if p:
            with world.lock:
                world.players.pop(p.id,None)
