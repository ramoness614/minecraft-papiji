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
        self.assertIn(code, urlopen(owner).read().decode())
        page = urlopen(public).read().decode()
        self.assertNotIn(code, page)
        self.assertNotIn('kodenya adalah', page)
        self.assertIn('Portal Pelangi', page)
        self.assertEqual(api(public, 'login', code=code)['error'], 'masukkan kode lagi!')
        a = api(owner, 'login', code=code)['token']
        self.assertTrue(api(public, 'ping', a)['expired'])
        invite = api(owner, 'create', a, name='Laut')['invite']
        b = api(public, 'login', code=invite)['token']
        self.assertEqual(api(public, 'ping', b)['name'], 'Laut')
        p = api(owner, 'ping', a)['players'][0]
        self.assertTrue(p['online'])
        self.assertIn('error', api(public, 'ban', b, id=p['id']))
        api(owner, 'ban', a, id=p['id'])
        self.assertTrue(api(public, 'ping', b)['banned'])
        self.assertTrue(api(public, 'login', code=invite)['banned'])
        api(owner, 'unban', a, id=p['id'])
        self.assertIn('token', api(public, 'login', code=invite))

        with patch.object(server, 'PLAY_PASSWORD', b'example-pass'):
            first = build_opener(HTTPCookieProcessor()).open
            second = build_opener(HTTPCookieProcessor()).open
            def join(client):
                return api(public, 'login', code='example-pass', opener=client)
            self.assertIn('error', api(public, 'login', code='wrong-password'))
            self.assertIn('error', api(public, 'login', code='example-pass', adminOnly=True))
            guest = join(first)
            self.assertFalse(guest['admin'])
            self.assertNotIn('_guest', guest)
            name = api(public, 'ping', guest['token'])['name']
            self.assertEqual(name, api(public, 'ping', join(first)['token'])['name'])
            other = join(second)['token']
            self.assertNotEqual(name, api(public, 'ping', other)['name'])
            uid = next(x['id'] for x in api(owner, 'ping', a)['players'] if x['name'] == name)
            api(owner, 'ban', a, id=uid)
            self.assertTrue(join(first)['banned'])
            self.assertIn('token', join(second))
            api(owner, 'unban', a, id=uid)
            self.assertIn('token', join(first))
