import io

with io.open('core/selbst_impro.py', 'r', encoding='utf-8') as f:
    content = f.read()

start = content.find('    # Vorschlag aus wiederkehrenden Faellen')
end = content.find('def vorschlaege_laden', start)

if start >= 0 and end >= 0:
    replacement = '''    # Vorschlag aus wiederkehrenden Faellen
    for quelle, anzahl in analysen.get("fehler_nach_quelle", {}).items():
        if anzahl >= MIN_NEGATIVE_FUER_VORSCHLAG:
            vorschlag = {
                "id": f"v{time.time_ns()}_{quelle}",
                "typ": "regel",
                "prioritaet": "hoch",
                "thema": quelle,
                "text": f"Wiederkehrender Fehler in '{quelle}' ({anzahl}x protokolliert)",
                "vorschlag": f"Pruefe {quelle}-Operationen vor Ausfuehrung und handle defensiver.",
                "status": "offen",
                "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
                "analyse": analysen,
            }
            vorschlaege.append(vorschlag)

    return vorschlaege
'''
    content = content[:start] + replacement + content[end:]
    with io.open('core/selbst_impro.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed successfully')
else:
    print('Not found')
