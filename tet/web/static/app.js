/* ==========================================================================
   TET AI WORKSPACE – Web Client JavaScript
   Vollständige Funktions- und UI-Parität zur PySide6 Desktop-App
   ========================================================================== */

const API_BASE = "/api";

// Globaler Zustand
let currentPage = "chat";
let currentConversationId = null;
let currentProjectContext = null;
let messages = [];
let allConversations = [];
let contextChatTarget = null;
let settings = {
    auto_tools: true,
    auto_speak: false,
    allow_all_pc_actions: false,
    speech_recognition_enabled: false,
    tts_voice: "",
    tts_rate: 0,
    sammler_kontakt: "",
    font_size: 10,
    theme_mode: "dunkel",
    background_color: "#090d16",
    accent_color: "#3b82f6",
};

let currentImagePath = null;
let currentImageSvg = null;
let trainingPollInterval = null;
let speechPollInterval = null;
let isSpeaking = false;
let pendingConfirmData = null;

// Offenbarung / Datei-Viewer Zustand
let offenbarungCurrentFile = null;
let offenbarungOffset = 0;
let offenbarungNextOffset = null;

// Graph-Zustand (Second Brain)
let graphState = { cards: [], links: [], clusters: [], settings: {} };
let graphView = { panX: 0, panY: 0, zoom: 1.0 };
let graphDragNode = null;
let graphPanning = false;
let graphPanStart = { x: 0, y: 0 };
let graphLinkSource = null;
let graphPointerWorld = { x: 0, y: 0 };
let selectedCardId = null;
let selectedClusterId = null;
let editingClusterId = null;

// Deck-Zustand (normierte Koordinaten 0..1 wie gesten/deck.py)
let deckState = {
    cards: [
        { id: "card_1", title: "Systemstatus", body: "Lokale Engine bereit.", label: "Core", x: 0.22, y: 0.34, angle: 0, scale: 1.0, home_x: 0.22, home_y: 0.34, z: 1 },
        { id: "card_2", title: "Wissensbasis", body: "wissen.txt & gelernt.txt", label: "Wissen", x: 0.50, y: 0.30, angle: 0, scale: 1.0, home_x: 0.50, home_y: 0.30, z: 2 },
        { id: "card_3", title: "Transformer", body: "Lokaler Sprachtransformer", label: "KI", x: 0.78, y: 0.36, angle: 0, scale: 1.0, home_x: 0.78, home_y: 0.36, z: 3 },
    ],
    strokes: [],
    particles: [],
    editing_card: null,
    last_interacted_card_id: null,
};
let deckDragCard = null;
let deckDragOffset = { x: 0, y: 0 };
let deckInkDrawing = false;
let deckCurrentStroke = null;
let deckAnimFrame = null;
let deckCardSeq = 10;

// ==========================================================================
// INITIALISIERUNG
// ==========================================================================

document.addEventListener("DOMContentLoaded", init);

async function init() {
    setupNavigation();
    setupChat();
    setupDashboard();
    setupProfile();
    setupTraining();
    setupOffenbarung();
    setupImages();
    setupGraph();
    setupDeck();
    setupSettings();

    await loadSettings();
    await loadConversations();
    await checkLastImage();
    switchPage("chat");
}

// ==========================================================================
// NAVIGATION & SIDEBAR
// ==========================================================================

function setupNavigation() {
    document.querySelectorAll("[data-page]").forEach((btn) => {
        btn.addEventListener("click", () => switchPage(btn.dataset.page));
    });

    document.querySelectorAll("[data-nav]").forEach((btn) => {
        btn.addEventListener("click", () => switchPage(btn.dataset.nav));
    });

    const sidebarToggle = document.getElementById("sidebar-toggle");
    sidebarToggle?.addEventListener("click", () => {
        const sidebar = document.getElementById("sidebar");
        if (!sidebar) return;
        sidebar.classList.toggle("collapsed");
        sidebarToggle.classList.toggle("active", !sidebar.classList.contains("collapsed"));
    });

    document.getElementById("btn-new-chat")?.addEventListener("click", startNewChat);

    // Chat Import & Undo
    document.getElementById("btn-import-chat")?.addEventListener("click", () => {
        document.getElementById("file-input-chat-import")?.click();
    });
    document.getElementById("file-input-chat-import")?.addEventListener("change", importChatFile);
    document.getElementById("btn-undo-chat")?.addEventListener("click", undoChatChange);

    // Chat Suche (Live-Filter + Enter für Volltextsuche)
    const searchInput = document.getElementById("chat-search");
    searchInput?.addEventListener("input", filterConversations);
    searchInput?.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
            e.preventDefault();
            deepSearchConversations(searchInput.value.trim());
        }
    });

    // Chat Kontextmenü
    const chatCtxMenu = document.getElementById("chat-context-menu");
    document.addEventListener("click", (e) => {
        if (chatCtxMenu && !chatCtxMenu.contains(e.target)) {
            chatCtxMenu.style.display = "none";
        }
    });
    chatCtxMenu?.querySelectorAll(".menu-item[data-action]").forEach((item) => {
        item.addEventListener("click", () => {
            const action = item.dataset.action;
            const target = contextChatTarget;
            chatCtxMenu.style.display = "none";
            if (!target) return;
            if (action === "open") loadConversation(target.id, target.title);
            else if (action === "rename") openRenameChatModal(target.id);
            else if (action === "pin") togglePinConversation(target.id);
            else if (action === "projekt") openGroupChatModal(target.id, "projekt");
            else if (action === "ordner") openGroupChatModal(target.id, "ordner");
            else if (action === "export") exportConversation(target.id);
            else if (action === "delete") deleteConversation(target.id);
        });
    });

    document.getElementById("btn-save-chat-rename")?.addEventListener("click", submitRenameChat);
    document.getElementById("btn-save-chat-group")?.addEventListener("click", submitGroupChat);

    // Modale schließen
    document.querySelectorAll("[data-close]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const el = document.getElementById(btn.dataset.close);
            if (el) el.style.display = "none";
        });
    });

    document.querySelectorAll(".dialog-backdrop").forEach((backdrop) => {
        backdrop.addEventListener("click", (e) => {
            if (e.target === backdrop) backdrop.style.display = "none";
        });
    });
}

function switchPage(pageId) {
    currentPage = pageId;

    document.querySelectorAll(".main-stack .page").forEach((page) => {
        page.classList.remove("active");
    });
    const targetPage = document.getElementById(`page-${pageId}`);
    if (targetPage) targetPage.classList.add("active");

    document.querySelectorAll(".sidebar button[data-page]").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.page === pageId);
    });

    if (pageId === "dashboard") refreshDashboard();
    else if (pageId === "chat") {
        document.getElementById("chat-input")?.focus();
        renderChat();
    } else if (pageId === "profile") loadProfilePage();
    else if (pageId === "training") loadTrainingPage();
    else if (pageId === "offenbarung") loadOffenbarungPage();
    else if (pageId === "image") loadImagePage();
    else if (pageId === "graph") loadGraphPage();
    else if (pageId === "deck") loadDeckPage();
    else if (pageId === "settings") loadSettingsPage();
}

// ==========================================================================
// CHAT-BEREICH
// ==========================================================================

function setupChat() {
    const input = document.getElementById("chat-input");
    const sendBtn = document.getElementById("btn-send");
    const plusBtn = document.getElementById("btn-plus");
    const cmdMenu = document.getElementById("command-menu");

    sendBtn?.addEventListener("click", submitMessage);
    input?.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            submitMessage();
        }
    });

    plusBtn?.addEventListener("click", (e) => {
        e.stopPropagation();
        if (!cmdMenu) return;
        cmdMenu.style.display = cmdMenu.style.display === "none" ? "block" : "none";
    });

    document.addEventListener("click", (e) => {
        if (cmdMenu && !cmdMenu.contains(e.target) && e.target !== plusBtn) {
            cmdMenu.style.display = "none";
        }
    });

    document.querySelectorAll("#command-menu .menu-item[data-cmd]").forEach((item) => {
        item.addEventListener("click", () => {
            insertCommand(item.dataset.cmd);
            if (cmdMenu) cmdMenu.style.display = "none";
        });
    });

    document.getElementById("menu-open-image")?.addEventListener("click", () => {
        if (cmdMenu) cmdMenu.style.display = "none";
        openLastImage();
    });
    document.getElementById("menu-preview-image")?.addEventListener("click", () => {
        if (cmdMenu) cmdMenu.style.display = "none";
        previewLastImage();
    });

    document.querySelectorAll(".hero-act-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            const prompt = btn.dataset.prompt || "";
            if (btn.dataset.autorun === "true") {
                const inp = document.getElementById("chat-input");
                if (inp) inp.value = prompt;
                submitMessage();
            } else {
                insertCommand(prompt);
            }
        });
    });

    document.getElementById("btn-header-clear")?.addEventListener("click", startNewChat);
    document.getElementById("btn-header-speak")?.addEventListener("click", speakLastResponse);
    document.getElementById("btn-footer-speak")?.addEventListener("click", speakLastResponse);
    document.getElementById("btn-header-stop-speak")?.addEventListener("click", stopSpeech);

    document.getElementById("btn-open-image")?.addEventListener("click", openLastImage);
    document.getElementById("btn-preview-image")?.addEventListener("click", previewLastImage);
    document.getElementById("btn-modal-open-image")?.addEventListener("click", openLastImage);

    document.getElementById("btn-confirm-yes")?.addEventListener("click", () => resolveConfirmation(true));
    document.getElementById("btn-confirm-no")?.addEventListener("click", () => resolveConfirmation(false));
}

function startNewChat() {
    currentConversationId = null;
    currentProjectContext = null;
    messages = [];
    const ht = document.getElementById("header-title");
    const hs = document.getElementById("header-sub");
    const tl = document.getElementById("thoughts-label");
    const sl = document.getElementById("status-label");
    if (ht) ht.textContent = "💬 Neuer Chat";
    if (hs) hs.textContent = "Lokale Arbeitsumgebung · Auto-Save";
    if (tl) tl.textContent = "Neuer Chat";
    if (sl) sl.textContent = "Lokal bereit · Neuer Chat";
    renderChat();
    renderConversationList(allConversations);
    switchPage("chat");
    const input = document.getElementById("chat-input");
    if (input) {
        input.value = "";
        input.focus();
    }
}

function insertCommand(cmd) {
    switchPage("chat");
    const input = document.getElementById("chat-input");
    if (input) {
        input.value = cmd;
        input.focus();
        input.setSelectionRange(cmd.length, cmd.length);
    }
}

function setBusy(busy) {
    const btn = document.getElementById("btn-send");
    const input = document.getElementById("chat-input");
    const status = document.getElementById("status-label");
    if (btn) btn.disabled = busy;
    if (input) input.disabled = busy;
    if (status) status.textContent = busy ? "TET arbeitet..." : "Lokal bereit";
    if (!busy && input) input.focus();
}

async function submitMessage() {
    const input = document.getElementById("chat-input");
    const text = (input?.value || "").trim();
    if (!text) return;

    input.value = "";
    messages.push({ rolle: "du", text, zeit: Date.now() / 1000 });
    renderChat();
    scrollToBottom();

    const tl = document.getElementById("thoughts-label");
    if (tl) tl.textContent = "TET arbeitet...";
    setBusy(true);

    const autoTools = document.getElementById("chk-auto-tools")?.checked ?? true;
    const autoSpeak = document.getElementById("chk-auto-speak")?.checked ?? false;

    try {
        const res = await fetch(`${API_BASE}/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                message: text,
                conversation_id: currentConversationId,
                project: currentProjectContext,
                settings: { ...settings, auto_tools: autoTools, auto_speak: autoSpeak },
            }),
        });
        const data = await res.json();

        if (data.ok) {
            currentConversationId = data.conversation_id;

            if (data.needs_confirm) {
                pendingConfirmData = {
                    conversation_id: data.conversation_id,
                    action: data.pending_action,
                    command: data.pending_command,
                    pending_prompt: data.pending_prompt || text,
                    messages: data.messages || [],
                };
                showConfirmModal(data.pending_action, data.pending_command);
            } else {
                messages = data.messages || [];
                renderChat();
                scrollToBottom();

                if (data.result?.thoughts?.length && tl) {
                    tl.textContent = data.result.thoughts.slice(-3).join("  ·  ");
                } else if (tl) {
                    tl.textContent = "Antwort abgeschlossen";
                }

                if (data.result?.is_image) {
                    currentImagePath = data.result.image_path;
                    checkLastImage();
                }

                if (data.task_id) {
                    pollChatBackgroundTask(data.task_id, autoSpeak);
                } else if (autoSpeak && data.result?.text) {
                    speakText(data.result.text);
                }

                const sl = document.getElementById("status-label");
                if (sl) sl.textContent = "Lokal bereit · Chat gespeichert";
                loadConversations();
            }
        } else {
            messages.push({
                rolle: "system",
                text: "Fehler: " + (data.error || "Unbekannter Fehler"),
                sender: "System",
                zeit: Date.now() / 1000,
            });
            renderChat();
        }
    } catch (err) {
        messages.push({
            rolle: "system",
            text: "Netzwerkfehler: Verbindung zum lokalen TET-Server fehlgeschlagen.",
            sender: "System",
            zeit: Date.now() / 1000,
        });
        renderChat();
    } finally {
        setBusy(false);
    }
}

async function pollChatBackgroundTask(taskId, autoSpeak) {
    const timer = setInterval(async () => {
        try {
            const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}`);
            const data = await res.json();
            if (!data.ok) {
                clearInterval(timer);
                return;
            }
            if (data.status === "idle" || data.status === "running" || data.status === "stopping") {
                return;
            }
            clearInterval(timer);
            const taskResult = data.progress?.task_result;
            const taskError = data.progress?.task_error || data.error;
            if (taskError) {
                messages.push({
                    rolle: "system",
                    sender: "System",
                    text: `Hintergrundaufgabe fehlgeschlagen: ${taskError}`,
                    zeit: Date.now() / 1000,
                });
            } else if (taskResult) {
                messages.push({
                    rolle: "ki",
                    sender: "KI",
                    text: taskResult,
                    is_image: Boolean(data.image_path),
                    image_path: data.image_path,
                    svg: data.svg,
                    zeit: Date.now() / 1000,
                });
                if (data.image_path) {
                    currentImagePath = data.image_path;
                    checkLastImage();
                }
                if (autoSpeak) speakText(taskResult);
            }
            renderChat();
            scrollToBottom();
        } catch (e) {
            clearInterval(timer);
        }
    }, 600);
}

