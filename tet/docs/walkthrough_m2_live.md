# Walkthrough M2 – Live-Sammlung und Offline-Nachweis

Datum: 2026-10-16

## Datenschutz, Reihenfolge und Commits

- Vor Netzwerkzugriff wurde `.gitignore` für `config/settings.json`, `daten/gesammelt_test/` und `engine_daten/synthetische_daten_gui.json` geprüft.
- `git ls-files -- config/settings.json` war leer; die private Datei war nicht getrackt. `git rm --cached` war nicht nötig. Keine Settings-Datei wurde committet.
- Im Bericht ist der Kontakt ausschließlich maskiert: `x***@domain.de`. Der Kontaktwert wurde weder geloggt noch in Commit-Texten verwendet.
- Der Vorbereitungsstand einschließlich Stufe A wurde zuerst als `f4b4bfd` (`Stufe A: Quellen prüfen und Sammler vorbereiten`) committet. Die nachträglich geänderte `config/settings.example.json` blieb ungestaged und außerhalb aller Commits.
- Stufe B ist separat nach diesem Walkthrough committet. `eval/baseline.json`, `eval/baseline_v2.json` und `eval/baseline_v2b.json` wurden nicht verändert.

## Stufe A – Quellenprüfung

Die 14 schon konfigurierten zusätzlichen URLs wurden per HEAD geprüft. Alle antworteten HTTP 200. `wiki_reinforcement_learning` (Nr. 7) antwortete direkt, ohne Weiterleitung.

| Quellen-ID | HEAD |
|---|---:|
| `wiki_deep_learning` | 200 |
| `wiki_reinforcement_learning` | 200, kein Redirect |
| `wiki_convolutional_neural_network` | 200 |
| `wiki_computerlinguistik` | 200 |
| `wiki_informatik` | 200 |
| `wiki_betriebssystem` | 200 |
| `wiki_algorithmus` | 200 |
| `wiki_datenbank` | 200 |
| `wiki_kryptographie` | 200 |
| `wiki_internet` | 200 |
| `wiki_sonnensystem` | 200 |
| `wiki_dna` | 200 |
| `wiki_relativitaetstheorie` | 200 |
| `wiki_photosynthese` | 200 |

Der fehlende Nr.-10-Pfad `Generative_Adversarial_Network` antwortete HTTP 404. Er steht in `config/sources.json` mit `aktiv: false`, nicht gelöscht. Die Datei enthält nun 20 Quellen, 19 aktiv.

## Stufe B – Lauf

Es wurde genau ein Collector-Aufruf für die fünf Original-IDs ausgeführt. Der Wrapper zählte genau fünf `fetch_url`-Aufrufe, je einen für `wiki_kuenstliche_intelligenz`, `wiki_maschinelles_lernen`, `wiki_neuronales_netz`, `wiki_python` und `wiki_transformer`. Robots-Prüfung, TET-User-Agent (Kontakt maskiert), Host-Rate-Limit von mindestens zwei Sekunden und 10-s-Timeout liefen über die Pipeline. Es gab keine Wiederholung und keine HTTP-Fehler; alle fünf Quellen endeten mit Status `fertig`.

`daten/gesammelt/` existierte vor und nach dem Lauf nicht. Alle Laufdaten liegen unter `daten/gesammelt_test/`: ursprüngliches JSONL `wissen_gesammelt.jsonl`, Roh-HTML in `roh/`, Dedup-Cache `.seen_hashes.json`, `run_report.json`, Offline-Audit und isolierte Nachher-/Retrieval-Artefakte. `wissen_gesammelt_nachher.jsonl` wurde ausschließlich offline aus denselben fünf Rohdateien nach dem Parser-Fix erzeugt.

Die Datensatz-Zeitstempel reichen von 13:10:45.160706 bis 13:10:53.349612; die gemessene Spanne zwischen erstem und letztem JSONL-Eintrag beträgt 8,189 s. Die Dateizeitstempel der ersten und letzten Rohdatei liegen 8,237 s auseinander. Das ist die gemessene Schreibspanne; eine zusätzliche Prozess-Start-/Endzeit wurde nicht separat erfasst.

