from web import app
rules = sorted([r.rule for r in app.url_map.iter_rules()])
for r in rules:
    if any(k in r.lower() for k in ['conversation', 'files/import', 'pc/', 'analyze', 'command']):
        print(r)