function renderChat() {
    const emptyState = document.getElementById("empty-chat-state");
    const transcript = document.getElementById("transcript");
    if (!emptyState || !transcript) return;

    if (!messages || messages.length === 0) {
        emptyState.style.display = "flex";
        transcript.style.display = "none";
        transcript.innerHTML = "";
        return;
    }

    emptyState.style.display = "none";
    transcript.style.display = "flex";
    transcript.innerHTML = "";

    const badgeColors = {
        du: { bg: "#2563eb", fg: "#ffffff", label: "Du" },
        nutzer: { bg: "#2563eb", fg: "#ffffff", label: "Du" },
        ki: { bg: "#059669", fg: "#ffffff", label: "KI" },
        pc: { bg: "#4f46e5", fg: "#ffffff", label: "PC" },
        transformer: { bg: "#7c3aed", fg: "#ffffff", label: "Transformer" },
        engine: { bg: "#0891b2", fg: "#ffffff", label: "Engine" },
        system: { bg: "#475569", fg: "#f8fafc", label: "System" },
        analyse: { bg: "#0284c7", fg: "#ffffff", label: "Analyse" },
    };

    messages.forEach((msg) => {
        const roleNorm = (msg.rolle || "").toLowerCase();
        const isUser = roleNorm === "du" || roleNorm === "nutzer" || (msg.sender || "").toLowerCase() === "du";
        const senderKey = (msg.sender || (isUser ? "du" : roleNorm || "ki")).toLowerCase();
        const badgeInfo = badgeColors[senderKey] || { bg: "#1e293b", fg: "#cbd5e1", label: msg.sender || "KI" };

        const card = document.createElement("div");
        card.className = `msg-card ${isUser ? "user" : "bot"}`;

        const badgeRow = document.createElement("div");
        badgeRow.className = "msg-badge-row";

        const badge = document.createElement("span");
        badge.className = "msg-badge";
        badge.style.backgroundColor = badgeInfo.bg;
        badge.style.color = badgeInfo.fg;
        badge.textContent = isUser ? "Du" : (msg.sender || badgeInfo.label);
        badgeRow.appendChild(badge);

        if (msg.zeit) {
            const time = document.createElement("span");
            time.className = "msg-time";
            const d = new Date(typeof msg.zeit === "number" && msg.zeit < 10000000000 ? msg.zeit * 1000 : msg.zeit);
            time.textContent = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
            badgeRow.appendChild(time);
        }

        const textDiv = document.createElement("div");
        textDiv.className = "msg-text";
        textDiv.textContent = msg.text || "";

        card.appendChild(badgeRow);
        card.appendChild(textDiv);

        if (msg.is_image && msg.svg) {
            const imgThumb = document.createElement("div");
            imgThumb.className = "msg-image-thumb";
            imgThumb.innerHTML = msg.svg;
            imgThumb.style.cursor = "pointer";
            imgThumb.addEventListener("click", () => {
                currentImageSvg = msg.svg;
                currentImagePath = msg.image_path;
                previewLastImage();
            });
            card.appendChild(imgThumb);
        }

        transcript.appendChild(card);

        if (msg.report) {
            const repCard = document.createElement("div");
            repCard.className = "msg-card bot";
            repCard.innerHTML = `
                <div class="msg-badge-row">
                    <span class="msg-badge" style="background-color:#0284c7;color:#ffffff;">Analyse</span>
                </div>
                <div class="msg-text">${escapeHtml(msg.report)}</div>
            `;
            transcript.appendChild(repCard);
        }
    });

    scrollToBottom();
}

function scrollToBottom() {
    const c = document.getElementById("transcript-container");
    if (c) c.scrollTop = c.scrollHeight;
}

function showConfirmModal(action, command) {
    document.getElementById("confirm-action-name").textContent = action || "PC-Aktion";
    document.getElementById("confirm-command-name").textContent = command || "";
    document.getElementById("dialog-confirm").style.display = "flex";
}

async function resolveConfirmation(approved) {
    document.getElementById("dialog-confirm").style.display = "none";
    if (!pendingConfirmData) return;

    setBusy(true);
    try {
        const res = await fetch(`${API_BASE}/chat/confirm`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                conversation_id: pendingConfirmData.conversation_id,
                approved,
                pending_prompt: pendingConfirmData.pending_prompt,
                messages: pendingConfirmData.messages,
                project: currentProjectContext,
                settings,
            }),
        });
        const data = await res.json();
        if (data.ok) {
            messages = data.messages || [];
            renderChat();
            loadConversations();
        }
    } catch (e) {
        console.error("Fehler bei Bestätigung:", e);
    } finally {
        pendingConfirmData = null;
        setBusy(false);
    }
}

// Konversationen & Projektverlauf
async function loadConversations() {
    try {
        const res = await fetch(`${API_BASE}/conversations`);
        const data = await res.json();
        if (data.ok) {
            allConversations = data.conversations || [];
            renderConversationList(allConversations);
        }
    } catch (e) {}
}

function renderConversationList(convs) {
    const list = document.getElementById("chat-list");
    if (!list) return;
    list.innerHTML = "";

    convs.forEach((c) => {
        const id = c.id || c.name || c;
        const rawTitle = c.title || c.name || String(id);
        const prefix = c.pinned ? "★ " : "";
        const suffix = c.group ? `  ·  ${c.group}` : "";
        const displayTitle = `${prefix}${rawTitle}${suffix}`;

        const item = document.createElement("div");
        item.className = `chat-item ${currentConversationId === id ? "active" : ""}`;
        item.title = c.preview ? `${displayTitle}\n${c.preview}` : displayTitle;

        const titleSpan = document.createElement("span");
        titleSpan.className = "chat-item-title";
        titleSpan.textContent = displayTitle;
        item.addEventListener("click", () => loadConversation(id, rawTitle));

        item.addEventListener("contextmenu", (e) => {
            e.preventDefault();
            openChatContextMenu(e.clientX, e.clientY, { id, title: rawTitle, ...c });
        });

        const actions = document.createElement("div");
        actions.className = "chat-item-actions";

        const menuBtn = document.createElement("span");
        menuBtn.className = "chat-item-btn";
        menuBtn.textContent = "⋯";
        menuBtn.title = "Optionen";
        menuBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            const r = menuBtn.getBoundingClientRect();
            openChatContextMenu(r.left, r.bottom + 4, { id, title: rawTitle, ...c });
        });

        const delBtn = document.createElement("span");
        delBtn.className = "chat-item-del";
        delBtn.textContent = "✕";
        delBtn.title = "Chat löschen";
        delBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            deleteConversation(id);
        });

        actions.appendChild(menuBtn);
        actions.appendChild(delBtn);
        item.appendChild(titleSpan);
        item.appendChild(actions);
        list.appendChild(item);
    });
}

function openChatContextMenu(x, y, target) {
    const menu = document.getElementById("chat-context-menu");
    if (!menu) return;
    contextChatTarget = target;
    menu.style.left = `${Math.min(x, window.innerWidth - 200)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - 240)}px`;
    menu.style.display = "block";
}

function filterConversations() {
    const q = (document.getElementById("chat-search")?.value || "").trim().toLowerCase();
    if (!q) {
        renderConversationList(allConversations);
        return;
    }
    const filtered = allConversations.filter((c) => {
        const text = `${c.title || ""} ${c.group || ""} ${c.preview || ""}`.toLowerCase();
        return text.includes(q);
    });
    renderConversationList(filtered);
}

async function deepSearchConversations(query) {
    if (!query) {
        await loadConversations();
        return;
    }
    try {
        const res = await fetch(`${API_BASE}/conversations/search?q=${encodeURIComponent(query)}`);
        const data = await res.json();
        if (data.ok && data.matches) {
            const mapped = data.matches.map((m) => ({
                id: m.name,
                name: m.name,
                title: m.name,
                preview: m.preview,
            }));
            renderConversationList(mapped);
        }
    } catch (e) {}
}

async function loadConversation(id, title) {
    try {
        const res = await fetch(`${API_BASE}/conversations/${encodeURIComponent(id)}`);
        const data = await res.json();
        if (data.ok) {
            currentConversationId = id;
            currentProjectContext = data.metadata?.projekt || null;
            messages = data.messages || [];
            const ht = document.getElementById("header-title");
            const sl = document.getElementById("status-label");
            const tl = document.getElementById("thoughts-label");
            if (ht) ht.textContent = title ? `💬 ${title}` : `💬 ${id}`;
            if (sl) sl.textContent = `Chat geladen · ${id}`;
            if (tl) tl.textContent = "Unterhaltung fortsetzen";
            renderChat();
            switchPage("chat");
            renderConversationList(allConversations);
        }
    } catch (e) {}
}

function openRenameChatModal(id) {
    contextChatTarget = { id };
    const input = document.getElementById("rename-chat-input");
    if (input) input.value = id;
    document.getElementById("dialog-chat-rename").style.display = "flex";
    input?.focus();
}

async function submitRenameChat() {
    if (!contextChatTarget) return;
    const newName = (document.getElementById("rename-chat-input")?.value || "").trim();
    if (!newName) return;
    try {
        const res = await fetch(`${API_BASE}/conversations/${encodeURIComponent(contextChatTarget.id)}/rename`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ new_name: newName }),
        });
        const data = await res.json();
        if (data.ok) {
            if (currentConversationId === contextChatTarget.id) {
                currentConversationId = data.new_id;
                document.getElementById("header-title").textContent = `💬 ${data.new_id}`;
            }
            document.getElementById("dialog-chat-rename").style.display = "none";
            await loadConversations();
        } else {
            alert(data.error || "Umbenennen fehlgeschlagen.");
        }
    } catch (e) {}
}

async function togglePinConversation(id) {
    try {
        await fetch(`${API_BASE}/conversations/${encodeURIComponent(id)}/pin`, { method: "POST" });
        await loadConversations();
    } catch (e) {}
}

function openGroupChatModal(id, type) {
    contextChatTarget = { id };
    document.getElementById("group-type-select").value = type || "projekt";
    document.getElementById("group-name-input").value = "";
    document.getElementById("dialog-chat-group").style.display = "flex";
    document.getElementById("group-name-input")?.focus();
}

async function submitGroupChat() {
    if (!contextChatTarget) return;
    const type = document.getElementById("group-type-select").value;
    const name = (document.getElementById("group-name-input")?.value || "").trim();
    if (!name) return;
    try {
        const res = await fetch(`${API_BASE}/conversations/${encodeURIComponent(contextChatTarget.id)}/group`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ type, name }),
        });
        const data = await res.json();
        if (data.ok) {
            if (currentConversationId === contextChatTarget.id && type === "projekt") {
                currentProjectContext = name;
            }
            document.getElementById("dialog-chat-group").style.display = "none";
            await loadConversations();
        }
    } catch (e) {}
}

function exportConversation(id) {
    window.open(`${API_BASE}/conversations/${encodeURIComponent(id)}/export`, "_blank");
}

async function importChatFile(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
        const res = await fetch(`${API_BASE}/conversations/import`, { method: "POST", body: form });
        const data = await res.json();
        if (data.ok) {
            await loadConversations();
            await loadConversation(data.conversation_id, data.conversation_id);
        } else {
            alert(data.error || "Import fehlgeschlagen.");
        }
    } catch (err) {
        alert("Fehler beim Importieren.");
    } finally {
        e.target.value = "";
    }
}

