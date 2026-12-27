import tempfile, unittest, json, threading
from pathlib import Path
from unittest.mock import patch
from websockets.sync.client import connect
import server
from multiplayer import World, Player, ORDER

class LiveTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=Path(tmp.name)/'data.sqlite'
        patcher=patch.object(server,'DB',db)
        patcher.start()
        self.addCleanup(patcher.stop)
        server.init()
        self.w=World(db)

    def test_sockets(self):
        app=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        app.world=self.w
        self.addCleanup(app.server_close)
        self.addCleanup(app.shutdown)
        threading.Thread(target=app.serve_forever,daemon=True).start()
        addr=f'127.0.0.1:{app.server_port}'
        clients=[]
        for n in range(20):
            token=server.api(dict(op='login',role='player',username='Test'+str(n)),False)['token']
            agents=(
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                'Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1',
            )
            ws=connect('ws://'+addr+'/live',origin='http://'+addr,close_timeout=.3,
                       user_agent_header=agents[n%2],additional_headers={'Cookie':'session='+'a'*120})
            self.addCleanup(ws.close)
            ws.send(json.dumps(dict(token=token)))
            clients.append(ws)
        for ws in clients:
            for _ in range(15):
                data=json.loads(ws.recv(timeout=3))
                if len(data['players'])==20:
                    break
            self.assertEqual(len(data['players']),20)
        clients[0].send(json.dumps(dict(op='chat',text='Hai')))
        for _ in range(10):
            if any(e.get('chat')==['Test0','Hai'] for e in json.loads(clients[1].recv(timeout=2))['events']):
                return
        self.fail('Chat')

    def team(self):
        self.a,self.b,self.admin=Player(1,'Laut'),Player(2,'Pasir'),Player(0,'Admin')
        for p in (self.a,self.b,self.admin):
            self.assertFalse(self.w.join(p))
        self.now=self.w.last

    def act(self,p,op,**kw):
        self.now+=2
        self.w.handle(p,dict(op=op,epoch=p.epoch,**kw),self.now)

    def test_regeneration(self):
        self.team()
        self.act(self.a,'hurt',amount=20)
        self.w.step(self.now+1)
        self.assertEqual(self.a.hp,80)
        self.act(self.a,'hurt',amount=10)
        self.w.step(self.now+2.8)
        self.assertEqual(self.a.hp,70)
        self.w.step(self.now+3)
        self.assertEqual(self.a.hp,75)
        self.w.step(self.now+5)
        self.assertEqual(self.a.hp,85)
        self.w.step(self.now+60)
        self.assertEqual(self.a.hp,100)
        self.now+=60
        self.act(self.admin,'pvp',on=True)
        self.act(self.a,'move',pos=self.a.pos,weapon=1,yaw=0)
        self.act(self.a,'duel',id=self.b.id)
        self.w.step(self.now+3)
        self.assertEqual(self.b.hp,73)
        self.now+=3
        self.act(self.b,'hurt',amount=75)
        self.w.step(self.now+90)
        self.assertEqual(self.b.hp,0)

    def test_unique_relics(self):
        import sqlite3
        from multiplayer import daily_tools, DUNGEONS
        seen=set(range(7))
        for day in range(20000,20365):
            for area in DUNGEONS:
                for kind,x,z in daily_tools(area,day):
                    self.assertNotIn(kind,seen)
                    seen.add(kind)
        with sqlite3.connect(self.w.path) as db:
            db.execute("INSERT INTO finds VALUES(1,'forest',0,20000,5)")
        with patch('multiplayer.loot_day',return_value=20000):
            self.team()
            self.act(self.a,'area',area='forest',roaming=True)
            k,x,z=next(daily_tools('forest',20000))
            self.act(self.a,'move',pos=[x,9,z])
            restored=World(self.w.path)
            user=Player(1,'Laut')
            restored.join(user)
            restored.travel(user,'forest',roaming=True)
            user.pos=[x,9,z]
            restored.collect(user)
            packet=restored.snapshot(user)['events'][-1]
            self.assertEqual(len(packet['remaining']),2)
            self.assertEqual(packet['bag'],[['forest',0,5],['forest',k,1]])

    def test_infinite_bag(self):
        from multiplayer import daily_tools, DUNGEONS
        self.team()
        for day in range(1000,1008):
            with patch('multiplayer.loot_day',return_value=day):
                for area in DUNGEONS:
                    self.act(self.a,'area',area=area,roaming=True)
                    for k,x,z in daily_tools(area,day):
                        self.act(self.a,'move',pos=[x,9,z])
                # Simulate losing the pickup response, then ask for a full copy.
                self.w.snapshot(self.a)
                rev=self.w.snapshot(self.a)['bagRevision']
                self.act(self.a,'inventory')
                event=self.w.snapshot(self.a)['events'][-1]
                self.assertEqual(event['bagRevision'],rev)
                self.assertEqual(event['bag'][-1][:2],[area,k])
        bag=event['bag']
        self.assertEqual(len({k for a,k,n in bag}),8*114)
        self.assertTrue(all(n==1 and k>=7 for a,k,n in bag))
        self.assertEqual(sum(n for a,k,n in bag),8*114)
        self.assertEqual(self.b.finds,{})
        restarted=World(self.w.path)
        user=Player(self.a.uid,'Laut')
        restarted.join(user)
        self.assertEqual(restarted.snapshot(user)['events'][-1]['bag'],bag)

    def test_rainbow_armor(self):
        self.team()
        a,b=self.a,self.b
        self.act(self.admin,'pvp',on=True)
        self.act(a,'move',pos=a.pos,weapon=1,yaw=0)
        for mask in range(16):
            b.hp=100
            self.act(b,'move',pos=b.pos,armorMask=mask)
            row=next(row for row in self.w.snapshot(a)['players'] if row[0]==b.id)
            self.assertEqual(row[-1],mask)
            self.act(a,'duel',id=b.id)
            damage=[65,56,48,40,32][bin(mask).count('1')]
            self.assertEqual(b.hp,100-damage)
        for legacy,expected in [(True,15),(False,0)]:
            self.act(b,'move',pos=b.pos,armor=legacy)
            self.assertEqual(b.armor_mask,expected)
        for bad in (16,-1,False,'15'):
            self.act(b,'move',pos=b.pos,armorMask=bad)
            self.assertEqual(b.armor_mask,0)

    def test_daily_exploration(self):
        from multiplayer import DUNGEONS, daily_tools, loot_day
        boundary=21000*86400-8*3600
        with patch('multiplayer.time.time',return_value=boundary-1):
            self.assertEqual(loot_day(),20999)
        with patch('multiplayer.time.time',return_value=boundary):
            self.team()
            for area in DUNGEONS:
                self.act(self.a,'area',area=area,roaming=True)
                self.act(self.b,'area',area=area)
                self.assertFalse(self.w.snapshot(self.a)['mobs'])
                self.assertEqual(len(self.w.snapshot(self.b)['mobs']),3 if area=='ajaib' else 5)
                self.w.step(self.now)
                self.assertTrue(all(m[5]==self.b.id for m in self.w.mobs[area].values()))
                today=list(daily_tools(area,21000))
                self.assertEqual(len(set(k for k,x,z in today)),57 if area=="ajaib" else 3)
                for k,x,z in today:
                    for _ in range(2):
                        self.act(self.a,'move',pos=[x,9,z])
                    self.assertEqual(self.a.finds[area,k],(21000,1))
                self.assertFalse(self.b.finds)
                self.assertEqual(self.w.snapshot(self.a)['events'][-1]['remaining'],[])
                self.act(self.a,'area',area='explore')
                self.assertFalse(self.a.roaming)
            restored=World(self.w.path)
            user=Player(self.a.uid,'Laut')
            restored.join(user)
            self.assertEqual(len(user.finds),114)
            restored.travel(user,'forest',roaming=True)
            self.assertEqual(restored.snapshot(user)['events'][-1]['remaining'],[])
        with patch('multiplayer.time.time',return_value=boundary+86400):
            new=restored.snapshot(user)['events'][-1]['remaining']
            self.assertEqual(len(new),3)
            self.assertFalse(any(('forest',k) in user.finds for k,x,z in new))
            self.assertEqual(len(user.finds),114)

    def test_shared_portal_blocks(self):
        from multiplayer import DUNGEONS
        self.team()
        tiles=[*range(1,11),*range(12,100)]
        rows=[[i%10-5,12,i//10-5,t] for i,t in enumerate(tiles)]
        expected={f'{x},{y},{z}':t for x,y,z,t in rows}
        for area in DUNGEONS:
            for p in (self.a,self.b):
                self.act(p,'area',area=area)
                self.assertEqual(p.area,area)
            self.b.events.clear()
            for i in range(0,len(rows),25):
                self.act(self.a,'edit',rows=rows[i:i+25])
            received={k:v for e in self.b.events for k,v in e.get('edit',{}).items()}
            self.assertEqual(received,expected)
            for invalid in (11,100,-1):
                self.act(self.a,'edit',rows=[[2,12,2,invalid]])
            self.assertEqual(self.w.blocks[area],expected)
        restored=World(self.w.path)
        for area in DUNGEONS:
            self.assertEqual(restored.blocks[area],expected)

    def test_block_chat_and_roles(self):
        self.team()
        a,b,c=self.a,self.b,self.admin
        self.act(a,'edit',rows=[[1,10,1,3]])
        self.assertIn({'edit':{'1,10,1':3}},b.events)
        self.act(b,'edit',rows=[[1,10,1,999]])
        self.act(a,'edit',rows=[[700,9,700,2]])
        self.assertEqual(World(self.w.path).blocks['explore'],{'1,10,1':3})
        self.act(a,'chat',text='<test>')
        self.assertIn({'chat':['Laut','<test>']},b.events)
        self.act(b,'pvp',on=True)
        self.assertFalse(self.w.pvp)
        self.act(a,'move',pos=a.pos,weapon=1,yaw=0,armor=True,god=True)
        self.assertFalse(a.god)
        self.act(a,'duel',id=b.id)
        self.assertEqual(b.hp,100)
        self.act(c,'pvp',on=True)
        self.act(a,'duel',id=b.id)
        self.assertEqual(b.hp,68)
        self.act(c,'pvp',on=False)
        self.act(b,'area',area='prism')
        self.act(a,'summon',id=b.id)
        self.assertEqual(b.area,'prism')
        self.act(a,'follow',id=b.id)
        self.assertEqual(a.area,'prism')
        self.act(c,'summon',id=a.id)
        self.assertEqual(a.area,'explore')
        self.act(a,'vanish',targets=[2])
        self.assertIn(2,self.w.mobs['explore'])

    def test_boss_and_persistence(self):
        self.team()
        for p in (self.a,self.b):
            self.act(p,'area',area='prism')
            self.act(p,'move',pos=p.pos,weapon=1,yaw=0)
        for k in range(15):
            self.act((self.a,self.b)[k%2],'hit',targets=[k])
            self.now+=2; self.w.step(self.now)
        self.assertEqual(self.w.mobs['prism'][15][4],500)
        for n in range(5):
            self.act((self.a,self.b)[n%2],'hit',targets=[15])
            if n<4:
                self.assertEqual(World(self.w.path).mobs['prism'][15][4],400-n*100)
        self.assertEqual(self.w.snapshot(self.b)['slain'],65535)
        self.assertFalse(World(self.w.path).mobs['prism'])

    def test_ocean_giants(self):
        self.team()
        mobs=self.w.mobs['explore']
        self.assertEqual(len(mobs),22)
        self.assertEqual([mobs[k][1:4] for k in (17,18)],[[21,-7.5,-17.5],[22,8.5,-17.5]])
        self.w.state['vs']={str(k):0 for k in range(17)}
        mobs.clear()
        self.w.wave('explore')
        self.assertEqual(list(self.w.mobs["explore"]),[17,18,19,20,21])
        self.act(self.a,'move',pos=self.a.pos,weapon=1)
        self.act(self.a,'hit',targets=[17])
        self.assertNotIn(17,World(self.w.path).mobs['explore'])

    def test_normal_rex(self):
        self.team()
        ids={23,24,25}
        for a,mobs in self.w.mobs.items():
            found={m[1] for m in mobs.values()} & ids
            self.assertEqual(found,ids if a=='explore' else set())
        self.act(self.a,'move',pos=self.a.pos,weapon=1)
        self.act(self.a,'hit',targets=[19])
        self.assertEqual({m[1] for m in World(self.w.path).mobs['explore'].values()} & ids,{24,25})
        self.assertNotIn(19,{m[0] for m in self.w.snapshot(self.b)['mobs']})

    def test_team_victory(self):
        self.team()
        for p in (self.a,self.b):
            self.act(p,'area',area='vs')
            self.act(p,'move',pos=p.pos,weapon=1)
        for k,monster in enumerate(ORDER):
            self.assertEqual(self.w.mobs['vs'][k][1],monster)
            self.act((self.a,self.b)[k%2],'hit',targets=[k])
            self.now+=2; self.w.step(self.now)
        for p in (self.a,self.b):
            self.assertEqual(p.area,'explore')
            self.assertIn({'note':'Selamat! Anda sudah mengalahkan semua monster!'},p.events)
        restart=World(self.w.path)
        self.assertEqual(set(restart.mobs['explore']),{19,20,21})
        self.assertFalse(restart.mobs['vs'])

    def test_delete_offline_only(self):
        def call(op,token='',**kw):
            return server.api(dict(op=op,token=token,**kw),True,world=self.w)
        with patch.object(server,'ADMIN_CODE','test-only'):
            admin=call('login',role='admin',username='admin',password='test-only')['token']
        player=call('login',role='player',username='Laut')['token']
        row=call('ping',admin)['players'][0]
        target={k:row[k] for k in ('id','name','version')}
        self.assertTrue(row['online'])
        self.assertIn('error',call('delete',player,**target))
        self.assertIn('error',call('delete',admin,**target))
        self.assertIn('error',call('delete',admin,id=0))
        with patch.object(server.time,'time',return_value=server.time.time()+15):
            p=Player(row['id'],'Laut')
            self.w.join(p)
            self.assertIn('error',call('delete',admin,**target))
            self.w.players.pop(p.id)
            call('ban',admin,id=row['id'])
            self.assertIn('error',call('delete',admin,**target))
            call('unban',admin,id=row['id'])
            self.assertFalse(call('ping',admin)['players'][0]['online'])
            self.assertEqual(call('delete',admin,**target)['players'],[])
            self.assertTrue(call('ping',player)['expired'])
            new=call('login',role='player',username='Laut')['token']
        with patch.object(server.time,'time',return_value=server.time.time()+40):
            self.assertIn('error',call('delete',admin,**target))
            row=call('ping',admin)['players'][0]
            self.assertEqual(call('delete',admin,**{k:row[k] for k in target})['deleted'],'Laut')
            self.assertTrue(call('ping',new)['expired'])

    def test_http_fallback(self):
        def call(op,token='',**kw):
            return server.api(dict(op=op,token=token,**kw),False,world=self.w)
        self.assertTrue(call('sync','invalid')['expired'])
        user=call('login',role='player',username='Ombak')['token']
        hello=call('sync',user)
        self.assertEqual(hello['events'][1]['area'],'explore')
        self.assertEqual(len(hello['players']),1)
        self.assertEqual(hello['players'][0][1],'Ombak')
        packet=call('sync',user,commands=[dict(op='chat',text='Halo'),dict(op='pvp',on=True)])
        self.assertFalse(packet['pvp'])
        self.assertEqual(packet['events'][0]['chat'],['Ombak','Halo'])
        call('logout',user)
        self.assertFalse(self.w.players)
        self.assertTrue(call('sync',user)['expired'])

    def test_royal_migration(self):
        import sqlite3
        for old,expected in [({'base':20,'20':0,'21':0,'22':0,'23':0},7),
                             ({'base':15000},12),({'base':18000},13)]:
            with sqlite3.connect(self.w.path) as db:
                db.execute("INSERT OR REPLACE INTO campaign VALUES('ajaib',?)",(json.dumps(old),))
            for _ in range(2):
                game=World(self.w.path)
                self.assertEqual(game.killed('ajaib'),expected)
                self.assertEqual(len(game.mobs['ajaib']),{7:2,12:1,13:0}[expected])

    def test_admin_build(self):
        self.team()
        admin=self.admin
        admin.pos=[20.5,9,20.5]
        opts=dict(origin=[20,9,15],tile=7,turn=0)
        self.act(self.a,'create',kind='rumah',origin=[4,9,4],tile=7,turn=0)
        self.assertFalse(self.w.blocks['explore'])
        for kind in ('rumah','menara','jembatan','piramida','pohon','blok'):
            with self.subTest(kind=kind):
                self.act(admin,'create',kind=kind,**opts)
                edits=self.w.blocks['explore'].copy()
                self.assertTrue(edits)
                self.assertEqual(World(self.w.path).blocks['explore'],edits)
                self.assertIn({'edit':edits},self.w.snapshot(self.a)['events'])
                self.act(self.b,'undoBuild')
                self.assertEqual(self.w.blocks['explore'],edits)
                self.act(admin,'undoBuild')
                self.assertFalse(World(self.w.path).blocks['explore'])
        self.act(admin,'create',kind='rumah',**opts)
        self.act(admin,'edit',rows=[[20,9,15,2]])
        self.act(admin,'undoBuild')
        self.assertEqual(self.w.blocks['explore']['20,9,15'],2)
        self.assertGreater(len(self.w.blocks['explore']),1)

    def test_monster_chat(self):
        self.team()
        self.act(self.a,'chat',text='Hai',form=21)
        self.assertEqual(self.w.chat[-1],['Laut','Hai'])
        self.act(self.admin,'morph',form=98)
        self.act(self.admin,'chat',text='Kita ketemu di pulau! 🐙')
        line=[self.admin.name,'Kita ketemu di pulau! 🐙',98]
        self.assertIn({'chat':line},self.b.events)
        self.act(self.admin,'morph',form=None)
        self.act(self.admin,'chat',text='Kembali')
        self.assertEqual(list(self.w.chat)[-2:],[line,[self.admin.name,'Kembali']])

    def test_monster_admin(self):
        self.team()
        a,b,admin=self.a,self.b,self.admin
        admin.pos=[0,9,0]
        a.pos=[0,9,-2]
        b.pos=[0,9,-3]
        self.act(a,'morph',form=21)
        self.assertIsNone(a.form)
        self.act(admin,'devour',id=a.id)
        self.assertEqual(a.hp,100)
        from multiplayer import FORM_IDS
        self.assertEqual(len(FORM_IDS),102)
        for form in sorted(FORM_IDS):
            self.act(admin,'morph',form=form)
            self.assertEqual(self.w.snapshot(a)['forms'],{admin.id:form})
        self.act(admin,'morph',form=102)
        self.assertEqual(admin.form,max(FORM_IDS))
        self.act(b,'devour',id=a.id)
        for pos in ([0,9,2],[0,9,-7]):
            a.pos=pos
            self.act(admin,'devour',id=a.id)
            self.assertEqual(a.hp,100)
        a.pos=[0,9,-3]
        self.act(admin,'devour',id=a.id)
        self.assertEqual((a.hp,b.hp,a.armor_mask),(0,100,15))
        self.assertIn({'devoured':True},self.w.snapshot(a)['events'])
        self.act(a,'area',area='explore')
        self.assertEqual(a.hp,100)
        self.act(admin,'morph',form=None)
        self.act(admin,'devour',id=b.id)
        self.assertEqual(b.hp,100)
        self.assertFalse(self.w.snapshot(a)['forms'])

    def test_rocket_missile(self):
        from multiplayer import ROCKET, MISSILE
        self.team()
        self.act(self.a,'area',area='ajaib')
        self.act(self.a,'move',pos=self.a.pos,weapon=MISSILE)
        mobs=self.w.mobs['ajaib']
        self.act(self.a,'hit',targets=[1])
        self.assertEqual(len(mobs),3)
        # The moving target takes its blast with it. Only its new neighbor is hit.
        mobs[1][2]=14
        self.w.step(self.now+.7)
        self.assertEqual(list(mobs),[0])
        self.act(self.a,'hit',targets=[0])
        self.w.travel(self.a,'explore')
        self.w.step(self.now+.7)
        self.assertIn(0,mobs)
        self.w.state['ajaib']={'cleared':12}
        self.w.wave('ajaib')
        self.act(self.a,'area',area='ajaib')
        boss=self.w.mobs['ajaib'][12]
        self.act(self.a,'move',pos=self.a.pos,weapon=ROCKET)
        self.act(self.a,'hit',targets=[12])
        self.assertEqual(boss[4],2800)
        self.w.handle(self.a,dict(op='hit',targets=[12],epoch=self.a.epoch),self.now+.1)
        self.assertEqual(boss[4],2800)
        self.act(self.a,'move',pos=self.a.pos,weapon=MISSILE)
        self.act(self.a,'hit',targets=[12])
        self.w.step(self.now+.3)
        self.assertEqual(boss[4],2800)
        self.w.step(self.now+.8)
        self.assertEqual(World(self.w.path).mobs['ajaib'][12][4],1600)

    def test_royal_campaign(self):
        self.team()
        a='ajaib'
        self.act(self.a,'area',area=a)
        self.act(self.a,'move',pos=self.a.pos,weapon=20)
        for wave in range(4):
            ids=list(self.w.mobs[a])
            self.assertEqual(len(ids),3)
            self.assertEqual([m[1] for m in self.w.mobs[a].values()],[17,18,19])
            if wave==0:
                self.act(self.a,'hit',targets=[ids.pop(0)])
                self.assertEqual(len(World(self.w.path).mobs[a]),2)
            self.act(self.a,'hit',targets=ids)
            self.assertEqual(self.w.royal_counts(),[(wave+1)*3,0])
            self.now+=2
            self.w.step(self.now)
        self.assertEqual(list(self.w.mobs[a]),[12])
        self.assertEqual(self.w.mobs[a][12][1],20)
        self.act(self.a,'hit',targets=[12])
        self.assertEqual(World(self.w.path).mobs[a][12][4],2250)
        for _ in range(3):
            self.act(self.a,'hit',targets=[12])
        self.assertFalse(self.w.mobs[a])
        self.assertEqual(self.w.snapshot(self.a)['royal'],[12,1])
        self.assertEqual(World(self.w.path).killed(a),13)
        self.act(self.a,'area',area='explore')
        self.act(self.a,'area',area=a,roaming=True)
        self.assertEqual(self.w.killed(a),13)
        self.act(self.a,'area',area=a)
        self.assertEqual(len(self.w.mobs[a]),3)
        self.assertEqual(self.w.killed(a),0)

    def test_portal_campaigns(self):
        from multiplayer import REALMS
        self.assertEqual(len(set(REALMS)),18)
        self.assertEqual(REALMS[16:],('stormlands','tundra'))
        self.team()
        for idx,area in enumerate(REALMS):
            with self.subTest(area=area):
                for p in (self.a,self.b):
                    self.act(p,'area',area=area)
                    self.act(p,'move',pos=p.pos,weapon=1,yaw=0)
                    self.assertEqual(p.area,area)
                self.assertEqual(self.w.snapshot(self.a)['slain'],0)
                self.act(self.a,'edit',rows=[[1,12,2,1+idx%6]])
                self.assertEqual(self.w.blocks[area]['1,12,2'],1+idx%6)
                for wave in range(3):
                    self.assertEqual(len(self.w.mobs[area]),5)
                    for k in range(wave*5,wave*5+5):
                        self.act((self.a,self.b)[k%2],'hit',targets=[k])
                    self.now+=2
                    self.w.step(self.now)
                hp=self.w.mobs[area][15][4]
                self.assertEqual(hp,600+idx%4*100)
                self.act(self.a,'hit',targets=[15])
                self.assertEqual(World(self.w.path).mobs[area][15][4],hp-100)
                for _ in range(hp//100-1):
                    self.act(self.b,'hit',targets=[15])
                self.assertEqual(self.w.snapshot(self.a)['slain'],65535)
                self.assertEqual(self.w.snapshot(self.b)['progress'][area],16)
        saved=World(self.w.path)
        for idx,area in enumerate(REALMS):
            self.assertFalse(saved.mobs[area])
            self.assertEqual(saved.blocks[area]['1,12,2'],1+idx%6)
        self.assertEqual(len(saved.mobs['prism']),5)
        self.assertFalse(saved.blocks['explore'])

    def test_return_home_from_every_portal(self):
        from multiplayer import DUNGEONS
        self.team()
        for area in DUNGEONS:
            with self.subTest(area=area):
                self.act(self.a,'area',area=area)
                self.assertEqual(self.a.area,area)
                self.a.pos=[300,10,-500]
                self.w.handle(self.a,dict(op='area',area='explore'),self.now+.01)
                self.assertEqual(self.a.area,'explore')
                self.assertLess(abs(self.a.pos[0]),6)
                self.assertLess(abs(self.a.pos[2]),6)
                self.assertEqual(self.b.area,'explore')

    def test_portal_reentry(self):
        from multiplayer import STANDARD as DUNGEONS
        self.team()
        for area in DUNGEONS:
            with self.subTest(area=area):
                self.act(self.a,'area',area=area)
                self.act(self.a,'move',pos=self.a.pos,weapon=1)
                self.act(self.a,'edit',rows=[[1,12,2,3]])
                for run in range(2):
                    self.assertEqual(self.w.snapshot(self.a)['slain'],0)
                    for k in range(15):
                        self.assertIn(k,self.w.mobs[area])
                        self.act(self.a,'hit',targets=[k])
                        self.now+=2
                        self.w.step(self.now)
                    hp=self.w.mobs[area][15][4]
                    self.act(self.a,'hit',targets=[15])
                    self.act(self.b,'area',area=area)
                    self.assertEqual(self.w.mobs[area][15][4],hp-100)
                    for _ in range(hp//100-1):
                        self.act(self.a,'hit',targets=[15])
                    self.assertEqual(self.w.snapshot(self.b)['slain'],65535)
                    self.act(self.a,'area',area=area)
                    self.assertFalse(self.w.mobs[area])
                    self.act(self.a,'area',area='explore')
                    self.act(self.a,'area',area=area)
                    self.assertEqual(len(self.w.mobs[area]),5)
                    self.assertEqual(self.w.snapshot(self.b)['slain'],0)
                    self.assertEqual(self.w.blocks[area]['1,12,2'],3)
                    self.act(self.b,'area',area='explore')
        restored=World(self.w.path)
        for area in DUNGEONS:
            self.assertEqual(len(restored.mobs[area]),5)
