"""Move or read a YouTrack card. Runs ON Hermes with VAULT_TOKEN from the Hermes AppRole (see tools/yt-card.sh).

  yt_card.py get TB-19
  yt_card.py state TB-19 "In Progress" ["comment"]
  yt_card.py comment TB-19 "text"
  yt_card.py tag TB-19 needs-todd ["comment"]

Prints the card id, state and HTTP status only; never the token.
"""
import json, subprocess, sys, urllib.error, urllib.request

s = json.loads(subprocess.check_output(['vault', 'kv', 'get', '-format=json', '-mount=hermes', 'youtrack/cloud']))['data']['data']
base = s['url'].rstrip('/'); base = base if base.startswith('https://') else 'https://' + base

def yt(method, path, body=None):
    r = urllib.request.Request(base + '/api' + path, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={'Authorization': 'Bearer ' + s['token'], 'Accept': 'application/json', 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            raw = x.read(); return x.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

def command(card, query, comment=None):
    body = {'query': query, 'issues': [{'idReadable': card}]}
    if comment: body['comment'] = comment
    return yt('POST', '/commands', body)[0]

op, card, *rest = sys.argv[1:]
if op == 'get':
    st = 200
elif op == 'state':
    st = command(card, 'State ' + rest[0], rest[1] if len(rest) > 1 else None)
elif op == 'tag':
    st = command(card, 'tag ' + rest[0], rest[1] if len(rest) > 1 else None)
elif op == 'comment':
    st = yt('POST', f'/issues/{card}/comments?fields=id', {'text': rest[0]})[0]
else:
    sys.exit('usage: yt_card.py get|state|comment|tag CARD ...')
gst, i = yt('GET', f'/issues/{card}?fields=idReadable,customFields(name,value(name)),tags(name)')
state = next((c['value']['name'] for c in i['customFields'] if c['name'] == 'State'), None) if gst == 200 else None
print(json.dumps({'card': card, 'op': op, 'status': st, 'state': state, 'tags': [t['name'] for t in i.get('tags', [])] if gst == 200 else None}))
sys.exit(0 if st in (200, 201) else 1)