async function undoChatChange() {
    try {
        const res = await fetch(`${API_BASE}/conversations/undo`, { method: "POST" });
        const data = await res.json();
        if (data.ok) {
            const sl = document.getElementById("status-label");
            if (sl && data.message) sl.textContent = data.message;
            await loadConversations();
        }
    } catch (e) {}
}

async function deleteConversation(id) {
    if (!confirm(`Unterhaltung '${id}' wirklich löschen?`)) return;
    try {
        const res = await fetch(`${API_BASE}/conversations/${encodeURIComponent(id)}`, { method: "DELETE" });
        const data = await res.json();
        if (data.ok) {
            if (currentConversationId === id) startNewChat();
            await loadConversations();
        }
    } catch (e) {}
}

// Sprachausgabe
async function speakLastResponse() {
    let text = null;
    for (let i = messages.length - 1; i >= 0; i--) {
        const r = (messages[i].rolle || "").toLowerCase();
        if (r !== "du" && r !== "nutzer") {
            text = messages[i].text;
            break;
        }
    }
    if (text) speakText(text);
}

async function speakText(text) {
    try {
        isSpeaking = true;
        updateSpeechUI(true);
        await fetch(`${API_BASE}/tts/speak`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                text,
                voice: settings.tts_voice || "",
                rate: settings.tts_rate || 0,
            }),
        });
        if (speechPollInterval) clearInterval(speechPollInterval);
        speechPollInterval = setInterval(async () => {
            try {
                const res = await fetch(`${API_BASE}/tts/status`);
                const data = await res.json();
                if (data.ok && !data.active) {
                    clearInterval(speechPollInterval);
                    speechPollInterval = null;
                    isSpeaking = false;
                    updateSpeechUI(false);
                }
            } catch (e) {}
        }, 400);
    } catch (e) {}
}

async function stopSpeech() {
    try {
        await fetch(`${API_BASE}/tts/stop`, { method: "POST" });
    } catch (e) {}
    finally {
        if (speechPollInterval) {
            clearInterval(speechPollInterval);
            speechPollInterval = null;
        }
        isSpeaking = false;
        updateSpeechUI(false);
    }
}

function updateSpeechUI(speaking) {
    const ind = document.getElementById("speech-indicator");
    const stopBtn = document.getElementById("btn-header-stop-speak");
    if (ind) ind.style.display = speaking ? "inline-block" : "none";
    if (stopBtn) stopBtn.style.display = speaking ? "inline-block" : "none";
}

// ==========================================================================
// DASHBOARD / ÜBERSICHT
// ==========================================================================

function setupDashboard() {
    document.getElementById("btn-refresh-dashboard")?.addEventListener("click", refreshDashboard);
}

async function refreshDashboard() {
    try {
        const res = await fetch(`${API_BASE}/status`);
        const data = await res.json();
        if (data.ok) {
            const models = data.models || {};
            const rnnOk = models["Zeichen-RNN"]?.vorhanden;
            const tfOk = models["Sprachtransformer"]?.vorhanden;
            const statusText = `${rnnOk ? "RNN (512 Neuronen)" : "RNN bereit"} · ${tfOk ? "Transformer aktiv" : "Transformer bereit"}`;
            document.getElementById("dashboard-status").textContent = statusText;
            document.getElementById("dash-models-detail").textContent =
                `⚡ Basis-RNN: ${rnnOk ? "Bereit (512 Neuronen)" : "Modell bereit"}\n🔮 Transformer: ${tfOk ? "Bereit (128 Neuronen)" : "Bereit"}`;

            const cpuStr = typeof data.cpu_percent === "number" ? `CPU: ${data.cpu_percent.toFixed(1)}%` : "CPU: aktiv";
            const memStr = data.memory ? `RAM: ${data.memory.percent}% (${data.memory.available_gib}/${data.memory.total_gib} GiB frei)` : "RAM: aktiv";
            document.getElementById("dash-monitoring-detail").textContent = `${cpuStr} · ${memStr} · Lokale Ressourcen aktiv`;

            const modelsList = document.getElementById("dash-models-list");
            if (modelsList) {
                modelsList.innerHTML = "";
                Object.entries(models).forEach(([name, info]) => {
                    const row = document.createElement("div");
                    row.className = "dialog-list-item";
                    const state = info.vorhanden ? `vorhanden (${formatSize(info.bytes)})` : "nicht vorhanden";
                    row.innerHTML = `<strong>${escapeHtml(name)}</strong> · <span style="color:${info.vorhanden ? "#22c55e" : "var(--text-muted)"}">${state}</span>`;
                    modelsList.appendChild(row);
                });
            }

            const tasksList = document.getElementById("dash-tasks-list");
            if (tasksList) {
                tasksList.innerHTML = "";
                const tasks = data.tasks || [];
                if (tasks.length === 0) {
                    tasksList.innerHTML = '<div class="dialog-list-item" style="color:var(--text-muted);">Keine aktuellen Hintergrundaufgaben.</div>';
                } else {
                    tasks.slice(-10).reverse().forEach((t) => {
                        const row = document.createElement("div");
                        row.className = "dialog-list-item";
                        row.textContent = `${t.name} · ${t.status}`;
                        tasksList.appendChild(row);
                    });
                }
            }

            document.getElementById("dash-activity-text").textContent =
                `Systemstatus erfasst (${new Date().toLocaleTimeString("de-DE")}) · Bereit für Anfragen.`;
        }
    } catch (e) {
        document.getElementById("dashboard-status").textContent = "● Offline";
    }
}

// ==========================================================================
// PROFIL & GEDÄCHTNIS
// ==========================================================================

let profileMemoryData = { profil: {}, fakten: [], notizen: [] };

function setupProfile() {
    document.getElementById("btn-save-profile")?.addEventListener("click", saveProfileData);
    document.getElementById("btn-memory-undo")?.addEventListener("click", async () => {
        const res = await fetch(`${API_BASE}/memory/undo`, { method: "POST" });
        const d = await res.json();
        if (d.message) alert(d.message);
        await loadProfilePage();
    });
    document.getElementById("btn-reset-memory")?.addEventListener("click", async () => {
        if (confirm("Möchtest du das gesamte lokale Gedächtnis wirklich zurücksetzen?")) {
            await fetch(`${API_BASE}/memory/reset`, { method: "POST" });
            await loadProfilePage();
        }
    });

    document.getElementById("btn-add-interest")?.addEventListener("click", () => {
        const inp = document.getElementById("profile-interest-input");
        const val = (inp?.value || "").trim();
        if (!val) return;
        const list = profileMemoryData.profil.interessen || [];
        if (!list.includes(val)) list.push(val);
        profileMemoryData.profil.interessen = list;
        inp.value = "";
        renderProfileInterests();
        saveProfileData(true);
    });

    document.getElementById("btn-add-fact")?.addEventListener("click", async () => {
        const kind = document.getElementById("profile-entry-kind")?.value || "fakt";
        const cat = (document.getElementById("profile-fact-category")?.value || "allg").trim();
        const textEl = document.getElementById("profile-fact-text");
        const text = (textEl?.value || "").trim();
        if (!text) return;
        const res = await fetch(`${API_BASE}/memory/entry`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "add", kind, kategorie: cat, text }),
        });
        const d = await res.json();
        if (d.ok) {
            textEl.value = "";
            await loadProfilePage();
        }
    });
}

async function loadProfilePage() {
    const detailsBox = document.getElementById("profile-details-box");
    const entriesList = document.getElementById("profile-entries-list");
    if (!detailsBox || !entriesList) return;

    try {
        const res = await fetch(`${API_BASE}/memory/profile`);
        const data = await res.json();
        if (data.ok) {
            profileMemoryData = data.data || { profil: {}, fakten: [], notizen: [] };
            const prof = profileMemoryData.profil || {};

            detailsBox.textContent =
                `Name: ${prof.name || "nicht angegeben"}    ` +
                `Wohnort: ${prof.wohnort || "nicht angegeben"}    ` +
                `Interessen: ${(prof.interessen || []).join(", ") || "keine"}`;

            document.getElementById("profile-name-input").value = prof.name || "";
            document.getElementById("profile-location-input").value = prof.wohnort || "";
            renderProfileInterests();

            entriesList.innerHTML = "";
            const fakten = profileMemoryData.fakten || [];
            fakten.forEach((f, idx) => {
                const index = f.index !== undefined ? f.index : idx;
                const text = typeof f === "object" ? (f.fakt || f.text || "") : String(f);
                const kat = typeof f === "object" && f.kategorie ? `[${f.kategorie}] ` : "";
                entriesList.appendChild(createMemoryEntryRow("fakt", index, `${kat}${text}`, text));
            });

            const notizen = profileMemoryData.notizen || [];
            notizen.forEach((n, idx) => {
                const index = n.index !== undefined ? n.index : idx;
                const text = typeof n === "object" ? (n.text || "") : String(n);
                entriesList.appendChild(createMemoryEntryRow("notiz", index, text, text));
            });

            if (fakten.length === 0 && notizen.length === 0) {
                entriesList.innerHTML = '<div class="dialog-list-item" style="color:var(--text-muted);">Keine Einträge im Gedächtnis gespeichert.</div>';
            }
        }
    } catch (e) {
        detailsBox.textContent = "Fehler beim Laden des Profils.";
    }
}

function renderProfileInterests() {
    const container = document.getElementById("profile-interests-container");
    if (!container) return;
    container.innerHTML = "";
    (profileMemoryData.profil.interessen || []).forEach((interest, idx) => {
        const pill = document.createElement("span");
        pill.className = "tag-pill";
        pill.innerHTML = `<span>${escapeHtml(interest)}</span>`;
        const del = document.createElement("span");
        del.className = "tag-pill-del";
        del.textContent = "×";
        del.addEventListener("click", () => {
            profileMemoryData.profil.interessen.splice(idx, 1);
            renderProfileInterests();
            saveProfileData(true);
        });
        pill.appendChild(del);
        container.appendChild(pill);
    });
}

function createMemoryEntryRow(kind, index, displayText, rawText) {
    const row = document.createElement("div");
    row.className = "memory-entry-item";
    const labelColor = kind === "fakt" ? "var(--accent)" : "#f59e0b";
    const titlePrefix = `${kind === "fakt" ? "Fakt" : "Notiz"} ${index + 1} · `;

    const textWrap = document.createElement("div");
    textWrap.style.flex = "1";
    textWrap.innerHTML = `<span style="color:${labelColor};font-weight:600;">${titlePrefix}</span><span>${escapeHtml(displayText)}</span>`;

    const actions = document.createElement("div");
    actions.className = "memory-entry-actions";

    const editBtn = document.createElement("button");
    editBtn.className = "btn-tool-small";
    editBtn.textContent = "Bearbeiten";
    editBtn.addEventListener("click", async () => {
        if (rawText.includes("[maskiert]")) {
            alert("Dieser maskierte Eintrag kann hier nicht überschrieben werden.");
            return;
        }
        const updated = prompt("Neuer Text:", rawText);
        if (!updated || !updated.trim()) return;
        await fetch(`${API_BASE}/memory/entry`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "edit", kind, index, text: updated.trim() }),
        });
        await loadProfilePage();
    });

    const delBtn = document.createElement("button");
    delBtn.className = "btn-tool-small";
    delBtn.style.color = "#ef4444";
    delBtn.textContent = "Löschen";
    delBtn.addEventListener("click", async () => {
        if (!confirm(`Eintrag wirklich löschen?`)) return;
        await fetch(`${API_BASE}/memory/entry`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "delete", kind, index }),
        });
        await loadProfilePage();
    });

    actions.appendChild(editBtn);
    actions.appendChild(delBtn);
    row.appendChild(textWrap);
    row.appendChild(actions);
    return row;
}

async function saveProfileData(silent = false) {
    const name = document.getElementById("profile-name-input")?.value || "";
    const wohnort = document.getElementById("profile-location-input")?.value || "";
    try {
        const res = await fetch(`${API_BASE}/memory/profile`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                name,
                wohnort,
                interessen: profileMemoryData.profil.interessen || [],
            }),
        });
        const d = await res.json();
        if (d.ok) {
            await loadProfilePage();
            if (!silent) alert("Profil gespeichert.");
        }
    } catch (e) {}
}

// ==========================================================================
// MODELLTRAINING
// ==========================================================================

function setupTraining() {
    const modeSelect = document.getElementById("train-model-type");
    const sizeWrap = document.getElementById("train-torch-size-wrap");
    modeSelect?.addEventListener("change", () => {
        if (sizeWrap) sizeWrap.style.display = modeSelect.value === "torch" ? "inline-flex" : "none";
    });
    document.getElementById("tp-start-btn")?.addEventListener("click", startTraining);
    document.getElementById("tp-stop-btn")?.addEventListener("click", stopTraining);
}

async function loadTrainingPage() {
    try {
        const res = await fetch(`${API_BASE}/training/status`);
        const data = await res.json();
        if (data.ok && data.state) {
            updateTrainingUI(data.state);
            if (data.state.is_active) startTrainingPolling();
        }
    } catch (e) {}
}

