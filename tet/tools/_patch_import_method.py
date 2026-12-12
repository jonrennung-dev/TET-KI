path = r'<Projektverzeichnis>\ui\graph_window.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find _import_folder method
start = None
end = None
for i, line in enumerate(lines):
    if '    def _import_folder(self) -> None:' in line:
        start = i
    if start is not None and line.startswith('    # ---------------------------------------------------------------- Neue Handler'):
        end = i
        break

if start is None or end is None:
    print('Could not find _import_folder method boundaries')
else:
    print(f'Found _import_folder at lines {start+1}-{end}')
    
    new_method = '''    def _import_folder(self) -> None:
        """Ordnerimport mit Fortschrittsanzeige, Abbruch und Link-Erkennung."""
        dlg = ImportFolderDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        config = dlg.get_import_config()
        root_path = Path(config["root_path"])
        level = config["level"]
        excluded = config["excluded"]
        if not root_path.exists():
            return

        cluster_folders: list[Path] = []
        for p in root_path.rglob("*"):
            if not p.is_dir():
                continue
            rel = str(p.relative_to(root_path))
            if rel in excluded:
                continue
            depth = len(p.relative_to(root_path).parts)
            if depth == level:
                cluster_folders.append(p)

        if not cluster_folders:
            QMessageBox.information(self, "Import", "Keine Ordner auf der gewÃ¤hlten Ebene gefunden.")
            return

        # ZÃ¤hle alle zu verarbeitenden Dateien fÃ¼r Fortschrittsanzeige
        total_files = 0
        for folder in cluster_folders:
            for f in folder.rglob("*"):
                if f.is_file() and f.suffix.lower() in (".md", ".txt", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg"):
                    total_files += 1

        progress = ImportProgressDialog(self, total_files)
        processed = 0
        imported = 0
        skipped = 0
        link_defs: dict[str, str] = {}  # wikilink target -> card id

        for folder in cluster_folders:
            if progress.is_cancelled():
                break
            if not self.state.can_add_cluster():
                skipped += 1
                continue
            cluster = Cluster(
                id=new_id(),
                name=folder.name,
                color=CLUSTER_PALETTE[len(self.state.clusters) % len(CLUSTER_PALETTE)],
            )
            cluster.x = len(self.state.clusters) * 350 - 700
            cluster.y = 0
            self.state.add_cluster(cluster)
            cid = cluster.id
            imported += 1

            for f in sorted(folder.rglob("*")):
                if progress.is_cancelled():
                    break
                if not f.is_file():
                    continue
                if f.suffix.lower() not in (".md", ".txt", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg"):
                    continue
                processed += 1
                progress.update_progress(
                    processed,
                    f"Verarbeite: {f.relative_to(root_path)}"
                )
                try:
                    content = ""
                    if f.suffix.lower() in (".md", ".txt"):
                        content = f.read_text(encoding="utf-8", errors="ignore")
                    card = Card(
                        id=new_id(),
                        title=f.stem,
                        body=content,
                        cluster_id=cid,
                        source_path=str(f.relative_to(root_path)),
                    )
                    if f.suffix.lower() not in (".md", ".txt"):
                        card.attachments.append(str(f.relative_to(root_path)))
                    self.state.add_card(card)

                    # Interne Links erkennen: [[WikiLink]] und [Text](Ziel)
                    if f.suffix.lower() in (".md", ".txt"):
                        for m in re.finditer(r"\\[\\[([^\\]]+)\\]\\]", content):
                            link_target = m.group(1).strip()
                            link_defs[link_target] = card.id
                except Exception:
                    skipped += 1
                    continue

        # Verweise nachtrÃ¤glich auflÃ¶sen (WikiLinks auf bestehende Karten)
        for target, source_id in link_defs.items():
            for card in self.state.cards.values():
                if card.title == target and card.id != source_id:
                    link = Link(id=new_id(), source_id=source_id, target_id=card.id, relation_type="verweist_auf")
                    self.state.add_link(link)
                    break

        if not progress.is_cancelled():
            self.canvas._rebuild()
            self.cluster_sidebar.refresh()
            self._undo.push(self.state)
            QMessageBox.information(
                self, "Import abgeschlossen",
                f"{imported} Cluster importiert.\\n{processed} Dateien verarbeitet.\\n{skipped} Ã¼bersprungen/fehlgeschlagen."
            )
            self._update_status(f"Import: {imported} Cluster, {processed} Dateien")
        else:
            self.canvas._rebuild()
            self.cluster_sidebar.refresh()
            self._undo.push(self.state)
            self._update_status("Import abgebrochen")

'''

    new_lines = lines[:start] + [new_method] + lines[end:]
    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    print('_import_folder replaced with enhanced version')