import json
from pathlib import Path

JSONL_PATH = r'<Projektverzeichnis>\daten\gesammelt\mein_allrounder_mix.jsonl'
OUTPUT_PATH = r'<Projektverzeichnis>\daten\gesammelt\mein_allrounder_mix_corpus.txt'

with open(JSONL_PATH, 'r', encoding='utf-8') as f:
    lines = f.readlines()

entries = []
for i, line in enumerate(lines):
    line = line.strip()
    if not line:
        continue
    obj = json.loads(line)
    prompt = obj.get('prompt', '').strip()
    completion = obj.get('completion', '').strip()
    
    # Format: prompt followed by completion, separated by a special marker
    # This format teaches the model to complete prompts
    if prompt and completion:
        entry = f"PROMPT: {prompt}\nCOMPLETION: {completion}"
    elif prompt:
        entry = f"PROMPT: {prompt}"
    elif completion:
        entry = f"COMPLETION: {completion}"
    else:
        continue
    
    entries.append(entry)
    if (i + 1) % 500 == 0:
        print(f"Verarbeitet: {i+1}/{len(lines)} Zeilen")

# Write combined corpus
combined = '\n\n'.join(entries)
Path(OUTPUT_PATH).write_text(combined, encoding='utf-8')
print(f"\nKorpus gespeichert: {OUTPUT_PATH}")
print(f"Gesamte EintrÃ¤ge: {len(entries)}")
print(f"Gesamte Zeichen: {len(combined):,}")