async function startTraining() {
    const modelType = document.getElementById("train-model-type").value;
    const torchSize = document.getElementById("train-torch-size")?.value || "nano";
    const epochs = parseInt(document.getElementById("train-epochs-input").value, 10) || 5;

    document.getElementById("tp-start-btn").style.display = "none";
    document.getElementById("tp-stop-btn").style.display = "inline-block";

    try {
        const res = await fetch(`${API_BASE}/training/start`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model_type: modelType, torch_size: torchSize, epochs }),
        });
        const data = await res.json();
        if (data.ok) {
            updateTrainingUI(data.state);
            startTrainingPolling();
        } else {
            alert(data.error || "Fehler beim Starten des Trainings");
            document.getElementById("tp-start-btn").style.display = "inline-block";
            document.getElementById("tp-stop-btn").style.display = "none";
        }
    } catch (e) {
        alert("Netzwerkfehler beim Trainingsstart.");
        document.getElementById("tp-start-btn").style.display = "inline-block";
        document.getElementById("tp-stop-btn").style.display = "none";
    }
}

async function stopTraining() {
    try {
        await fetch(`${API_BASE}/training/stop`, { method: "POST" });
    } catch (e) {}
}

function startTrainingPolling() {
    if (trainingPollInterval) clearInterval(trainingPollInterval);
    trainingPollInterval = setInterval(async () => {
        try {
            const res = await fetch(`${API_BASE}/training/status`);
            const data = await res.json();
            if (data.ok && data.state) {
                updateTrainingUI(data.state);
                if (!data.state.is_active) {
                    clearInterval(trainingPollInterval);
                    trainingPollInterval = null;
                    document.getElementById("tp-start-btn").style.display = "inline-block";
                    document.getElementById("tp-stop-btn").style.display = "none";
                }
            }
        } catch (e) {}
    }, 600);
}

function updateTrainingUI(state) {
    const pct = Math.round(state.progress || 0);
    document.getElementById("training-status-chip").textContent = state.status || "Bereit";
    document.getElementById("tp-epoch-lbl").textContent = `${state.status} (${state.epoch} / ${state.total_epochs} Epochen)`;
    document.getElementById("tp-progress-pct").textContent = `${pct}%`;
    document.getElementById("tp-prog-fill").style.width = `${pct}%`;

    const candLbl = document.getElementById("tp-candidate-label");
    if (candLbl) candLbl.textContent = state.candidate_path ? `Kandidat: ${state.candidate_path}` : "";

    const lossEl = document.getElementById("tp-loss-val");
    lossEl.textContent = state.loss ? state.loss.toFixed(4) : "–";
    lossEl.style.color = state.loss && state.loss < 1.0 ? "#22c55e" : "var(--text-primary)";

    const valEl = document.getElementById("tp-val-val");
    if (state.perplexity) {
        valEl.textContent = `PPL ${state.perplexity.toFixed(1)}`;
    } else {
        valEl.textContent = state.val_loss ? state.val_loss.toFixed(4) : "–";
    }

    const accEl = document.getElementById("tp-acc-val");
    accEl.textContent = state.accuracy ? `${state.accuracy.toFixed(1)}%` : "–";

    const consoleEl = document.getElementById("tp-log-console");
    if (consoleEl && state.log) {
        consoleEl.textContent = state.log.join("\n");
        consoleEl.scrollTop = consoleEl.scrollHeight;
    }

    document.getElementById("tp-start-btn").style.display = state.is_active ? "none" : "inline-block";
    document.getElementById("tp-stop-btn").style.display = state.is_active ? "inline-block" : "none";
}

// ==========================================================================
// OFFENBARUNG & DATENBESTAND
// ==========================================================================

function setupOffenbarung() {
    document.getElementById("btn-offenbarung-refresh")?.addEventListener("click", loadOffenbarungPage);
    document.getElementById("btn-import-data-file")?.addEventListener("click", () => {
        document.getElementById("file-input-data-import")?.click();
    });
    document.getElementById("file-input-data-import")?.addEventListener("change", async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const form = new FormData();
        form.append("file", file);
        try {
            const res = await fetch(`${API_BASE}/files/import`, { method: "POST", body: form });
            const d = await res.json();
            if (d.ok) {
                alert(`Datei hochgeladen nach code_daten: ${d.name}`);
                await loadOffenbarungPage();
            } else {
                alert(d.error || "Upload fehlgeschlagen.");
            }
        } catch (err) {
            alert("Netzwerkfehler beim Upload.");
        } finally {
            e.target.value = "";
        }
    });

    document.getElementById("btn-page-prev")?.addEventListener("click", () => {
        if (offenbarungCurrentFile && offenbarungOffset > 0) {
            readAndPreviewFile(offenbarungCurrentFile, Math.max(0, offenbarungOffset - 10000));
        }
    });
    document.getElementById("btn-page-next")?.addEventListener("click", () => {
        if (offenbarungCurrentFile && offenbarungNextOffset !== null) {
            readAndPreviewFile(offenbarungCurrentFile, offenbarungNextOffset);
        }
    });
    document.getElementById("btn-save-file")?.addEventListener("click", saveCurrentOffenbarungFile);
}

async function loadOffenbarungPage() {
    const statusBox = document.getElementById("offenbarung-model-status");
    const btnList = document.getElementById("offenbarung-buttons-list");
    if (!statusBox || !btnList) return;

    statusBox.textContent = "Lädt Zusammenfassung...";
    btnList.innerHTML = "";

    try {
        const res = await fetch(`${API_BASE}/offenbarung/summary`);
        const data = await res.json();
        if (data.ok) {
            statusBox.textContent = `RNN: ${data.rnn_state} · Transformer: ${data.transformer_state} · Gesamtbestand: ${data.total_files} Dateien (${formatSize(data.total_bytes)})`;

            (data.items || []).forEach((item) => {
                const chip = document.createElement("button");
                chip.className = "offenbarung-chip-btn";
                chip.innerHTML = `<strong>${escapeHtml(item.name)}</strong> <span style="color:var(--text-muted);">${item.file_count} (${formatSize(item.byte_count)})</span>`;
                chip.addEventListener("click", () => {
                    if (item.is_dir) loadFilesTree(item.path);
                    else readAndPreviewFile(item.path, 0);
                });
                btnList.appendChild(chip);
            });
        }
        await loadAllowedFilesList();
    } catch (e) {
        statusBox.textContent = "Fehler beim Laden der Offenbarung.";
    }
}

async function loadAllowedFilesList() {
    const tree = document.getElementById("files-tree");
    if (!tree) return;
    tree.innerHTML = "Lädt...";
    try {
        const res = await fetch(`${API_BASE}/offenbarung/files`);
        const data = await res.json();
        if (data.ok && (data.files || []).length > 0) {
            tree.innerHTML = "";
            data.files.forEach((f) => {
                const item = document.createElement("div");
                item.className = "files-tree-item";
                item.innerHTML = `<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">📄 ${escapeHtml(f.path)}</span><span style="color:var(--text-muted);flex-shrink:0;">${formatSize(f.bytes)}</span>`;
                item.addEventListener("click", () => {
                    document.querySelectorAll(".files-tree-item").forEach((x) => x.classList.remove("selected"));
                    item.classList.add("selected");
                    readAndPreviewFile(f.path, 0);
                });
                tree.appendChild(item);
            });
            return;
        }
        await loadFilesTree("");
    } catch (e) {
        await loadFilesTree("");
    }
}

async function loadFilesTree(path) {
    const tree = document.getElementById("files-tree");
    if (!tree) return;
    tree.innerHTML = "Lädt...";
    try {
        const res = await fetch(`${API_BASE}/files?root=${encodeURIComponent(path)}`);
        const data = await res.json();
        if (data.ok) {
            tree.innerHTML = "";
            if (path) {
                const backBtn = document.createElement("div");
                backBtn.className = "files-tree-item";
                backBtn.innerHTML = `<span>⬅ Alle freigegebenen Dateien</span>`;
                backBtn.addEventListener("click", loadAllowedFilesList);
                tree.appendChild(backBtn);
            }
            (data.items || []).forEach((f) => {
                const item = document.createElement("div");
                item.className = "files-tree-item";
                const isDir = Boolean(f.is_dir);
                item.innerHTML = `<span>${isDir ? "📁 " : "📄 "}${escapeHtml(f.name)}</span><span>${f.size != null ? formatSize(f.size) : ""}</span>`;
                item.addEventListener("click", () => {
                    document.querySelectorAll(".files-tree-item").forEach((x) => x.classList.remove("selected"));
                    item.classList.add("selected");
                    if (isDir) loadFilesTree(f.path);
                    else readAndPreviewFile(f.path, 0);
                });
                tree.appendChild(item);
            });
        }
    } catch (e) {
        tree.innerHTML = "Fehler beim Laden.";
    }
}

async function readAndPreviewFile(filePath, offset = 0) {
    const nameEl = document.getElementById("files-preview-name");
    const statsEl = document.getElementById("files-preview-stats");
    const bodyEl = document.getElementById("files-preview-body");
    const saveBtn = document.getElementById("btn-save-file");

    offenbarungCurrentFile = filePath;
    if (nameEl) nameEl.textContent = filePath;
    if (bodyEl) bodyEl.value = "Lädt Inhalt...";

    try {
        const res = await fetch(`${API_BASE}/files/read`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: filePath, offset }),
        });
        const data = await res.json();
        if (data.ok && bodyEl) {
            bodyEl.value = data.content || "";
            offenbarungOffset = data.offset || 0;
            offenbarungNextOffset = data.next_offset ?? null;
            const start = data.content ? offenbarungOffset + 1 : 0;
            const end = offenbarungOffset + (data.content || "").length;
            if (statsEl) statsEl.textContent = `${start}-${end} / ${data.total_chars || end} Zeichen`;
            document.getElementById("btn-page-prev").disabled = offenbarungOffset <= 0;
            document.getElementById("btn-page-next").disabled = offenbarungNextOffset === null;
            if (saveBtn) saveBtn.style.display = offenbarungNextOffset === null && offenbarungOffset === 0 ? "inline-flex" : "none";
        } else if (bodyEl) {
            bodyEl.value = "Fehler beim Lesen: " + (data.error || "unbekannt");
        }
    } catch (e) {
        if (bodyEl) bodyEl.value = "Netzwerkfehler.";
    }
}

async function saveCurrentOffenbarungFile() {
    if (!offenbarungCurrentFile) return;
    const content = document.getElementById("files-preview-body")?.value ?? "";
    try {
        const res = await fetch(`${API_BASE}/files/save`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: offenbarungCurrentFile, content }),
        });
        const data = await res.json();
        if (data.ok) {
            alert(`Datei gespeichert (${formatSize(data.size)}).`);
        } else {
            alert(data.error || "Speichern fehlgeschlagen.");
        }
    } catch (e) {
        alert("Netzwerkfehler beim Speichern.");
    }
}

// ==========================================================================
// BILDER & MEDIEN
// ==========================================================================

function setupImages() {
    document.getElementById("btn-generate-image")?.addEventListener("click", generateImageFromInput);
    document.getElementById("image-gen-prompt")?.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
            e.preventDefault();
            generateImageFromInput();
        }
    });
    document.getElementById("btn-open-image-external")?.addEventListener("click", openLastImage);
    document.getElementById("btn-download-svg")?.addEventListener("click", downloadCurrentSvg);
}

async function loadImagePage() {
    await checkLastImage();
    const display = document.getElementById("image-main-display");
    const pathLabel = document.getElementById("image-current-path");
    if (currentImageSvg && display) {
        display.innerHTML = currentImageSvg;
        if (pathLabel) pathLabel.textContent = currentImagePath || "Aktuelles Bild";
    }
    await loadImagesGallery();
}

async function checkLastImage() {
    try {
        const res = await fetch(`${API_BASE}/image/last`);
        const data = await res.json();
        if (data.ok && data.image_path) {
            currentImagePath = data.image_path;
            currentImageSvg = data.svg || null;

            const b1 = document.getElementById("btn-open-image");
            const b2 = document.getElementById("btn-preview-image");
            if (b1) b1.style.display = "inline-block";
            if (b2) b2.style.display = "inline-block";

            const pathLabel = document.getElementById("image-current-path");
            if (pathLabel) pathLabel.textContent = currentImagePath;
            const display = document.getElementById("image-main-display");
            if (display && currentImageSvg) display.innerHTML = currentImageSvg;
        }
    } catch (e) {}
}

async function generateImageFromInput() {
    const input = document.getElementById("image-gen-prompt");
    const prompt = (input?.value || "").trim();
    if (!prompt) return;

    input.value = "";
    const display = document.getElementById("image-main-display");
    if (display) display.innerHTML = '<div style="color:var(--cyan-highlight);">Erstelle Vektorgrafik...</div>';

    try {
        const res = await fetch(`${API_BASE}/image/generate`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ description: prompt }),
        });
        const data = await res.json();
        if (data.ok) {
            await checkLastImage();
            await loadImagesGallery();
        } else {
            alert(data.error || "Fehler bei der Bilderzeugung.");
        }
    } catch (e) {
        alert("Netzwerkfehler bei Bilderzeugung.");
    }
}

