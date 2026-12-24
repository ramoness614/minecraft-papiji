import json
import secrets
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen, build_opener, HTTPCookieProcessor
from unittest.mock import patch
import server


class AccessTest(unittest.TestCase):
    def test_player_and_admin(self):
        with tempfile.TemporaryDirectory() as temp:
            old = server.DB, server.ADMIN_CODE
            server.DB = Path(temp) / 'test.sqlite'
            server.ADMIN_CODE = secrets.token_hex(16)
            server.init()
            try:
                self.check_endpoints()
            finally:
                server.DB, server.ADMIN_CODE = old

    def check_endpoints(self):
        def serve(owner):
            app = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
            app.owner = owner
            self.addCleanup(app.server_close)
            self.addCleanup(app.shutdown)
            threading.Thread(target=app.serve_forever, daemon=True).start()
            return f'http://127.0.0.1:{app.server_port}'

        def api(url, op, token='', opener=urlopen, **params):
            data = json.dumps(dict(op=op, token=token, **params)).encode()
            req = Request(url + '/api', data, {'Content-Type': 'application/json', 'Origin': url})
            with opener(req, timeout=4) as res:
                return json.load(res)

        owner, public = serve(True), serve(False)
        code = server.ADMIN_CODE
        for url in [owner, public]:
            page = urlopen(url).read().decode()
            self.assertNotIn(code, page)
            self.assertIn('id="playerTab"', page)
            self.assertIn('id="adminTab"', page)
            self.assertIn('Portal Pelangi', page)
        def admin(user='admin', password=code):
            return api(public, 'login', role='admin', username=user, password=password)
        with patch.object(server, 'PUBLIC_ADMIN', False):
            self.assertIn('error', admin())
        panel=str(1000+secrets.randbelow(9000))
        with patch.object(server, 'PUBLIC_ADMIN', True), patch.object(server,'PANEL_CODE',panel):
            self.assertIn('error', admin('wrong'))
            self.assertEqual(admin(password='wrong')['error'], 'masukkan kode lagi!')
            a = admin()['token']
            self.assertTrue(api(public, 'ping', a)['admin'])
            self.assertEqual(api(public, 'ping', a)['panelHint'],'Kodenya adalah '+panel)
            for wrong in ('',panel+'0',' '+panel,int(panel)):
                self.assertFalse(api(public, 'panel', a, code=wrong)['granted'])
            self.assertTrue(api(public, 'panel', a, code=panel)['granted'])
            self.assertTrue(api(public, 'panel', code=panel)['expired'])
            first = build_opener(HTTPCookieProcessor()).open
            second = build_opener(HTTPCookieProcessor()).open
            def join(client, name):
                return api(public, 'login', role='player', username=name, opener=client)
            for name in ['Admin', 'ADMIN', ' ', '<bad>', 'a'*25]:
                self.assertIn('error', join(first, name))
            guest = join(first, 'Laut')
            self.assertFalse(guest['admin'])
            self.assertNotIn('panelHint',api(public,'ping',guest['token']))
            self.assertIn('error',api(public,'panel',guest['token'],code=panel))
            self.assertNotIn('_guest', guest)
            self.assertIn('error', join(second, 'laut'))
            self.assertEqual(api(public, 'ping', guest['token'])['name'], 'Laut')
            self.assertIn('error', api(public, 'ban', guest['token'], id=1))
            uid = api(public, 'ping', a)['players'][0]['id']
            api(public, 'ban', a, id=uid)
            self.assertTrue(join(first, 'LAUT')['banned'])
            other = join(first, 'Lain')['token']
            self.assertEqual(api(public, 'ping', other)['name'], 'Lain')
            self.assertIn('token', join(first, 'L-ain'))
            self.assertTrue(join(first, 'Laut')['banned'])
            self.assertIn('error', join(second, 'Lain'))
            self.assertIn('token', join(first, 'lain'))
            self.assertTrue(join(second, 'Laut')['banned'])
            self.assertTrue(api(public, 'ping', guest['token'])['banned'])
            self.assertIn('token', join(second, 'Ombak'))
            api(public, 'unban', a, id=uid)
            self.assertIn('token', join(first, 'Laut'))
            self.assertEqual(api(public, 'ping', other)['name'], 'Lain')
            self.assertTrue(api(public, 'ping', guest['token'])['expired'])
            self.assertIn('error', join(first, 'Ombak'))
            self.assertIn('error', api(public, 'login', code=code))
            for _ in range(6):
                admin(password='wrong')
            self.assertIn('satu menit', admin()['error'])
            self.assertIn('token', join(first, 'Laut'))

    def test_legacy_cookie_switch(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(server, 'DB', Path(tmp)/'old.sqlite'):
            server.init()
            cookie = secrets.token_hex(32)
            with server.sqlite3.connect(server.DB) as db:
                db.execute('insert into players(name,secret,banned) values(?,?,1)',
                           ('Lama',server.digest('browser:'+cookie)))
            def login(name):
                return server.api(dict(op='login',role='player',username=name),False,cookie)
            self.assertIn('token',login('Baru'))
            self.assertTrue(login('Lama')['banned'])
            with server.sqlite3.connect(server.DB) as db:
                db.execute('update players set banned=0 where name=?',('Lama',))
            self.assertIn('token',login('lama'))
            self.assertIn('token',login('Baru'))
