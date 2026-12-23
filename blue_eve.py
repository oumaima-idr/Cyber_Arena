"""CyberArena standalone Blue adapter. Place beside vm.py. Run as gami.

python3 blue_eve.py check             Local EVE snapshot without networking
python3 blue_eve.py test              Synthetic self-test, no writes to EVE
python3 blue_eve.py serve blue-web    Alternative to vm.py agent blue-web
python3 blue_eve.py fetch blue-web    Run on SOC-CTRL after mTLS setup

Use the original vm.py agent for the original simulated verifier.
"""
import argparse
import json
import socket
from pathlib import Path

EVE = Path('/var/log/suricata/eve.json')
ROLES = ('blue-web', 'blue-honey', 'blue-app')
SIDS = (1000001, 1000002, 1000003)
WINDOW = 2 * 1024 * 1024


def snapshot(path=EVE):
    # Reopen on every request to follow rotation. Ignore incomplete final records.
    with path.open('rb') as stream:
        end = stream.seek(0, 2)
        start = max(0, end - WINDOW)
        stream.seek(max(0, start - 1))
        data = stream.read(WINDOW + 1)
    if start:
        data = data.partition(b'\n')[2]
    rows = data.split(b'\n')[:-1]
    result = dict(simulation=False, source='suricata', alerts=[],
                  window_limited=bool(start), invalid=0, more=False)
    for row in reversed(rows):
        try:
            event = json.loads(row)
        except (ValueError, UnicodeError, RecursionError):
            result['invalid'] += 1
            continue
        if not isinstance(event, dict) or event.get('event_type') != 'alert':
            continue
        alert = event.get('alert')
        if not isinstance(alert, dict) or alert.get('signature_id') not in SIDS:
            continue
        if len(result['alerts']) == 5:
            result['more'] = True
            break
        item = {'sid': int(alert['signature_id'])}
        for key in ('timestamp', 'src_ip', 'dest_ip', 'proto'):
            value = event.get(key)
            if isinstance(value, str) and value.isascii() and value.isprintable():
                item[key] = value[:45]
        for key in ('src_port', 'dest_port'):
            value = event.get(key)
            if type(value) is int and 0 <= value <= 65535:
                item[key] = value
        result['alerts'].append(item)
    return result


def handler(original, path=EVE):
    def handle(name, request):
        # Keep the repository's request validation and role restrictions.
        reply = original(name, request)
        if ('result' in reply and name in ROLES
                and request.get('method') == 'get_alerts'):
            try:
                reply['result'] = snapshot(path)
            except OSError:
                del reply['result']
                reply['error'] = {'code': -32001, 'message': 'EVE unavailable'}
        return reply
    return handle


def test():
    import tempfile
    import agent
    import common
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'fixture.json'
        handle = handler(agent.traiter, path)
        req = dict(jsonrpc='2.0', id='x'*64, method='get_alerts', params={})
        def ask(**changes):
            return handle('blue-web', {**req, **changes})
        assert ask()['error']['code'] == -32001
        path.write_text('{"event_type":"ssh"}\n{"event_type":"stats"}\n')
        assert ask()['result']['alerts'] == []
        with path.open('a') as out:
            for sid in [*SIDS]*2 + [9]:
                print(json.dumps(dict(event_type='alert', alert=dict(signature_id=sid),
                                      src_ip='172.16.10.254', dest_port=8080,
                                      payload='private')), file=out)
            out.write('invalid\n{"partial":')
        reply = ask()
        r = reply['result']
        assert [a['sid'] for a in r['alerts']] == [1000003,1000002,1000001,1000003,1000002]
        assert r['more'] and not r['simulation'] and r['invalid'] == 1
        assert 'private' not in json.dumps(reply)
        assert ask(method='status')['result']['status'] == 'OK'
        assert 'error' in ask(params={'path': '/other'})
        assert 'error' in handle('red-kali', req)
        a, b = socket.socketpair()
        with a, b:
            common.envoyer(a, reply)
            assert common.recevoir(b) == reply
    print('PASS - synthetic EVE and local RPC serialization')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode', choices=['check','test','serve','fetch'])
    cli.add_argument('name', nargs='?', choices=ROLES)
    args = cli.parse_args()
    if bool(args.name) != (args.mode in ('serve','fetch')):
        cli.error('Specify a Blue name only for serve or fetch')
    if args.mode == 'test':
        return test()
    if args.mode == 'check':
        print(socket.gethostname())
        result = snapshot()
    else:
        import common
        common.mode_vm()
        if args.mode == 'serve':
            import agent
            snapshot()
            agent.traiter = handler(agent.traiter)
            return agent.servir(args.name)
        from rpc_cli import appeler
        reply = appeler(args.name, 'get_alerts', {})
        if 'error' in reply:
            raise SystemExit(str(reply['error']))
        result = reply['result']
        if result.get('simulation') is not False or result.get('source') != 'suricata':
            raise SystemExit('Expected a live Blue adapter. Check the agent launch command.')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