async function loadImagesGallery() {
    const gallery = document.getElementById("image-gallery-grid");
    if (!gallery) return;

    try {
        const res = await fetch(`${API_BASE}/images`);
        const data = await res.json();
        if (data.ok) {
            gallery.innerHTML = "";
            (data.images || []).forEach((img) => {
                const card = document.createElement("div");
                card.className = "gallery-thumb-card";
                card.innerHTML = `${img.svg}<div class="gallery-thumb-title">${escapeHtml(img.name)}</div>`;
                card.addEventListener("click", () => {
                    currentImagePath = img.path;
                    currentImageSvg = img.svg;
                    const display = document.getElementById("image-main-display");
                    if (display) display.innerHTML = img.svg;
                    const pathLabel = document.getElementById("image-current-path");
                    if (pathLabel) pathLabel.textContent = img.path;
                });
                gallery.appendChild(card);
            });
        }
    } catch (e) {}
}

function downloadCurrentSvg() {
    if (!currentImageSvg) return;
    const blob = new Blob([currentImageSvg], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = currentImagePath ? currentImagePath.split(/[\\/]/).pop() : "tet_grafik.svg";
    a.click();
    URL.revokeObjectURL(url);
}

async function openLastImage() {
    try {
        await fetch(`${API_BASE}/image/open`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ image_path: currentImagePath }),
        });
    } catch (e) {}
}

async function previewLastImage() {
    if (!currentImageSvg) await checkLastImage();
    if (currentImageSvg) {
        document.getElementById("preview-svg-container").innerHTML = currentImageSvg;
        document.getElementById("dialog-image-preview").style.display = "flex";
    }
}

// ==========================================================================
// WISSENSGRAPH (SECOND BRAIN – wie ui/graph/window.py + canvas.py)
// ==========================================================================

function setupGraph() {
    document.getElementById("graph-btn-add-cluster")?.addEventListener("click", () => openClusterModal(null));
    document.getElementById("graph-btn-new-cluster-small")?.addEventListener("click", () => openClusterModal(null));
    document.getElementById("btn-create-cluster")?.addEventListener("click", saveClusterModal);
    document.getElementById("new-cluster-color")?.addEventListener("input", (e) => {
        document.getElementById("new-cluster-color-val").textContent = e.target.value;
    });

    document.getElementById("graph-btn-add-card")?.addEventListener("click", () => {
        const cx = (graphView.panX * -1) / graphView.zoom;
        const cy = (graphView.panY * -1) / graphView.zoom;
        createGraphCardAt(cx + (Math.random() - 0.5) * 60, cy + (Math.random() - 0.5) * 60);
    });

    document.getElementById("graph-btn-auto-layout")?.addEventListener("click", async () => {
        const res = await fetch(`${API_BASE}/graph/auto-layout`, { method: "POST" });
        const d = await res.json();
        if (d.ok && d.state) {
            graphState = d.state;
            fitGraphToView();
            renderGraphAll();
        }
    });

    document.getElementById("graph-btn-zoom-in")?.addEventListener("click", () => setGraphZoom(graphView.zoom * 1.15));
    document.getElementById("graph-btn-zoom-out")?.addEventListener("click", () => setGraphZoom(graphView.zoom / 1.15));
    document.getElementById("graph-btn-zoom-reset")?.addEventListener("click", () => {
        graphView.zoom = 1.0;
        graphView.panX = 0;
        graphView.panY = 0;
        renderGraph();
    });
    document.getElementById("graph-btn-fit")?.addEventListener("click", () => {
        fitGraphToView();
        renderGraph();
    });

    document.getElementById("graph-btn-stats")?.addEventListener("click", openGraphStats);
    document.getElementById("graph-btn-orphans")?.addEventListener("click", openGraphOrphans);
    document.getElementById("graph-btn-backups")?.addEventListener("click", openGraphBackups);
    document.getElementById("graph-btn-save")?.addEventListener("click", saveGraphStateToServer);

    document.getElementById("graph-cluster-search")?.addEventListener("input", renderClusterSidebar);
    document.getElementById("graph-visible-only")?.addEventListener("change", renderClusterSidebar);

    // NoteEditor Events
    document.getElementById("note-editor-close")?.addEventListener("click", () => {
        selectedCardId = null;
        loadNoteEditor(null);
        renderGraph();
    });
    document.getElementById("btn-save-note")?.addEventListener("click", saveSelectedNote);
    document.getElementById("btn-duplicate-note")?.addEventListener("click", duplicateSelectedNote);
    document.getElementById("btn-delete-note")?.addEventListener("click", deleteSelectedNote);
    document.getElementById("btn-add-link-to-card")?.addEventListener("click", addLinkFromEditor);

    const canvas = document.getElementById("graph-canvas");
    if (canvas) {
        canvas.addEventListener("mousedown", onGraphMouseDown);
        canvas.addEventListener("dblclick", onGraphDblClick);
        canvas.addEventListener("wheel", onGraphWheel, { passive: false });
        canvas.addEventListener("contextmenu", (e) => e.preventDefault());
        window.addEventListener("mousemove", onGraphMouseMove);
        window.addEventListener("mouseup", onGraphMouseUp);
    }

    window.addEventListener("resize", () => {
        if (currentPage === "graph") renderGraph();
        if (currentPage === "deck") renderDeck();
    });
}

async function loadGraphPage() {
    try {
        const res = await fetch(`${API_BASE}/graph/state`);
        const data = await res.json();
        if (data.ok && data.state) {
            graphState = data.state;
        }
    } catch (e) {}
    fitGraphToView();
    renderGraphAll();
}

function renderGraphAll() {
    renderClusterSidebar();
    loadNoteEditor(selectedCardId);
    renderGraph();
    updateGraphStatusBar();
}

function updateGraphStatusBar() {
    const bar = document.getElementById("graph-status-bar");
    const side = document.getElementById("graph-sidebar-stats");
    const txt = `${(graphState.clusters || []).length} Cluster | ${(graphState.cards || []).length} Notizen | ${(graphState.links || []).length} Verbindungen`;
    if (bar) bar.textContent = txt;
    if (side) side.textContent = txt;
}

function screenToWorld(sx, sy, canvas) {
    const cx = canvas.width / 2;
    const cy = canvas.height / 2;
    return {
        x: (sx - cx - graphView.panX) / graphView.zoom,
        y: (sy - cy - graphView.panY) / graphView.zoom,
    };
}

function setGraphZoom(newZoom) {
    graphView.zoom = Math.max(0.2, Math.min(3.0, newZoom));
    renderGraph();
}

function fitGraphToView() {
    const canvas = document.getElementById("graph-canvas");
    if (!canvas) return;
    canvas.width = canvas.parentElement.clientWidth || 800;
    canvas.height = canvas.parentElement.clientHeight || 500;
    const items = [...(graphState.cards || []), ...(graphState.clusters || [])];
    if (items.length === 0) {
        graphView = { panX: 0, panY: 0, zoom: 1.0 };
        return;
    }
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    items.forEach((it) => {
        minX = Math.min(minX, it.x || 0);
        maxX = Math.max(maxX, it.x || 0);
        minY = Math.min(minY, it.y || 0);
        maxY = Math.max(maxY, it.y || 0);
    });
    const spanW = Math.max(200, maxX - minX + 240);
    const spanH = Math.max(200, maxY - minY + 240);
    const zoom = Math.max(0.25, Math.min(1.5, Math.min(canvas.width / spanW, canvas.height / spanH)));
    const midX = (minX + maxX) / 2;
    const midY = (minY + maxY) / 2;
    graphView.zoom = zoom;
    graphView.panX = -midX * zoom;
    graphView.panY = -midY * zoom;
}