| Quellen-ID | Gespeichert | Verworfen: zu kurz | Verworfen: Sprache | Duplikat | HTTP-Fehler |
|---|---:|---:|---:|---:|---:|
| `wiki_kuenstliche_intelligenz` | 168 | 10 | 2 | 0 | 0 |
| `wiki_maschinelles_lernen` | 79 | 2 | 1 | 0 | 0 |
| `wiki_neuronales_netz` | 63 | 12 | 11 | 0 | 0 |
| `wiki_python` | 76 | 1 | 1 | 0 | 0 |
| `wiki_transformer` | 51 | 0 | 3 | 0 | 0 |
| **Summe** | **437** | **25** | **18** | **0** | **0** |

Verwerfungsbeispiele je Quelle und Grund (wenn weniger als drei Absätze verworfen wurden, sind alle verfügbaren Beispiele aufgeführt):

- `wiki_kuenstliche_intelligenz`, zu kurz: „Definitionen und Kategorien Künstlicher Intelligenz“; „Definitionskategorien nach Russell und Norvig“; „Künstliche neuronale Netze und Deep Learning;“. Sprache: „Umgebungsdaten wahrzunehmen, d. h. auf Stimuli zu reagieren“; „Warnung vor Gefahren durch autonome und KI-gestützte Waffen“. Duplikate: keine.
- `wiki_maschinelles_lernen`, zu kurz: „1959 erfolgten Arbeiten zu dem Spiel Dame.[7]“; „Data-Mining und Knowledge Discovery in Databases“. Sprache: „Transformer-Technik führte ab 2018 zum Aufkommen der großen Sprachmodelle (LLM), darunter Bidirectional Encoder Representations from Transformers (BERT) und Generativer vortrainierter Transformer (GPT).“ Duplikate: keine.
- `wiki_neuronales_netz`, zu kurz: „Medizinische Diagnostik, Epidemiologie und Biometrie“; „Vorhersage von Zufalls- oder Pseudozufalls-Zahlen“; „Entschlüsseln von verschlüsselten Texten“. Sprache: „Modifikation von Aktivierungs-, Propagierungs- oder Ausgabefunktion“; „Neue Erfolge in Mustererkennungswettbewerben seit 2009“; „Die hinterste Schicht des Netzes, deren Neuronenausgaben meist als einzige außerhalb des Netzes sichtbar sind, wird Ausgabeschicht (englisch output layer) genannt. Davorliegende Schichten werden entsprechend als versteckte Schicht (englisch“ (Beispiel auf 240 Zeichen begrenzt). Duplikate: keine.
- `wiki_python`, zu kurz: „if … elif … else für bedingte Verzweigungen“. Sprache: „Weil in Python Funktionen als Argumente auftreten dürfen, kann man auch ausgeklügeltere Konstruktionen ausdrücken, wie den Continuation-Passing Style.“ Duplikate: keine.
- `wiki_transformer`, zu kurz: keine. Sprache: „Links: Kodierer mit Normalisierung am Ende jeder Teilschicht (Post-LN). Rechts: Kodierer mit Normalisierung am Anfang jeder Teilschicht (Pre-LN).“; „Links: Dekodierer mit Normalisierung am Ende jeder Teilschicht (Post-LN). Rechts: Dekodierer mit Normalisierung am Anfang jeder Teilschicht (Pre-LN).“; „Das Verfahren zur Berechnung von a t t e n t i o n ( Q , K , V ) {\displaystyle \mathrm {attention} (Q,K,V)} ist wie folgt:“. Duplikate: keine.

Fünf gespeicherte Beispieldatensätze, je einer pro Quelle (Text auf die ersten 150 Zeichen gekürzt):

| Quelle | Datum | Lizenz | Textanfang |
|---|---|---|---|
| `https://de.wikipedia.org/wiki/K%C3%BCnstliche_Intelligenz` | `2026-10-16T13:10:45.160706` | CC BY-SA 4.0 | Künstliche Intelligenz (kurz KI, englisch artificial intelligence, kurz AI) ist ein Forschungs- und Anwendungsgebiet der Informatik. Es handelt sich d |
| `https://de.wikipedia.org/wiki/Maschinelles_Lernen` | `2026-10-16T13:10:46.696923` | CC BY-SA 4.0 | Maschinelles Lernen (ML) entwickelt, untersucht und verwendet statistische Algorithmen, auch Lernalgorithmen genannt.[2] Solche Algorithmen können ler |
| `https://de.wikipedia.org/wiki/K%C3%BCnstliches_neuronales_Netz` | `2026-10-16T13:10:48.666282` | CC BY-SA 4.0 | Künstliche neuronale Netze, auch künstliche neuronale Netzwerke, kurz: KNN (englisch artificial neural network, ANN), sind Netze aus künstlichen Neuro |
| `https://de.wikipedia.org/wiki/Python_(Programmiersprache)` | `2026-10-16T13:10:50.779924` | CC BY-SA 4.0 | Python ([.mw-parser-output .IPA a{text-decoration:none}ˈpʰaɪθn̩], [ˈpʰaɪθɑn], auf Deutsch auch [ˈpʰyːtɔn]) ist eine universell nutzbare, üblicherweise |
| `https://de.wikipedia.org/wiki/Transformer_(Maschinelles_Lernen)` | `2026-10-16T13:10:53.329038` | CC BY-SA 4.0 | Ein Transformer ist eine von Google[1] weiterentwickelte Deep Learning (DL)-Architektur, die einen sogenannten „Aufmerksamkeitsmechanismus“ (englisch  |

## Canonical-URLs

Aus den gespeicherten Rohdateien gelesen; keine URL wich von der Anfrage ab.

| Quellen-ID | Angefragt | `link rel="canonical"` | Abweichung |
|---|---|---|---|
| `wiki_kuenstliche_intelligenz` | `https://de.wikipedia.org/wiki/K%C3%BCnstliche_Intelligenz` | `https://de.wikipedia.org/wiki/K%C3%BCnstliche_Intelligenz` | nein |
| `wiki_maschinelles_lernen` | `https://de.wikipedia.org/wiki/Maschinelles_Lernen` | `https://de.wikipedia.org/wiki/Maschinelles_Lernen` | nein |
| `wiki_neuronales_netz` | `https://de.wikipedia.org/wiki/K%C3%BCnstliches_neuronales_Netz` | `https://de.wikipedia.org/wiki/K%C3%BCnstliches_neuronales_Netz` | nein |
| `wiki_python` | `https://de.wikipedia.org/wiki/Python_(Programmiersprache)` | `https://de.wikipedia.org/wiki/Python_(Programmiersprache)` | nein |
| `wiki_transformer` | `https://de.wikipedia.org/wiki/Transformer_(Maschinelles_Lernen)` | `https://de.wikipedia.org/wiki/Transformer_(Maschinelles_Lernen)` | nein |

## Extraktor – Vorher/Nachher auf denselben Rohdateien

Vorher ist der Parser aus `git show 8008203:sammler/pipeline.py`; Nachher ist der Stand nach Regressionstest mit Original-Markup. Die Werte sind pro Seite und zählen die seitenübergreifende Deduplizierung in Quellenreihenfolge. Fehlergrund-Reihenfolge: zu kurz / Sprache / Duplikat.

| Quelle | Vorher gespeichert | Vorher verworfen | Nachher gespeichert | Nachher verworfen |
|---|---:|---:|---:|---:|
| `wiki_kuenstliche_intelligenz` | 7 | 0 / 0 / 0 | 168 | 10 / 2 / 0 |
| `wiki_maschinelles_lernen` | 26 | 1 / 0 / 0 | 79 | 2 / 1 / 0 |
| `wiki_neuronales_netz` | 17 | 0 / 1 / 0 | 63 | 12 / 11 / 0 |
| `wiki_python` | 17 | 0 / 0 / 0 | 76 | 1 / 1 / 0 |
| `wiki_transformer` | 25 | 0 / 0 / 0 | 51 | 0 / 3 / 0 |
| **Summe** | **92** | **1 / 1 / 0** | **437** | **25 / 18 / 0** |

Die Stichprobe des ursprünglichen Live-JSONL zeigte Inline-Zitate als `[n]` und beim Python-Artikel das Template-Styles-Fragment `.mw-parser-output .IPA a{text-decoration:none}`. Das Rohmarkup verwendet `<sup class="mw-ref reference">` und `<style>`-Daten. Der Fehler war, dass `handle_data` trotz gesetzter Skip-Tiefe weiter Text annahm. Der Parser verwirft jetzt Datentext innerhalb übersprungener Elemente und schließt `reference`/`mw-ref`-Elemente aus. Ein Test bildet genau diese HTML-Formen aus den Rohdateien ab.

Nachher wurden dieselben fünf Rohdateien offline erneut verarbeitet. Es entstanden 437 Absätze, dieselbe Zahl wie beim Lauf; im Nachher-JSONL gibt es keine Inline-Zitationsmarker `[n]` und kein `.mw-parser-output`-CSS. Die IPA-Aussprache bleibt normaler Inhalt.

### Stichprobe: je zehn ursprüngliche gespeicherte Absätze

Je Text sind exakt die ersten 150 Zeichen des ursprünglichen Lauf-JSONL aufgeführt. „Zitat“ bezeichnet sichtbare `[n]`-Marker im Ausschnitt, „Fragment“ das Template-CSS. Navigation und Bearbeiten-Hinweise traten in diesen Ausschnitten nicht auf. Ein „Siehe auch“-Verweis im Fließtext ist separat markiert und kein Referenzabschnitt.

**Künstliche Intelligenz**

| Nr. | Erste 150 Zeichen | Befund |
|---:|---|---|
| 1 | Künstliche Intelligenz (kurz KI, englisch artificial intelligence, kurz AI) ist ein Forschungs- und Anwendungsgebiet der Informatik. Es handelt sich d | Keine Auffälligkeit |
| 2 | Historisch ist der Begriff nicht einheitlich definiert, sondern kann sich einerseits auf „Intelligenz“ im Sinne der Nachbildung menschlichen Verhalten | Keine Auffälligkeit |
| 3 | Im Laufe der Zeit haben sich innerhalb der KI-Forschung zahlreiche Teilgebiete und Methoden herausgebildet. Zudem wird unterschieden, welche Probleme  | Keine Auffälligkeit |
| 4 | Die angewandte Informatik befasst sich damit, wie solche Systeme entwickelt und umgesetzt werden können. Beispiele dafür sind Multiagentensysteme, Exp | Keine Auffälligkeit |
| 5 | Der Begriff artificial intelligence (künstliche Intelligenz) wurde 1955 vom US-amerikanischen Informatiker John McCarthy im Rahmen eines Förderantrags | Keine Auffälligkeit |
| 6 | Die Wahl des Begriffs „Künstliche Intelligenz“ wurde im Lauf der Zeit verschiedentlich diskutiert. Der Computerpionier Douglas Engelbart zog bereits 1 | Keine Auffälligkeit |
| 7 | Künstliche neuronale Netze (KNN) im Sinne von Warren McCulloch und Walter Pitts (1943),[6] Alan Turings Überlegungen zur maschinellen Intelligenz (sie | Zitat `[6]` sichtbar |
| 8 | Der Begriff der künstlichen Intelligenz wird in der Forschung anhand unterschiedlicher Kriterien und Zielvorstellungen definiert. Je nach Sichtweise w | Keine Auffälligkeit |
| 9 | Stuart J. Russell und Peter Norvig unterscheiden in ihrem Standardwerk Künstliche Intelligenz: Ein moderner Ansatz die verschiedenen Ansätze und Auspr | Keine Auffälligkeit |
| 10 | Diese vier Kategorien lassen sich anhand zweier Dimensionen einordnen: Eine Achse stellt den symbolischen bzw. logikbasierten Ansatz dem heuristischen | Keine Auffälligkeit |

**Maschinelles Lernen**

| Nr. | Erste 150 Zeichen | Befund |
|---:|---|---|
| 1 | Maschinelles Lernen (ML) entwickelt, untersucht und verwendet statistische Algorithmen, auch Lernalgorithmen genannt.[2] Solche Algorithmen können ler | Zitat `[2]` sichtbar |
| 2 | Ein Lernalgorithmus bildet vorgegebene Beispieldaten auf ein mathematisches Modell ab. Dabei passt der Lernalgorithmus das Modell so an, dass es von d | Keine Auffälligkeit |
| 3 | Aus dem weiten Spektrum möglicher Anwendungen seien hier genannt: Spamfilter, automatisierte Diagnoseverfahren, Erkennung von Kreditkartenbetrug, Akt | Keine Auffälligkeit |
| 4 | Allgemein formuliert lernt ein Lernalgorithmus beim Training aus den Beispieldaten eine Funktion, die auch für neue, nicht zuvor gelernte Dateneingabe | Keine Auffälligkeit |
| 5 | Am häufigsten wird das überwachte Lernen eingesetzt. Dabei werden Vorgaben in Form von korrekten Ausgabewerten oder Rückmeldungen zur Verfügung gestel | Keine Auffälligkeit |
| 6 | Dieser Abschnitt gibt einen kurzen Überblick über wichtige Ereignisse und Meilensteine. Siehe auch[5] | Inline-Querverweis „Siehe auch“ und Zitat `[5]`; kein Navigationsblock |
| 7 | Im Jahre 1943 beschrieben Warren McCulloch und Walter Pitts ein Modell für ein künstliches Neuron, das später als McCulloch-Pitts-Zelle bekannt wurde. | Keine Auffälligkeit |
| 8 | 1957 publizierte Frank Rosenblatt das Perzeptron-Modell, das aus einer einzelnen Schicht von künstlichen Neuronen besteht.[1] | Zitat `[1]` sichtbar |
| 9 | In den 1960er Jahren wurden Algorithmen für Bayessche Netze entwickelt.[4] Bayessche Netze können beispielsweise vorhersagen, mit welcher Wahrscheinli | Zitat `[4]` sichtbar |
| 10 | 1969 wiesen Marvin Minsky und Seymour Papert nach, dass man mit Netzen, die nur aus einer Schicht von künstlichen Neuronen bestehen, nicht jede gegebe | Keine Auffälligkeit |

**Neuronales Netz**

| Nr. | Erste 150 Zeichen | Befund |
|---:|---|---|
| 1 | Künstliche neuronale Netze, auch künstliche neuronale Netzwerke, kurz: KNN (englisch artificial neural network, ANN), sind Netze aus künstlichen Neuro | Keine Auffälligkeit |
| 2 | KNN werden beim maschinellen Lernen eingesetzt. Damit können spezielle Probleme mittels Computern gelöst werden, die zu kompliziert sind, um sie mit R | Keine Auffälligkeit |
| 3 | KNN bilden die Basis für Deep Learning, das ab etwa 2006 erhebliche Fortschritte bei der Analyse von großen Datenmengen erlaubte. Erfolgreiche Anwendu | Keine Auffälligkeit |
| 4 | KNNs sind Forschungsgegenstand sowohl des Maschinellen Lernens/Deep Learnings, das ein Teilbereich der künstlichen Intelligenz (KI) ist, als auch der  | Keine Auffälligkeit |
| 5 | KNN werden beim maschinellen Lernen eingesetzt. Damit können Computer Probleme lösen, die zu kompliziert sind, um sie mit Regeln zu beschreiben, zu de | Keine Auffälligkeit |
| 6 | KNN wurden von den Netzwerken inspiriert, die biologische Neuronen in Gehirnen bilden. Biologische Neuronen sind miteinander vernetzt und in Schichten | Keine Auffälligkeit |
| 7 | Ein KNN wird von künstlichen Neuronen gebildet. Künstliche Neuronen bilden ausgewählte Eigenschaften von biologischen Neuronen mit mathematischen Mitt | Keine Auffälligkeit |
| 8 | In der Regel besteht ein KNN aus mehreren Schichten von künstlichen Neuronen. Die Signale wandern von der ersten Schicht (der Eingabeschicht) zur letz | Keine Auffälligkeit |
| 9 | Zu Beginn des Trainings stehen alle Schwellenwerte und Gewichte auf Zufallswerten. Während des Trainings passt ein Algorithmus schrittweise Schwellenw | Keine Auffälligkeit |
| 10 | Das Erstellen eines geeigneten Trainingsdatensatzes kann sehr schwierig sein, da man verhindern muss, dass die Daten Muster aufweisen, die das Netz ni | Keine Auffälligkeit |

**Python**

| Nr. | Erste 150 Zeichen | Befund |
|---:|---|---|
| 1 | Python ([.mw-parser-output .IPA a{text-decoration:none}ˈpʰaɪθn̩], [ˈpʰaɪθɑn], auf Deutsch auch [ˈpʰyːtɔn]) ist eine universell nutzbare, üblicherweise | Fragment: Template-CSS vor IPA-Aussprache; im Nachher entfernt |
| 2 | Python unterstützt mehrere Programmierparadigmen, z. B. die objektorientierte, die aspektorientierte und die funktionale Programmierung. Ferner bietet | Keine Auffälligkeit |
| 3 | Die Sprache wurde Anfang der 1990er Jahre von Guido van Rossum am Centrum Wiskunde & Informatica in Amsterdam als Nachfolger für die Programmier-Lehrs | Keine Auffälligkeit |
| 4 | Der Name geht nicht, wie das Logo vermuten lässt, auf die gleichnamige Schlangengattung Python zurück, sondern bezog sich ursprünglich auf die englisc | Keine Auffälligkeit |
| 5 | Python 2.0 erschien am 16. Oktober 2000. Neue Funktionen umfassten eine voll funktionsfähige Garbage Collection (automatische Speicherbereinigung) und | Keine Auffälligkeit |
| 6 | Python 3.0 (auch Python 3000) erschien am 3. Dezember 2008 nach längerer Entwicklungszeit. Es beinhaltete einige tiefgreifende Änderungen an der Sprac | Keine Auffälligkeit |
| 7 | Python wurde mit dem Ziel größter Einfachheit und Übersichtlichkeit entworfen. Dies wird vor allem durch zwei Maßnahmen erreicht. Zum einen kommt die  | Keine Auffälligkeit |
| 8 | Van Rossum legte bei der Entwicklung großen Wert auf eine Standardbibliothek, die überschaubar und leicht erweiterbar ist. Dies war Ergebnis seiner sc | Keine Auffälligkeit |
| 9 | Python ist eine Multiparadigmensprache. Das bedeutet, Python zwingt den Programmierer nicht zu einem einzigen Programmierstil, sondern erlaubt, das fü | Keine Auffälligkeit |
| 10 | Python besitzt eine größere Anzahl von grundlegenden Datentypen. Neben der herkömmlichen Arithmetik unterstützt es transparent auch beliebig große Gan | Keine Auffälligkeit |

**Transformer**

| Nr. | Erste 150 Zeichen | Befund |
|---:|---|---|
| 1 | Ein Transformer ist eine von Google[1] weiterentwickelte Deep Learning (DL)-Architektur, die einen sogenannten „Aufmerksamkeitsmechanismus“ (englisch  | Zitat `[1]` sichtbar |
| 2 | Im Anwendungsfall der maschinellen Übersetzung, wird Text durch Worteinbettung (Embedding) in numerische Darstellungen in Form von Vektoren umgewandel | Keine Auffälligkeit |
| 3 | Transformer wurden 2017 im Rahmen der Neural Information Processing Systems-Konferenz (NeuIPS) von Google-Mitarbeitern[9] vorgestellt und wenig später | Zitat `[9]` sichtbar |
| 4 | Bei der Verarbeitung natürlicher Sprache (NLP) wurden vor der Einführung des Transformers rekurrente Modelle (RNN) wie Long Short-Term Memory (LSTM),  | Keine Auffälligkeit |
| 5 | Man spricht als Teil der Transformer auch von dem „Aufmerksamkeitsmechanismus“ (englisch attention). Sie wurden bereits 2015 im Kontext der maschinell | Keine Auffälligkeit |
| 6 | Das Konzept des Transformer soll menschliche kognitive Aufmerksamkeit mathematisch nachahmen und die wesentlichen Sinnzusammenhänge in einem gegebenen | Keine Auffälligkeit |
| 7 | „Weiche“ Gewichte können sich im Gegensatz zu (vor)trainierten „harten“ Gewichten, die fix sind und keine Anpassung an wechselnden Kontext erlauben, b | Keine Auffälligkeit |
| 8 | Bekannte Beispiele für Transformer-Modelle sind der Bidirectional Encoder Representations from Transformers (BERT)[16][17] und die Generativen vortrai | Zitate `[16][17]` sichtbar |
| 9 | Seitdem die Technik (Transformer) bekannt wurde, haben viele andere ML/DL-Modelle auch auf Transformer gesetzt, z. B. AlphaFold. Siehe dazu auch die L | Keine Auffälligkeit |
| 10 | Ein Transformer besteht in seiner ursprünglich vorgestellten Form im Wesentlichen aus in Serie geschalteten Kodierern (Encoder) und in Serie geschalte | Keine Auffälligkeit |

## Retrieval-Beweis

Das Vektorgedächtnis wurde isoliert mit `GESAMMELT_DATEI` auf `daten/gesammelt_test/wissen_gesammelt_nachher.jsonl` indiziert. Die übrigen Wissenspfade zeigten auf nicht vorhandene Dateien unter dem Testverzeichnis. Nach der Prüfung wurden Pfade und globaler Singleton im `finally` wiederhergestellt.

| Frage | Passender Treffer | Quelle | Score |
|---|---|---|---:|
| Was ist künstliche Intelligenz als Forschungs- und Anwendungsgebiet der Informatik? | „Künstliche Intelligenz ... ist ein Forschungs- und Anwendungsgebiet der Informatik.“ | `https://de.wikipedia.org/wiki/K%C3%BCnstliche_Intelligenz` | 0.6220 |
| Wie lernt ein Lernalgorithmus aus Beispieldaten und passt ein Modell an? | „Ein Lernalgorithmus bildet vorgegebene Beispieldaten auf ein mathematisches Modell ab.“ | `https://de.wikipedia.org/wiki/Maschinelles_Lernen` | 0.6526 |
| Welche Schichten und Neuronen bilden ein künstliches neuronales Netz? | „In der Regel besteht ein KNN aus mehreren Schichten von künstlichen Neuronen.“ | `https://de.wikipedia.org/wiki/K%C3%BCnstliches_neuronales_Netz` | 0.5201 |
| Welche Programmierparadigmen unterstützt Python und wie ist es typisiert? | „Python unterstützt mehrere Programmierparadigmen ... Ferner bietet es eine dynamische Typisierung.“ | `https://de.wikipedia.org/wiki/Python_(Programmiersprache)` | 0.5306 |
| Wie verwendet der Transformer Aufmerksamkeit und Vektoren bei der Textverarbeitung? | „... wird Text durch Worteinbettung (Embedding) in numerische Darstellungen in Form von Vektoren umgewandelt ...“ | `https://de.wikipedia.org/wiki/Transformer_(Maschinelles_Lernen)` | 0.4376 |

Die Ausgabe mit Quellenhinweis über `tet_core` bleibt M4a und wurde nicht umgesetzt.

## Evaluation

`eval/fragen_de_v2_live.json` enthält 15 Fälle in `gesammelt_fixture`, jeweils mit Absatztext, Quell-URL und mindestens zwei erwarteten Stichwörtern. Der Eval-Runner unterstützt dafür `--v2 --fragen-datei <dateiname>` und begrenzt die Auswahl auf JSON-Dateinamen innerhalb von `eval/`.

Finaler Lauf: `eval/laeufe/20261016_131841_873000_v2.json` – 15/15 Treffer (100 %), keine Fehlfälle. Vorherige Prompt-Iterationen erreichten 14/15 und blieben als einzelne Laufberichte erhalten. Der offizielle Runner berechnete außerdem Validierungsverlust 4.3368 und Perplexity 76.46 auf `tet_medium.pt`; dies ist kein Vergleich gegen eine Baseline.

## Verifikation

- `py -3.13 -m pytest tests -q`: 92 passed, 4 subtests passed.
- `py -3.13 -m pytest tests/test_sammler.py -q`: 23 passed nach dem Extraktor-Regressionsfix.
- `py -3.13 -m pytest tests/test_eval_v2.py -q`: 12 passed.
- Keine HTTP-Fehler, keine erneuten Abrufe, keine Änderungen an `eval/baseline*.json`.
- Kein UI-Code wurde verändert; Start-/UI-Screenshot waren für diesen Sammler-Meilenstein nicht relevant.