function renderClusterSidebar() {
    const list = document.getElementById("graph-clusters-list");
    if (!list) return;
    const term = (document.getElementById("graph-cluster-search")?.value || "").trim().toLowerCase();
    const visibleOnly = document.getElementById("graph-visible-only")?.checked ?? true;
    list.innerHTML = "";

    const clusters = [...(graphState.clusters || [])].sort((a, b) => (a.name || "").localeCompare(b.name || ""));
    clusters.forEach((cl) => {
        if (visibleOnly && cl.visible === false) return;
        if (term && !(cl.name || "").toLowerCase().includes(term)) return;

        const count = (graphState.cards || []).filter((c) => c.cluster_id === cl.id).length;
        const row = document.createElement("div");
        row.className = `graph-cluster-row ${selectedClusterId === cl.id ? "selected" : ""}`;

        const chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = cl.visible !== false;
        chk.addEventListener("click", (e) => e.stopPropagation());
        chk.addEventListener("change", async () => {
            cl.visible = chk.checked;
            await fetch(`${API_BASE}/graph/cluster/${encodeURIComponent(cl.id)}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ visible: cl.visible }),
            });
            renderClusterSidebar();
            renderGraph();
        });

        const dot = document.createElement("span");
        dot.className = "graph-cluster-dot";
        dot.style.backgroundColor = cl.color || "#a78bfa";

        const label = document.createElement("span");
        label.style.flex = "1";
        label.style.overflow = "hidden";
        label.style.textOverflow = "ellipsis";
        label.style.whiteSpace = "nowrap";
        label.textContent = `${cl.name} (${count})`;

        const delBtn = document.createElement("span");
        delBtn.textContent = "✕";
        delBtn.style.color = "#ef4444";
        delBtn.style.fontSize = "10px";
        delBtn.title = "Cluster löschen";
        delBtn.addEventListener("click", async (e) => {
            e.stopPropagation();
            if (!confirm(`Cluster '${cl.name}' wirklich löschen?`)) return;
            const res = await fetch(`${API_BASE}/graph/cluster/${encodeURIComponent(cl.id)}`, { method: "DELETE" });
            const d = await res.json();
            if (d.ok && d.state) {
                graphState = d.state;
                renderGraphAll();
            }
        });

        row.addEventListener("click", () => {
            selectedClusterId = cl.id;
            graphView.panX = -(cl.x || 0) * graphView.zoom;
            graphView.panY = -(cl.y || 0) * graphView.zoom;
            renderClusterSidebar();
            renderGraph();
        });

        row.appendChild(chk);
        row.appendChild(dot);
        row.appendChild(label);
        row.appendChild(delBtn);
        list.appendChild(row);
    });
}

function renderGraph() {
    const canvas = document.getElementById("graph-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    canvas.width = canvas.parentElement.clientWidth || 800;
    canvas.height = canvas.parentElement.clientHeight || 500;
    const w = canvas.width;
    const h = canvas.height;

    ctx.fillStyle = "#0a0f1c";
    ctx.fillRect(0, 0, w, h);

    ctx.save();
    ctx.translate(w / 2 + graphView.panX, h / 2 + graphView.panY);
    ctx.scale(graphView.zoom, graphView.zoom);

    const visibleClusterIds = new Set(
        (graphState.clusters || []).filter((c) => c.visible !== false).map((c) => c.id)
    );

    // Subtiles 20px-Raster im sichtbaren Ausschnitt
    const topLeft = screenToWorld(0, 0, canvas);
    const botRight = screenToWorld(w, h, canvas);
    const step = 40;
    ctx.strokeStyle = "#111a2e";
    ctx.lineWidth = 1 / graphView.zoom;
    const startX = Math.floor(topLeft.x / step) * step;
    const startY = Math.floor(topLeft.y / step) * step;
    for (let x = startX; x <= botRight.x; x += step) {
        ctx.beginPath();
        ctx.moveTo(x, topLeft.y);
        ctx.lineTo(x, botRight.y);
        ctx.stroke();
    }
    for (let y = startY; y <= botRight.y; y += step) {
        ctx.beginPath();
        ctx.moveTo(topLeft.x, y);
        ctx.lineTo(botRight.x, y);
        ctx.stroke();
    }

    // Cluster-Kreise (wie ClusterItem in items.py)
    (graphState.clusters || []).forEach((cl) => {
        if (cl.visible === false) return;
        const r = cl.radius || 220;
        const col = cl.color || "#a78bfa";
        ctx.beginPath();
        ctx.arc(cl.x || 0, cl.y || 0, r, 0, Math.PI * 2);
        ctx.fillStyle = hexToRgba(col, 0.08);
        ctx.fill();
        ctx.strokeStyle = hexToRgba(col, selectedClusterId === cl.id ? 0.85 : 0.35);
        ctx.lineWidth = (selectedClusterId === cl.id ? 2.5 : 1.5) / graphView.zoom;
        ctx.stroke();

        ctx.fillStyle = col;
        ctx.font = `bold ${Math.max(10, 12 / Math.sqrt(graphView.zoom))}px 'Segoe UI', sans-serif`;
        ctx.textAlign = "center";
        ctx.fillText(cl.name || "Cluster", cl.x || 0, (cl.y || 0) - r + 18);
    });

    const cardMap = {};
    (graphState.cards || []).forEach((c) => {
        if (!c.cluster_id || visibleClusterIds.has(c.cluster_id)) {
            cardMap[c.id] = c;
        }
    });

    // Verbindungen (wie EdgeItem in items.py)
    (graphState.links || []).forEach((l) => {
        const s = cardMap[l.source_id];
        const t = cardMap[l.target_id];
        if (!s || !t) return;
        const highlighted = selectedCardId && (l.source_id === selectedCardId || l.target_id === selectedCardId);
        ctx.beginPath();
        ctx.moveTo(s.x, s.y);
        ctx.lineTo(t.x, t.y);
        ctx.strokeStyle = highlighted ? "#38bdf8" : hexToRgba(s.color || "#334155", 0.38);
        ctx.lineWidth = (highlighted ? 2.0 : 1.2) / graphView.zoom;
        ctx.stroke();
    });

    // Vorschau-Linie beim Shift-Verbinden
    if (graphLinkSource) {
        const s = cardMap[graphLinkSource.id];
        if (s) {
            ctx.beginPath();
            ctx.moveTo(s.x, s.y);
            ctx.lineTo(graphPointerWorld.x, graphPointerWorld.y);
            ctx.setLineDash([5, 5]);
            ctx.strokeStyle = "#38bdf8";
            ctx.lineWidth = 2 / graphView.zoom;
            ctx.stroke();
            ctx.setLineDash([]);
        }
    }

    // Knoten (wie NodeItem in items.py: leuchtende kleine Punkte)
    const showLabels = graphView.zoom >= 0.7;
    Object.values(cardMap).forEach((c) => {
        const r = c.size === "klein" ? 4.5 : 7.5;
        const col = c.color || "#38bdf8";
        const isSel = selectedCardId === c.id;

        ctx.save();
        ctx.shadowColor = col;
        ctx.shadowBlur = isSel ? 18 : 12;
        ctx.beginPath();
        ctx.arc(c.x, c.y, r, 0, Math.PI * 2);
        ctx.fillStyle = col;
        ctx.fill();
        ctx.restore();

        ctx.beginPath();
        ctx.arc(c.x, c.y, r, 0, Math.PI * 2);
        ctx.strokeStyle = isSel ? "#ffffff" : "#cbd5e1";
        ctx.lineWidth = (isSel ? 2.2 : 1.2) / graphView.zoom;
        ctx.stroke();

        if (showLabels || isSel) {
            ctx.fillStyle = "#e2e8f0";
            ctx.font = `${isSel ? "bold " : ""}11px 'Segoe UI', sans-serif`;
            ctx.textAlign = "center";
            ctx.fillText((c.favorite ? "★ " : "") + (c.title || "Notiz"), c.x, c.y + r + 13);
        }
    });

    ctx.restore();
    renderGraphMiniMap(cardMap, canvas);
}

function renderGraphMiniMap(cardMap, mainCanvas) {
    const mm = document.getElementById("graph-minimap-canvas");
    if (!mm) return;
    const ctx = mm.getContext("2d");
    const mw = mm.width;
    const mh = mm.height;
    ctx.fillStyle = "#0a0f1c";
    ctx.fillRect(0, 0, mw, mh);

    const nodes = Object.values(cardMap);
    if (nodes.length === 0) return;

    let minX = -500, maxX = 500, minY = -400, maxY = 400;
    nodes.forEach((n) => {
        minX = Math.min(minX, n.x - 100);
        maxX = Math.max(maxX, n.x + 100);
        minY = Math.min(minY, n.y - 100);
        maxY = Math.max(maxY, n.y + 100);
    });
    const scale = Math.min(mw / (maxX - minX), mh / (maxY - minY));

    const toMm = (x, y) => ({
        x: (x - minX) * scale,
        y: (y - minY) * scale,
    });

    (graphState.links || []).forEach((l) => {
        const s = cardMap[l.source_id];
        const t = cardMap[l.target_id];
        if (!s || !t) return;
        const p1 = toMm(s.x, s.y);
        const p2 = toMm(t.x, t.y);
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.strokeStyle = "rgba(100,116,139,0.4)";
        ctx.lineWidth = 1;
        ctx.stroke();
    });

    nodes.forEach((n) => {
        const p = toMm(n.x, n.y);
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2, 0, Math.PI * 2);
        ctx.fillStyle = n.color || "#38bdf8";
        ctx.fill();
    });

    // Viewport-Rechteck
    const tl = screenToWorld(0, 0, mainCanvas);
    const br = screenToWorld(mainCanvas.width, mainCanvas.height, mainCanvas);
    const p1 = toMm(tl.x, tl.y);
    const p2 = toMm(br.x, br.y);
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 1;
    ctx.strokeRect(p1.x, p1.y, p2.x - p1.x, p2.y - p1.y);
}

function findGraphNodeAt(wx, wy) {
    const cards = graphState.cards || [];
    for (let i = cards.length - 1; i >= 0; i--) {
        const c = cards[i];
        const r = Math.max(12 / graphView.zoom, c.size === "klein" ? 8 : 12);
        const dx = wx - c.x;
        const dy = wy - c.y;
        if (Math.hypot(dx, dy) <= r) return c;
    }
    return null;
}

function onGraphMouseDown(e) {
    const canvas = document.getElementById("graph-canvas");
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;
    const world = screenToWorld(sx, sy, canvas);
    graphPointerWorld = world;

    const hit = findGraphNodeAt(world.x, world.y);
    if (hit) {
        selectedCardId = hit.id;
        loadNoteEditor(hit.id);
        if (e.shiftKey) {
            graphLinkSource = hit;
        } else {
            graphDragNode = hit;
        }
        renderGraph();
        return;
    }

    graphPanning = true;
    graphPanStart = { x: e.clientX - graphView.panX, y: e.clientY - graphView.panY };
}

function onGraphMouseMove(e) {
    const canvas = document.getElementById("graph-canvas");
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;
    const world = screenToWorld(sx, sy, canvas);
    graphPointerWorld = world;

    if (graphDragNode) {
        graphDragNode.x = world.x;
        graphDragNode.y = world.y;
        renderGraph();
    } else if (graphLinkSource) {
        renderGraph();
    } else if (graphPanning) {
        graphView.panX = e.clientX - graphPanStart.x;
        graphView.panY = e.clientY - graphPanStart.y;
        renderGraph();
    }
}

async function onGraphMouseUp(e) {
    if (graphLinkSource) {
        const canvas = document.getElementById("graph-canvas");
        if (canvas) {
            const rect = canvas.getBoundingClientRect();
            const world = screenToWorld(e.clientX - rect.left, e.clientY - rect.top, canvas);
            const target = findGraphNodeAt(world.x, world.y);
            if (target && target.id !== graphLinkSource.id) {
                await createGraphLink(graphLinkSource.id, target.id, "verweist_auf");
            }
        }
        graphLinkSource = null;
        renderGraph();
    }
    if (graphDragNode) {
        const moved = graphDragNode;
        graphDragNode = null;
        await fetch(`${API_BASE}/graph/card/${encodeURIComponent(moved.id)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ card: { x: moved.x, y: moved.y } }),
        });
    }
    graphPanning = false;
}

function onGraphDblClick(e) {
    const canvas = document.getElementById("graph-canvas");
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const world = screenToWorld(e.clientX - rect.left, e.clientY - rect.top, canvas);
    const hit = findGraphNodeAt(world.x, world.y);
    if (hit) {
        selectedCardId = hit.id;
        loadNoteEditor(hit.id);
        document.getElementById("note-input-title")?.focus();
        renderGraph();
    } else {
        createGraphCardAt(world.x, world.y);
    }
}

function onGraphWheel(e) {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
    setGraphZoom(graphView.zoom * factor);
}

async function createGraphCardAt(x, y) {
    let nearestCid = null;
    let nearestDist = Infinity;
    (graphState.clusters || []).forEach((cl) => {
        if (cl.visible === false) return;
        const d = Math.hypot(x - (cl.x || 0), y - (cl.y || 0));
        if (d < nearestDist) {
            nearestDist = d;
            nearestCid = cl.id;
        }
    });
    const res = await fetch(`${API_BASE}/graph/card`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            card: {
                title: "Neue Notiz",
                body: "",
                cluster_id: nearestCid,
                x,
                y,
                color: "#38bdf8",
            },
        }),
    });
    const data = await res.json();
    if (data.ok && data.state) {
        graphState = data.state;
        selectedCardId = data.card.id;
        renderGraphAll();
    }
}

function loadNoteEditor(cardId) {
    const modeLbl = document.getElementById("note-editor-mode-label");
    const clusterLbl = document.getElementById("note-editor-cluster-lbl");
    const titleEl = document.getElementById("note-input-title");
    const bodyEl = document.getElementById("note-input-body");
    const tagsEl = document.getElementById("note-input-tags");
    const favEl = document.getElementById("note-check-favorite");
    const clusterSel = document.getElementById("note-select-cluster");
    const linksList = document.getElementById("note-links-list");
    const targetSel = document.getElementById("link-target-card");

    if (clusterSel) {
        clusterSel.innerHTML = '<option value="">(ohne Cluster)</option>';
        (graphState.clusters || []).forEach((cl) => {
            const opt = document.createElement("option");
            opt.value = cl.id;
            opt.textContent = cl.name;
            clusterSel.appendChild(opt);
        });
    }

    if (targetSel) {
        targetSel.innerHTML = "";
        (graphState.cards || []).forEach((c) => {
            if (c.id === cardId) return;
            const opt = document.createElement("option");
            opt.value = c.id;
            opt.textContent = c.title || c.id.slice(0, 8);
            targetSel.appendChild(opt);
        });
    }

    const card = cardId ? (graphState.cards || []).find((c) => c.id === cardId) : null;
    if (!card) {
        if (modeLbl) modeLbl.textContent = "Keine Notiz gewählt";
        if (clusterLbl) clusterLbl.textContent = "Klicke auf einen Knoten im Graphen.";
        if (titleEl) titleEl.value = "";
        if (bodyEl) bodyEl.value = "";
        if (tagsEl) tagsEl.value = "";
        if (favEl) favEl.checked = false;
        if (linksList) linksList.innerHTML = "";
        return;
    }

    if (modeLbl) modeLbl.textContent = card.title || "Ohne Titel";
    const clObj = (graphState.clusters || []).find((c) => c.id === card.cluster_id);
    if (clusterLbl) clusterLbl.textContent = clObj ? `Cluster: ${clObj.name}` : "Cluster: –";
    if (titleEl) titleEl.value = card.title || "";
    if (bodyEl) bodyEl.value = card.body || "";
    if (tagsEl) tagsEl.value = (card.tags || []).join(", ");
    if (favEl) favEl.checked = Boolean(card.favorite);
    if (clusterSel) clusterSel.value = card.cluster_id || "";

    if (linksList) {
        linksList.innerHTML = "";
        const rels = (graphState.links || []).filter((l) => l.source_id === card.id || l.target_id === card.id);
        if (rels.length === 0) {
            linksList.innerHTML = '<div style="color:var(--text-muted);font-size:7.5pt;padding:2px;">Keine Verbindungen</div>';
        } else {
            rels.forEach((l) => {
                const otherId = l.source_id === card.id ? l.target_id : l.source_id;
                const other = (graphState.cards || []).find((c) => c.id === otherId);
                const item = document.createElement("div");
                item.className = "note-link-item";
                item.innerHTML = `<span>${escapeHtml(l.relation_type)} → <strong>${escapeHtml(other?.title || otherId)}</strong></span>`;
                const rm = document.createElement("span");
                rm.textContent = "✕";
                rm.style.color = "#ef4444";
                rm.style.cursor = "pointer";
                rm.addEventListener("click", async () => {
                    const res = await fetch(`${API_BASE}/graph/link/delete`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ link_id: l.id }),
                    });
                    const d = await res.json();
                    if (d.ok && d.state) {
                        graphState = d.state;
                        renderGraphAll();
                    }
                });
                item.appendChild(rm);
                linksList.appendChild(item);
            });
        }
    }
}

async function saveSelectedNote() {
    if (!selectedCardId) return;
    const title = document.getElementById("note-input-title")?.value.trim() || "Ohne Titel";
    const body = document.getElementById("note-input-body")?.value || "";
    const tags = (document.getElementById("note-input-tags")?.value || "")
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
    const clusterId = document.getElementById("note-select-cluster")?.value || null;
    const favorite = document.getElementById("note-check-favorite")?.checked || false;

    const res = await fetch(`${API_BASE}/graph/card/${encodeURIComponent(selectedCardId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            card: { title, body, tags, cluster_id: clusterId, favorite },
        }),
    });
    const d = await res.json();
    if (d.ok && d.state) {
        graphState = d.state;
        renderGraphAll();
    }
}

async function duplicateSelectedNote() {
    const card = (graphState.cards || []).find((c) => c.id === selectedCardId);
    if (!card) return;
    const res = await fetch(`${API_BASE}/graph/card`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            card: {
                title: `${card.title} (Kopie)`,
                body: card.body,
                cluster_id: card.cluster_id,
                tags: card.tags,
                color: card.color,
                x: (card.x || 0) + 30,
                y: (card.y || 0) + 30,
            },
        }),
    });
    const d = await res.json();
    if (d.ok && d.state) {
        graphState = d.state;
        selectedCardId = d.card.id;
        renderGraphAll();
    }
}

async function deleteSelectedNote() {
    if (!selectedCardId) return;
    if (!confirm("Notiz wirklich löschen?")) return;
    const res = await fetch(`${API_BASE}/graph/card/${encodeURIComponent(selectedCardId)}`, {
        method: "DELETE",
    });
    const d = await res.json();
    if (d.ok && d.state) {
        graphState = d.state;
        selectedCardId = null;
        renderGraphAll();
    }
}

async function addLinkFromEditor() {
    if (!selectedCardId) return;
    const targetId = document.getElementById("link-target-card")?.value;
    const relType = document.getElementById("link-relation-type")?.value || "verweist_auf";
    if (!targetId) return;
    await createGraphLink(selectedCardId, targetId, relType);
}

async function createGraphLink(sourceId, targetId, relationType) {
    const res = await fetch(`${API_BASE}/graph/link`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            link: { source_id: sourceId, target_id: targetId, relation_type: relationType },
        }),
    });
    const d = await res.json();
    if (d.ok && d.state) {
        graphState = d.state;
        renderGraphAll();
    }
}

function openClusterModal(clusterId) {
    editingClusterId = clusterId;
    document.getElementById("cluster-modal-title").textContent = clusterId ? "Cluster bearbeiten" : "Neuer Cluster";
    document.getElementById("new-cluster-name").value = "";
    document.getElementById("new-cluster-color").value = "#3b82f6";
    document.getElementById("new-cluster-color-val").textContent = "#3b82f6";
    document.getElementById("dialog-cluster-new").style.display = "flex";
    document.getElementById("new-cluster-name")?.focus();
}

async function saveClusterModal() {
    const name = (document.getElementById("new-cluster-name")?.value || "").trim();
    const color = document.getElementById("new-cluster-color")?.value || "#a78bfa";
    if (!name) return;
    const angle = (graphState.clusters || []).length * 1.1;
    const res = await fetch(`${API_BASE}/graph/cluster`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            cluster: {
                name,
                color,
                x: Math.cos(angle) * 280,
                y: Math.sin(angle) * 280,
            },
        }),
    });
    const d = await res.json();
    if (d.ok && d.state) {
        graphState = d.state;
        document.getElementById("dialog-cluster-new").style.display = "none";
        renderGraphAll();
    } else {
        alert(d.error || "Fehler beim Erstellen des Clusters.");
    }
}

async function openGraphStats() {
    const res = await fetch(`${API_BASE}/graph/statistics`);
    const d = await res.json();
    if (d.ok) {
        document.getElementById("stats-total-cards").textContent = d.total_cards;
        document.getElementById("stats-total-links").textContent = d.total_links;
        document.getElementById("stats-total-clusters").textContent = d.total_clusters;
        document.getElementById("stats-density").textContent = d.density;
        const tagsBox = document.getElementById("stats-tags-container");
        tagsBox.innerHTML = "";
        Object.entries(d.tags || {}).forEach(([tag, cnt]) => {
            const pill = document.createElement("span");
            pill.className = "tag-pill";
            pill.textContent = `${tag} (${cnt})`;
            tagsBox.appendChild(pill);
        });
        document.getElementById("dialog-graph-stats").style.display = "flex";
    }
}

async function openGraphOrphans() {
    const res = await fetch(`${API_BASE}/graph/orphans`);
    const d = await res.json();
    if (d.ok) {
        const list = document.getElementById("orphans-list");
        list.innerHTML = "";
        if ((d.orphans || []).length === 0) {
            list.innerHTML = '<div class="dialog-list-item" style="color:var(--text-muted);">Keine verwaisten Notizen vorhanden.</div>';
        } else {
            d.orphans.forEach((c) => {
                const row = document.createElement("div");
                row.className = "dialog-list-item";
                row.style.cursor = "pointer";
                row.innerHTML = `<strong>${escapeHtml(c.title || "Ohne Titel")}</strong>`;
                row.addEventListener("click", () => {
                    selectedCardId = c.id;
                    graphView.panX = -(c.x || 0) * graphView.zoom;
                    graphView.panY = -(c.y || 0) * graphView.zoom;
                    document.getElementById("dialog-graph-orphans").style.display = "none";
                    renderGraphAll();
                });
                list.appendChild(row);
            });
        }
        document.getElementById("dialog-graph-orphans").style.display = "flex";
    }
}

async function openGraphBackups() {
    const res = await fetch(`${API_BASE}/graph/backups`);
    const d = await res.json();
    if (d.ok) {
        const list = document.getElementById("graph-backups-list");
        list.innerHTML = "";
        if ((d.backups || []).length === 0) {
            list.innerHTML = '<div class="dialog-list-item" style="color:var(--text-muted);">Keine Sicherungen vorhanden.</div>';
        } else {
            d.backups.forEach((b) => {
                const row = document.createElement("div");
                row.className = "dialog-list-item";
                row.style.display = "flex";
                row.style.justifyContent = "space-between";
                row.innerHTML = `<span>${escapeHtml(b)}</span>`;
                const btn = document.createElement("button");
                btn.className = "btn-card-action";
                btn.textContent = "Wiederherstellen";
                btn.addEventListener("click", async () => {
                    const r = await fetch(`${API_BASE}/graph/backup/restore`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ backup_name: b }),
                    });
                    const resData = await r.json();
                    if (resData.ok && resData.state) {
                        graphState = resData.state;
                        document.getElementById("dialog-graph-backups").style.display = "none";
                        renderGraphAll();
                    }
                });
                row.appendChild(btn);
                list.appendChild(row);
            });
        }
        document.getElementById("dialog-graph-backups").style.display = "flex";
    }
}

async function saveGraphStateToServer() {
    try {
        const res = await fetch(`${API_BASE}/graph/state`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ state: graphState }),
        });
        const d = await res.json();
        if (d.ok) {
            document.getElementById("graph-status-bar").textContent = "Gespeichert · " + document.getElementById("graph-status-bar").textContent;
        }
    } catch (e) {
        alert("Fehler beim Speichern.");
    }
}

// ==========================================================================
// DECK (KARTENANSICHT – wie ui/deck_window.py + gesten/deck.py)
// ==========================================================================

const DECK_SHELF_Y = 0.86;
const DECK_CARD_RADIUS = 0.09;

function setupDeck() {
    document.getElementById("deck-btn-add")?.addEventListener("click", () => {
        deckCardSeq += 1;
        const x = 0.35 + 0.05 * (deckState.cards.length % 6);
        const y = 0.45;
        const card = {
            id: `card_${deckCardSeq}`,
            title: "Neue Karte",
            body: "Inhalt hier ...",
            label: "",
            x,
            y,
            home_x: x,
            home_y: y,
            angle: 0,
            scale: 1.0,
            z: deckCardSeq,
        };
        deckState.cards.push(card);
        deckState.last_interacted_card_id = card.id;
        saveDeckState();
        renderDeck();
    });

    document.getElementById("deck-btn-tidy")?.addEventListener("click", () => {
        deckState.cards.forEach((c, i) => {
            c.x = 0.15 + (i % 5) * 0.16;
            c.y = DECK_SHELF_Y - 0.02;
            c.angle = 0;
        });
        saveDeckState();
        renderDeck();
    });

    document.getElementById("deck-btn-reset")?.addEventListener("click", () => {
        deckState.cards.forEach((c) => {
            c.x = c.home_x ?? 0.5;
            c.y = c.home_y ?? 0.4;
            c.scale = 1.0;
            c.angle = 0;
        });
        deckState.strokes = [];
        hideDeckInlineEditor();
        saveDeckState();
        renderDeck();
    });

    document.getElementById("deck-btn-camera")?.addEventListener("click", () => {
        const btn = document.getElementById("deck-btn-camera");
        const st = document.getElementById("deck-status-text");
        if (st) st.textContent = "Kamera-Tracking ist nur in der nativen Desktop-App mit OpenCV verfügbar; Maussteuerung aktiv.";
        if (btn) btn.textContent = "Kamera: aus";
    });

    document.getElementById("deck-label-input")?.addEventListener("input", (e) => {
        const id = deckState.last_interacted_card_id;
        if (!id) return;
        const card = deckState.cards.find((c) => c.id === id);
        if (card) {
            card.label = e.target.value;
            renderDeck();
            saveDeckState();
        }
    });

    document.getElementById("deck-inline-textarea")?.addEventListener("input", (e) => {
        if (!deckState.editing_card) return;
        const card = deckState.cards.find((c) => c.id === deckState.editing_card);
        if (card) {
            card.body = e.target.value;
            renderDeck();
        }
    });

    document.getElementById("deck-btn-inline-close")?.addEventListener("click", hideDeckInlineEditor);
    document.getElementById("deck-btn-inline-delete")?.addEventListener("click", () => {
        if (!deckState.editing_card) return;
        deckState.cards = deckState.cards.filter((c) => c.id !== deckState.editing_card);
        hideDeckInlineEditor();
        saveDeckState();
        renderDeck();
    });

    const canvas = document.getElementById("deck-canvas");
    if (canvas) {
        canvas.addEventListener("mousedown", onDeckMouseDown);
        canvas.addEventListener("dblclick", onDeckDblClick);
        canvas.addEventListener("contextmenu", onDeckContextMenu);
        window.addEventListener("mousemove", onDeckMouseMove);
        window.addEventListener("mouseup", onDeckMouseUp);
    }

    window.addEventListener("keydown", (e) => {
        if (currentPage !== "deck") return;
        if (e.key === "Escape" && deckState.editing_card) {
            hideDeckInlineEditor();
        }
    });
}

async function loadDeckPage() {
    try {
        const res = await fetch(`${API_BASE}/deck/state`);
        const data = await res.json();
        if (data.ok && data.state && Array.isArray(data.state.cards) && data.state.cards.length > 0) {
            deckState.cards = data.state.cards;
            deckState.strokes = data.state.strokes || [];
        }
    } catch (e) {}
    renderDeck();
}

async function saveDeckState() {
    try {
        await fetch(`${API_BASE}/deck/state`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ cards: deckState.cards, strokes: deckState.strokes }),
        });
    } catch (e) {}
}

function deckNormPos(e, canvas) {
    const rect = canvas.getBoundingClientRect();
    return {
        x: Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width))),
        y: Math.max(0, Math.min(1, (e.clientY - rect.top) / Math.max(1, rect.height))),
    };
}

function deckCardAt(nx, ny) {
    const hits = deckState.cards.filter((c) => Math.hypot(c.x - nx, c.y - ny) <= DECK_CARD_RADIUS);
    if (hits.length === 0) return null;
    return hits.reduce((top, cur) => ((cur.z || 0) >= (top.z || 0) ? cur : top), hits[0]);
}

function spawnDeckParticles(nx, ny, count = 10) {
    for (let i = 0; i < count; i++) {
        const a = (i / count) * Math.PI * 2;
        const sp = 0.004 + (i % 3) * 0.002;
        deckState.particles.push({
            x: nx,
            y: ny,
            vx: Math.cos(a) * sp,
            vy: Math.sin(a) * sp,
            life: 24,
            color: "#7dd3fc",
        });
    }
    if (!deckAnimFrame) runDeckParticles();
}

function runDeckParticles() {
    deckState.particles = deckState.particles.filter((p) => {
        p.x += p.vx;
        p.y += p.vy;
        p.life -= 1;
        return p.life > 0;
    });
    renderDeck();
    if (deckState.particles.length > 0) {
        deckAnimFrame = requestAnimationFrame(runDeckParticles);
    } else {
        deckAnimFrame = null;
    }
}

function showDeckInlineEditor(card) {
    const editor = document.getElementById("deck-inline-editor");
    const textarea = document.getElementById("deck-inline-textarea");
    const canvas = document.getElementById("deck-canvas");
    if (!editor || !textarea || !canvas) return;
    deckState.editing_card = card.id;
    card.scale = Math.min((card.scale || 1.0) + 0.08, 1.5);
    textarea.value = card.body || "";

    const w = canvas.width || canvas.parentElement.clientWidth || 800;
    const h = canvas.height || canvas.parentElement.clientHeight || 500;
    const bw = Math.min(380, Math.round(w * 0.35));
    const bh = Math.max(130, Math.round(h * 0.25));
    const left = Math.max(12, Math.min(w - bw - 12, Math.round(card.x * w - bw / 2)));
    const top = Math.max(12, Math.min(h - bh - 12, Math.round(card.y * h - bh / 2 + 20)));

    editor.style.width = `${bw}px`;
    editor.style.height = `${bh}px`;
    editor.style.left = `${left}px`;
    editor.style.top = `${top}px`;
    editor.style.display = "flex";
    textarea.focus();
    renderDeck();
}

function hideDeckInlineEditor() {
    const editor = document.getElementById("deck-inline-editor");
    if (editor) editor.style.display = "none";
    if (deckState.editing_card) {
        deckState.editing_card = null;
        saveDeckState();
        renderDeck();
    }
}

function renderDeck() {
    const canvas = document.getElementById("deck-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    canvas.width = canvas.parentElement.clientWidth || 800;
    canvas.height = canvas.parentElement.clientHeight || 500;
    const w = canvas.width;
    const h = canvas.height;

    ctx.fillStyle = "#0b1220";
    ctx.fillRect(0, 0, w, h);

    // Shelf-Linie (wie DeckCanvas._draw_shelf)
    const shelfPy = Math.round(DECK_SHELF_Y * h);
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, shelfPy);
    ctx.lineTo(w, shelfPy);
    ctx.stroke();
    ctx.fillStyle = "#94a3b8";
    ctx.font = "11px 'Segoe UI', sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("Shelf", 8, shelfPy + 16);

    // Karten sortiert nach Z
    const sorted = [...deckState.cards].sort((a, b) => (a.z || 0) - (b.z || 0));
    const cardW = Math.min(220, Math.round(w * 0.22));
    const cardH = Math.round(cardW * 0.62);

    sorted.forEach((c) => {
        const cx = c.x * w;
        const cy = c.y * h;
        const isGrabbed = deckDragCard && deckDragCard.id === c.id;
        const isSelected = deckState.last_interacted_card_id === c.id;

        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(c.angle || 0);
        ctx.scale(c.scale || 1.0, c.scale || 1.0);

        ctx.fillStyle = "#1e293b";
        ctx.strokeStyle = isGrabbed || isSelected ? "#38bdf8" : "#334155";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.roundRect(-cardW / 2, -cardH / 2, cardW, cardH, 10);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = "#e2e8f0";
        ctx.font = "bold 12px 'Segoe UI', sans-serif";
        ctx.textAlign = "left";
        ctx.fillText(c.title || "Karte", -cardW / 2 + 10, -cardH / 2 + 20);

        if (c.label) {
            ctx.fillStyle = "#94a3b8";
            ctx.font = "10px 'Segoe UI', sans-serif";
            ctx.textAlign = "center";
            ctx.fillText(c.label, 0, -cardH / 2 + 38);
        }

        ctx.fillStyle = "#94a3b8";
        ctx.font = "10px 'Segoe UI', sans-serif";
        ctx.textAlign = "left";
        const bodyPreview = (c.body || "").slice(0, 80);
        ctx.fillText(bodyPreview, -cardW / 2 + 10, -cardH / 2 + 54, cardW - 20);

        ctx.restore();
    });

    // Ink-Strokes
    (deckState.strokes || []).forEach((s) => {
        if (!s.points || s.points.length < 2) return;
        ctx.strokeStyle = s.color || "#38bdf8";
        ctx.lineWidth = 3;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.beginPath();
        ctx.moveTo(s.points[0][0] * w, s.points[0][1] * h);
        for (let i = 1; i < s.points.length; i++) {
            ctx.lineTo(s.points[i][0] * w, s.points[i][1] * h);
        }
        ctx.stroke();
    });

    // Partikel
    deckState.particles.forEach((p) => {
        ctx.fillStyle = p.color;
        ctx.beginPath();
        ctx.arc(p.x * w, p.y * h, 4 * (p.life / 24), 0, Math.PI * 2);
        ctx.fill();
    });
}

function onDeckMouseDown(e) {
    const canvas = document.getElementById("deck-canvas");
    if (!canvas) return;
    const pos = deckNormPos(e, canvas);

    if (document.getElementById("deck-check-ink")?.checked && e.button === 0) {
        deckInkDrawing = true;
        deckCurrentStroke = { color: "#38bdf8", points: [[pos.x, pos.y]] };
        deckState.strokes.push(deckCurrentStroke);
        return;
    }

    const hit = deckCardAt(pos.x, pos.y);
    if (deckState.editing_card && (!hit || hit.id !== deckState.editing_card)) {
        hideDeckInlineEditor();
    }
    if (hit && e.button === 0) {
        deckCardSeq += 1;
        hit.z = deckCardSeq;
        deckState.last_interacted_card_id = hit.id;
        document.getElementById("deck-label-input").value = hit.label || "";
        deckDragCard = hit;
        deckDragOffset = { x: hit.x - pos.x, y: hit.y - pos.y };
        spawnDeckParticles(hit.x, hit.y, 8);
        renderDeck();
    }
}

function onDeckMouseMove(e) {
    const canvas = document.getElementById("deck-canvas");
    if (!canvas) return;
    const pos = deckNormPos(e, canvas);

    if (deckInkDrawing && deckCurrentStroke) {
        deckCurrentStroke.points.push([pos.x, pos.y]);
        renderDeck();
        return;
    }

    if (deckDragCard) {
        deckDragCard.x = Math.max(0.05, Math.min(0.95, pos.x + deckDragOffset.x));
        deckDragCard.y = Math.max(0.05, Math.min(DECK_SHELF_Y - 0.02, pos.y + deckDragOffset.y));
        renderDeck();
    }
}

function onDeckMouseUp() {
    if (deckInkDrawing) {
        deckInkDrawing = false;
        deckCurrentStroke = null;
        saveDeckState();
    }
    if (deckDragCard) {
        deckDragCard = null;
        saveDeckState();
        renderDeck();
    }
}

function onDeckDblClick(e) {
    const canvas = document.getElementById("deck-canvas");
    if (!canvas) return;
    const pos = deckNormPos(e, canvas);
    const hit = deckCardAt(pos.x, pos.y);
    if (hit) showDeckInlineEditor(hit);
}

function onDeckContextMenu(e) {
    e.preventDefault();
    const canvas = document.getElementById("deck-canvas");
    if (!canvas) return;
    const pos = deckNormPos(e, canvas);
    const hit = deckCardAt(pos.x, pos.y);
    if (hit && confirm(`Karte '${hit.title}' entfernen?`)) {
        deckState.cards = deckState.cards.filter((c) => c.id !== hit.id);
        saveDeckState();
        renderDeck();
    }
}

// ==========================================================================
// EINSTELLUNGEN
// ==========================================================================

function setupSettings() {
    const form = document.getElementById("full-settings-form");
    form?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const updates = {
            auto_tools: document.getElementById("set-auto-tools").checked,
            auto_speak: document.getElementById("set-auto-speak").checked,
            tts_voice: document.getElementById("set-tts-voice").value,
            tts_rate: parseInt(document.getElementById("set-tts-rate").value, 10) || 0,
            speech_recognition_enabled: false,
            allow_all_pc_actions: document.getElementById("set-allow-pc").checked,
            theme_mode: document.getElementById("set-theme-mode").value,
            font_size: parseInt(document.getElementById("set-font-size").value, 10) || 10,
            background_color: document.getElementById("set-bg-color").value,
            accent_color: document.getElementById("set-accent-color").value,
            sammler_kontakt: document.getElementById("set-sammler-kontakt").value.trim(),
        };

        try {
            const res = await fetch(`${API_BASE}/settings`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ updates }),
            });
            const data = await res.json();
            if (data.ok) {
                settings = { ...settings, ...updates };
                applySettings();
                alert("Oberflächeneinstellungen gespeichert.");
            } else {
                alert(data.error || "Fehler beim Speichern.");
            }
        } catch (err) {
            alert("Fehler beim Speichern der Einstellungen.");
        }
    });

    document.getElementById("set-bg-color")?.addEventListener("input", (e) => {
        document.getElementById("set-bg-color-label").textContent = e.target.value;
    });
    document.getElementById("set-accent-color")?.addEventListener("input", (e) => {
        document.getElementById("set-accent-color-label").textContent = e.target.value;
    });

    document.getElementById("btn-reset-colors")?.addEventListener("click", () => {
        document.getElementById("set-bg-color").value = "#090d16";
        document.getElementById("set-bg-color-label").textContent = "#090d16";
        document.getElementById("set-accent-color").value = "#3b82f6";
        document.getElementById("set-accent-color-label").textContent = "#3b82f6";
        document.getElementById("set-theme-mode").value = "dunkel";
    });

    document.getElementById("btn-toggle-emergency")?.addEventListener("click", async () => {
        const btn = document.getElementById("btn-toggle-emergency");
        const isBlocked = btn.dataset.blocked === "true";
        if (isBlocked && !confirm("Soll der Not-Aus aufgehoben werden? Riskante Aktionen benötigen weiterhin eine Einzelbestätigung.")) {
            return;
        }
        const res = await fetch(`${API_BASE}/security/toggle`, { method: "POST" });
        const d = await res.json();
        if (d.ok) updateSecurityUI(d);
    });
}

function updateSecurityUI(sec) {
    const lbl = document.getElementById("set-security-status");
    const btn = document.getElementById("btn-toggle-emergency");
    if (lbl) lbl.textContent = sec.text || "Bereit";
    if (btn) {
        btn.dataset.blocked = String(Boolean(sec.blocked));
        btn.textContent = sec.blocked ? "PC-Steuerung freigeben" : "Not-Aus aktivieren";
    }
}

async function loadSettings() {
    try {
        const res = await fetch(`${API_BASE}/settings`);
        const data = await res.json();
        if (data.ok) {
            settings = { ...settings, ...data.settings };
            const voiceSel = document.getElementById("set-tts-voice");
            if (voiceSel && Array.isArray(data.tts_voices)) {
                voiceSel.innerHTML = '<option value="">System-Standard</option>';
                data.tts_voices.forEach((v) => {
                    const opt = document.createElement("option");
                    opt.value = v.name;
                    opt.textContent = `${v.name} (${v.kultur || ""})`;
                    voiceSel.appendChild(opt);
                });
            }
            if (data.security) updateSecurityUI(data.security);
            applySettings();
        }
    } catch (e) {}
}

async function loadSettingsPage() {
    await loadSettings();
    document.getElementById("set-auto-tools").checked = Boolean(settings.auto_tools);
    document.getElementById("set-auto-speak").checked = Boolean(settings.auto_speak);
    document.getElementById("set-tts-voice").value = settings.tts_voice || "";
    document.getElementById("set-tts-rate").value = String(settings.tts_rate ?? 0);
    document.getElementById("set-allow-pc").checked = Boolean(settings.allow_all_pc_actions);
    document.getElementById("set-theme-mode").value = settings.theme_mode || "dunkel";
    document.getElementById("set-font-size").value = String(settings.font_size || 10);

    const bg = settings.background_color && settings.background_color !== "#0b1220" ? settings.background_color : "#090d16";
    const acc = settings.accent_color || "#3b82f6";
    document.getElementById("set-bg-color").value = bg;
    document.getElementById("set-bg-color-label").textContent = bg;
    document.getElementById("set-accent-color").value = acc;
    document.getElementById("set-accent-color-label").textContent = acc;
    document.getElementById("set-sammler-kontakt").value = settings.sammler_kontakt || "";

    try {
        const res = await fetch(`${API_BASE}/system/info`);
        const info = await res.json();
        if (info.ok) {
            document.getElementById("about-version").textContent = `TET ${info.version}`;
            document.getElementById("about-user-dir").textContent = info.user_data_path || "-";
            document.getElementById("about-platform").textContent = `${info.platform} (Python ${info.python_version})`;
        }
    } catch (e) {}
}

function applySettings() {
    const chkTools = document.getElementById("chk-auto-tools");
    const chkSpeak = document.getElementById("chk-auto-speak");
    if (chkTools) chkTools.checked = Boolean(settings.auto_tools);
    if (chkSpeak) chkSpeak.checked = Boolean(settings.auto_speak);

    document.body.classList.toggle("theme-light", settings.theme_mode === "hell");
    document.documentElement.style.setProperty("--font-size", `${settings.font_size || 10}pt`);

    if (settings.theme_mode !== "hell" && settings.background_color && settings.background_color !== "#0b1220") {
        document.documentElement.style.setProperty("--bg-primary", settings.background_color);
    } else if (settings.theme_mode === "hell") {
        document.documentElement.style.removeProperty("--bg-primary");
    }
    if (settings.accent_color) {
        document.documentElement.style.setProperty("--accent", settings.accent_color);
    }
}

// ==========================================================================
// HILFSFUNKTIONEN
// ==========================================================================

function formatSize(bytes) {
    if (bytes === null || bytes === undefined) return "-";
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function escapeHtml(text) {
    if (!text) return "";
    const div = document.createElement("div");
    div.textContent = String(text);
    return div.innerHTML;
}

function hexToRgba(hex, alpha) {
    const clean = (hex || "#38bdf8").replace("#", "");
    if (clean.length !== 6) return `rgba(56, 189, 248, ${alpha})`;
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
