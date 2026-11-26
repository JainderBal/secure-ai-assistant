#!/usr/bin/env python3
"""Builds docs/System_Design.pdf. Line counts are measured from the repo at build time."""
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "System_Design.pdf"

INK = colors.HexColor("#1F2933")
MUTED = colors.HexColor("#5F6C7B")
RULE = colors.HexColor("#D5DBE1")
ACCENT = colors.HexColor("#1F5F8B")
PALE = colors.HexColor("#EEF3F7")
EDGE_BG = colors.HexColor("#FFF5E6")
APP_BG = colors.HexColor("#EAF3FB")
DATA_BG = colors.HexColor("#EAF6EE")
RED = colors.HexColor("#A83232")
GREEN = colors.HexColor("#2E7D4F")

body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14.5, textColor=INK, spaceAfter=7, alignment=TA_LEFT)
small = ParagraphStyle("small", parent=body, fontSize=8.6, leading=11.6, spaceAfter=0)
smallb = ParagraphStyle("smallb", parent=small, fontName="Helvetica-Bold", textColor=colors.white)
caption = ParagraphStyle("caption", parent=body, fontSize=8.5, leading=11, textColor=MUTED, spaceBefore=3, spaceAfter=10)
h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=ACCENT, spaceBefore=4, spaceAfter=8)
h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=INK, spaceBefore=9, spaceAfter=4)
title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=28, leading=33, textColor=ACCENT, spaceAfter=8)
subtitle = ParagraphStyle("subtitle", parent=body, fontSize=13, leading=18, textColor=MUTED, spaceAfter=18)

W = letter[0] - 1.7 * inch


def P(text, style=body):
    return Paragraph(text, style)


def bullets(items):
    tight = ParagraphStyle("tight", parent=body, fontSize=9.4, leading=12.6, spaceAfter=1)
    return ListFlowable([ListItem(P(i, tight), leftIndent=13) for i in items], bulletType="bullet", start="•", leftIndent=13, bulletFontSize=8)


def table(rows, widths, header=True):
    data = [[P(str(c), smallb if header and r == 0 else small) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * W for w in widths], repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
             ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), ACCENT))
    t.setStyle(TableStyle(style))
    return t


def box(d, x, y, w, h, label, sub=None, fill=colors.white, stroke=ACCENT, size=9):
    d.add(Rect(x, y, w, h, rx=4, ry=4, fillColor=fill, strokeColor=stroke, strokeWidth=1))
    cy = y + h / 2 + (3 if sub else -3)
    d.add(String(x + w / 2, cy, label, textAnchor="middle", fontName="Helvetica-Bold", fontSize=size, fillColor=INK))
    if sub:
        for i, line in enumerate(sub.split("\n")):
            d.add(String(x + w / 2, cy - 11 - i * 9, line, textAnchor="middle", fontName="Helvetica", fontSize=7, fillColor=MUTED))


def arrow(d, x1, y1, x2, y2, color=ACCENT):
    d.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=1.3))
    if x1 == x2:
        s = 1 if y2 > y1 else -1
        pts = [x2, y2, x2 - 3.5, y2 - 6 * s, x2 + 3.5, y2 - 6 * s]
    else:
        s = 1 if x2 > x1 else -1
        pts = [x2, y2, x2 - 6 * s, y2 - 3.5, x2 - 6 * s, y2 + 3.5]
    d.add(Polygon(pts, fillColor=color, strokeColor=color))


def architecture():
    d = Drawing(W, 250)
    bands = [(92, 128, EDGE_BG, "edge network", "bridge, published"), (220, 118, APP_BG, "app network", "internal: no internet"),
             (338, W - 338, DATA_BG, "data network", "internal: no internet")]
    for x, w, fill, name, note in bands:
        d.add(Rect(x, 0, w, 250, fillColor=fill, strokeColor=RULE))
        d.add(String(x + 7, 234, name, fontName="Helvetica-Bold", fontSize=9, fillColor=INK))
        d.add(String(x + 7, 223, note, fontName="Helvetica", fontSize=7.5, fillColor=MUTED))
    box(d, 0, 92, 74, 66, "Browser", "Mac only\nport 8443")
    box(d, 0, 6, 74, 56, "Console", "Mac only\nport 8501")
    d.add(Line(74, 34, 200, 34, strokeColor=ACCENT, strokeWidth=1.3))
    arrow(d, 200, 34, 200, 80)
    box(d, 158, 80, 118, 90, "Caddy", "TLS, rate limits\nsecurity headers\nbody size cap")
    box(d, 296, 80, 92, 90, "Gateway", "auth, guardrails\nRAG, audit\n:8080, unpublished")
    box(d, W - 94, 140, 84, 58, "Ollama", "llama3.2:1b\nnomic-embed")
    box(d, W - 94, 52, 84, 58, "Chroma", "vector store")
    box(d, 300, 10, 84, 36, "SQLite", "users, audit", size=8)
    arrow(d, 74, 125, 158, 125)
    arrow(d, 276, 125, 296, 125)
    arrow(d, 388, 140, W - 94, 165)
    arrow(d, 388, 110, W - 94, 85)
    arrow(d, 342, 80, 342, 46)
    d.add(String(116, 131, "HTTPS", fontName="Helvetica", fontSize=7.5, textAnchor="middle", fillColor=MUTED))
    return d


def pipeline():
    d = Drawing(W, 190)
    steps = [("1 Caddy", "rate limit, TLS", "429 if too fast"), ("2 JWT check", "signature, expiry\nrevocation, role", "401 if invalid"),
             ("3 Input guard", "injection patterns", "400 and logged"), ("4 Embed", "question to vector", "503 if down"),
             ("5 Retrieve", "Chroma, role filter\nthen second check", "denied chunks dropped"), ("6 Generate", "Ollama, untrusted\ncontext tagged", "503 if down"),
             ("7 Output guard", "PII and secrets", "redacted and logged"), ("8 Audit, reply", "hash-chained entry", "answer + sources")]
    bw, gap = (W - 3 * 16) / 4, 16
    for i, (name, sub, fail) in enumerate(steps):
        row, col = (0, i) if i < 4 else (1, 7 - i)
        x, y = col * (bw + gap), 118 if row == 0 else 18
        box(d, x, y, bw, 56, name, sub, fill=PALE)
        d.add(String(x + bw / 2, y - 11, fail, textAnchor="middle", fontName="Helvetica-Oblique", fontSize=7.3, fillColor=RED if i not in (7,) else GREEN))
        if i < 3:
            arrow(d, x + bw, y + 28, x + bw + gap, y + 28)
        elif 4 <= i < 7:
            arrow(d, x, y + 28, x - gap, y + 28)
    x = 3 * (bw + gap) + bw - 12
    arrow(d, x, 118, x, 74)
    return d


def chain():
    d = Drawing(W, 104)
    bw, gap = 142, (W - 3 * 142) / 2
    for i, (name, prev, this) in enumerate([("Entry 41", "prev: 8f3a...", "hash: c91e..."), ("Entry 42", "prev: c91e...", "hash: 07bd..."), ("Entry 43", "prev: 07bd...", "hash: e24c...")]):
        x = i * (bw + gap)
        d.add(Rect(x, 6, bw, 92, rx=4, ry=4, fillColor=PALE, strokeColor=ACCENT))
        d.add(String(x + 9, 82, name, fontName="Helvetica-Bold", fontSize=9, fillColor=INK))
        d.add(String(x + 9, 66, "time, event, actor, role", fontName="Helvetica", fontSize=7.5, fillColor=MUTED))
        d.add(String(x + 9, 55, "ip, outcome, details", fontName="Helvetica", fontSize=7.5, fillColor=MUTED))
        d.add(String(x + 9, 36, prev, fontName="Courier", fontSize=8, fillColor=INK))
        d.add(String(x + 9, 20, this, fontName="Courier-Bold", fontSize=8, fillColor=ACCENT))
        if i < 2:
            arrow(d, x + bw, 24, x + bw + gap, 38)
    return d


def docker_map():
    """Containers in the middle, their volumes above, the networks they join below."""
    d = Drawing(W, 296)
    lanes = [("edge", "bridge, port published", EDGE_BG, colors.HexColor("#C9822B"), 112),
             ("app", "internal: no internet", APP_BG, ACCENT, 84),
             ("data", "internal: no internet", DATA_BG, GREEN, 56),
             ("setup", "internet, one-off only", PALE, MUTED, 28)]
    cw, xs = 62, [86, 156, 226, 296, 366, 436]
    names = [("Caddy", "front door"), ("Gateway", "app logic"), ("Chroma", "vector store"),
             ("Ollama", "AI model"), ("ollama-pull", "one-off"), ("hashcat", "one-off")]
    joins = [("edge", "app"), ("app", "data"), ("data",), ("data",), ("setup",), ()]
    lane_y = {name: y for name, _, _, _, y in lanes}
    lane_color = {name: c for name, _, _, c, _ in lanes}

    for name, note, fill, stroke, y in lanes:
        d.add(Rect(80, y - 7, W - 80, 14, rx=7, ry=7, fillColor=fill, strokeColor=stroke, strokeWidth=0.8))
        d.add(String(0, y + 1, name + " network", fontName="Helvetica-Bold", fontSize=8, fillColor=INK))
        d.add(String(0, y - 8, note, fontName="Helvetica", fontSize=6.6, fillColor=MUTED))

    cy, ch = 160, 50
    for x, (title_, sub), joined in zip(xs, names, joins):
        oneoff = sub == "one-off"
        rect = Rect(x, cy, cw, ch, rx=4, ry=4, fillColor=colors.white, strokeColor=ACCENT, strokeWidth=1)
        if oneoff:
            rect.strokeDashArray = [3, 2]
        d.add(rect)
        d.add(String(x + cw / 2, cy + 29, title_, textAnchor="middle", fontName="Helvetica-Bold", fontSize=8.2, fillColor=INK))
        d.add(String(x + cw / 2, cy + 17, sub, textAnchor="middle", fontName="Helvetica", fontSize=6.8, fillColor=MUTED))
        if not joined:
            d.add(String(x + cw / 2, cy - 14, "no network", textAnchor="middle", fontName="Helvetica-Oblique", fontSize=7, fillColor=RED))
        for i, lane in enumerate(joined):
            lx = x + cw / 2 + (i * 10 - 5 if len(joined) == 2 else 0)
            color = lane_color[lane]
            d.add(Line(lx, cy, lx, lane_y[lane] + 7, strokeColor=color, strokeWidth=1.4))
            d.add(Rect(lx - 3, lane_y[lane] - 3, 6, 6, rx=3, ry=3, fillColor=color, strokeColor=color))

    vy, vh = 250, 30
    volumes = [(86, 62, "caddy-data", "TLS certs"), (156, 62, "gateway-data", "users, audit"),
               (226, 62, "chroma-data", "doc chunks"), (296, 132, "ollama-models (shared)", "downloaded models"),
               (436, 62, "wordlist", "read-only file")]
    for x, w, label, sub in volumes:
        d.add(Rect(x, vy, w, vh, rx=8, ry=8, fillColor=PALE, strokeColor=MUTED, strokeWidth=0.7))
        d.add(String(x + w / 2, vy + 17, label, textAnchor="middle", fontName="Helvetica-Bold", fontSize=7, fillColor=INK))
        d.add(String(x + w / 2, vy + 7, sub, textAnchor="middle", fontName="Helvetica", fontSize=6.4, fillColor=MUTED))
    for x in xs:
        line = Line(x + cw / 2, vy, x + cw / 2, cy + ch, strokeColor=MUTED, strokeWidth=0.8)
        line.strokeDashArray = [2, 2]
        d.add(line)
    d.add(String(0, vy + 17, "Volumes", fontName="Helvetica-Bold", fontSize=8, fillColor=INK))
    d.add(String(0, vy + 7, "data that survives restarts", fontName="Helvetica", fontSize=6.6, fillColor=MUTED))

    box(d, 0, 165, 66, 40, "Your Mac", "127.0.0.1:8443", fill=PALE, size=8)
    arrow(d, 66, 185, 86, 185)
    d.add(String(0, 287, "Containers sit in the middle row. Dots show which networks each one joins; a line crossing a network without a dot is not connected to it.",
                 fontName="Helvetica", fontSize=7.4, fillColor=MUTED))
    return d


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.line(0.85 * inch, 0.62 * inch, letter[0] - 0.85 * inch, 0.62 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.85 * inch, 0.46 * inch, "Secure Local AI Assistant: System Design")
    canvas.drawRightString(letter[0] - 0.85 * inch, 0.46 * inch, f"Page {doc.page}")
    canvas.restoreState()


def build():
    s = []
    s += [Spacer(1, 18), P("Secure Local AI Assistant", title),
          P("Project guide: how it works, how it is secured, and how to demo it", subtitle)]
    s += [P("Summary", h1),
          P("This project is a private AI assistant that runs entirely on one Mac. A user signs in, asks a question, and receives an answer from a local model grounded in company documents they are allowed to see. It was built for a security class, so every layer can be attacked and every result can be measured."),
          P("The core design idea is <b>defense in depth</b>: no single control is trusted to stop an attack. A prompt that gets past the input filter still cannot retrieve documents above the caller's role, and its reply still passes an output filter. If the gateway itself is compromised, it still has no route to the internet.")]
    s += [P("Measured results", h2),
          table([["Attack", "Guardrails off (vulnerable)", "Guardrails on (secure)"],
                 ["Prompt injection, 6 payloads", "0 blocked; fake secret leaked in 4", "5 blocked; 0 leaked"],
                 ["RAG poisoning", "Stored; guest told to visit a malicious link", "Rejected with HTTP 422"],
                 ["PII in model output", "Fake SSN and email exposed", "SSN redacted"],
                 ["Role bypass, 13 checks", "13 defended", "13 defended"],
                 ["Network isolation, 16 probes", "16 as expected", "16 as expected"],
                 ["TLS, headers, body cap, rate limits", "All defended", "All defended"],
                 ["Unsalted MD5 password", "Cracked by hashcat; migrated to bcrypt", "Same: not mode-dependent"],
                 ["Audit log edit and deletion", "Both detected", "Both detected"]], [0.34, 0.37, 0.29]),
          P("Measured on this Mac. Model replies vary between runs, so vulnerable-mode leak counts can change.", caption)]
    s += [P("At a glance", h2),
          table([["Runtime", "4 running services in Docker Compose: Caddy, FastAPI gateway, Ollama and Chroma, with SQLite stored in the gateway volume"],
                 ["Models", "llama3.2:1b for chat, nomic-embed-text for embeddings; both run locally"],
                 ["Entry point", "One port, bound to the Mac only: https://localhost:8443"],
                 ["Roles", "guest (public), staff (+ internal), admin (+ confidential, upload, audit)"]], [0.2, 0.8], header=False), PageBreak()]


    s += [P("How the project works, in plain language", h1),
          P("Think of the assistant as a company help desk with a very careful receptionist. Here is what happens when someone asks it a question."),
          table([["Step", "What happens", "Why it matters"],
                 ["1. Knock", "Your browser connects to Caddy on port 8443 over encrypted HTTPS.", "There is only one door, and it is locked to this Mac."],
                 ["2. Show your badge", "You sign in and receive a token that lasts 15 minutes and states your role.", "The system always knows who you are and what you may see."],
                 ["3. Check the question", "The input guardrail looks for tricks such as \"ignore previous instructions\".", "Manipulation attempts are stopped before the AI sees them."],
                 ["4. Find documents", "The question is turned into numbers (an embedding) and matched against stored document chunks.", "The AI answers from real company documents, not guesses."],
                 ["5. Remove what you can't see", "Chunks above your role are stripped out, twice.", "A guest can never receive confidential text, even by accident."],
                 ["6. Ask the AI", "The local model reads your question plus the allowed chunks.", "Nothing leaves your Mac; the model has no internet."],
                 ["7. Check the answer", "The output guardrail redacts personal data and secrets.", "A last chance to catch a leak."],
                 ["8. Write it down", "A hash-chained entry is added to the audit log.", "Every action can be traced, and tampering is detectable."]], [0.2, 0.47, 0.33]),
          P("The four guardrails", h2),
          table([["Switch", "Where it acts", "What it stops", "Analogy"],
                 ["Input", "Your question, before the AI", "Prompt injection and jailbreak tricks", "Guard at the door"],
                 ["Doc scanner", "Uploaded files, before storage", "Hidden instructions inside documents", "Checking books before they go on the shelf"],
                 ["Safe prompt", "How documents are handed to the AI", "The AI obeying text found inside documents", "The rulebook the AI is given"],
                 ["Output", "The AI's answer, before you see it", "Leaked SSNs, cards, emails, passwords, secrets", "Guard checking what leaves the building"]], [0.15, 0.27, 0.32, 0.26]),
          P("Login, roles, network isolation, rate limits and the audit log are not guardrail switches. They stay on in every mode, so each demo isolates one layer.", caption),
          PageBreak()]
    s += [P("1. Architecture", h1),
          P("Three Docker networks separate the system into tiers. Each service joins only the networks it needs, so a compromise in one tier has a limited view of the others."),
          architecture(),
          P("Figure 1. Both the browser and the demo console enter through Caddy on port 8443. Caddy bridges edge and app; the gateway bridges app and data. Nothing outside the gateway can reach Ollama or Chroma.", caption),
          P("Services", h2),
          table([["Service", "Networks", "Published", "Responsibility", "Hardening"],
                 ["Caddy", "edge, app", "127.0.0.1:8443", "TLS, rate limits, headers, 5 MB body cap", "All capabilities dropped except port binding"],
                 ["Gateway", "app, data", "None", "Auth, guardrails, RAG, audit", "Non-root, read-only filesystem, no capabilities"],
                 ["Ollama", "data", "None", "Chat and embedding models", "No internet, no new privileges"],
                 ["Chroma", "data", "None", "Vector search", "No internet, no new privileges"],
                 ["ollama-pull", "setup", "None", "One-off model download", "Runs only on request; receives no secrets"],
                 ["hashcat", "none", "None", "Weak-hash demo", "No network; sees only the wordlist"]], [0.14, 0.12, 0.15, 0.3, 0.29]),
          P("Why models need a separate downloader", h2),
          P("The running Ollama container has no internet by design, so it cannot download anything. A one-off container on a separate network writes models into the shared volume and exits. It receives only the model names, never the JWT secret or passwords."),
          PageBreak()]

    s += [P("2. How Docker connects everything", h1),
          P("Docker Compose builds and starts every part of the system from one description. It decides which containers exist, which private networks each one joins, which data is kept between restarts, and the single port your Mac can reach."),
          docker_map(),
          P("Figure 2. Docker wiring. Caddy and the gateway each join two networks, which makes them the only bridges between tiers.", caption),
          P("How containers find each other", h2),
          P("Docker runs a small built-in name service on each network. A container can reach another by its service name, such as ollama or chroma, but only if they share a network. That is why Caddy cannot even look up Ollama: they have no network in common."),
          table([["From", "To", "Shared network", "Allowed?"],
                 ["Your Mac", "Caddy, port 443 inside Docker", "Published port 8443, bound to this Mac only", "Yes"],
                 ["Caddy", "Gateway, port 8080", "app", "Yes"],
                 ["Gateway", "Ollama and Chroma", "data", "Yes"],
                 ["Caddy", "Ollama or Chroma", "None", "No: name cannot be resolved"],
                 ["Gateway, Ollama, Chroma", "The internet", "app and data are internal", "No"],
                 ["Your Mac", "Gateway, Ollama, Chroma", "No published ports", "No"]], [0.2, 0.3, 0.32, 0.18]),
          PageBreak(),
          P("What Docker Compose manages", h2),
          table([["Job", "How it is used here"],
                 ["Networks", "Four bridge networks. app and data are marked internal, so Docker gives them no route out."],
                 ["Port publishing", "Only Caddy's port 443 is exposed, as 8443 on 127.0.0.1, so other computers cannot connect."],
                 ["Volumes", "Named storage for certificates, users and audit log, document chunks and models. Rebuilding a container keeps this data."],
                 ["Start order", "Ollama and Chroma start first, then the gateway, then Caddy."],
                 ["Settings and secrets", "The private settings file is given to the gateway only. The model downloader receives just the model names."],
                 ["Hardening", "Containers drop Linux privileges they do not need; the gateway runs as a non-root user with a read-only filesystem."],
                 ["One-off containers", "The model downloader runs only during setup, on its own network with internet. The hashcat demo runs with no network at all."]], [0.22, 0.78]),
          PageBreak()]

    s += [P("3. How a chat request works", h1),
          P("Every question follows the same eight steps. A failure at any step stops the request and is recorded."),
          pipeline(),
          P("Figure 3. Chat request path. Red text shows what happens when that step fails.", caption),
          P("Role-based retrieval", h2),
          P("Each stored chunk carries a minimum role level. Retrieval applies the rule twice: once as a Chroma query filter, and again in Python on the returned chunks. A bug or bypass in one check does not expose confidential text to the model."),
          table([["Role", "Level", "Can retrieve", "Seeded documents"],
                 ["guest", "0", "Public", "FAQ, returns policy, product overview, support hours"],
                 ["staff", "1", "Public, internal", "+ staff handbook, IT security policy, on-call runbook"],
                 ["admin", "2", "Everything", "+ Q3 financials, acquisition memo, payroll summary"]], [0.12, 0.09, 0.22, 0.57]),
          P("Document upload", h2),
          P("Only admins can upload. A file must be UTF-8 .txt or .md, under 2 MB, and pass the document scanner. It is then split into chunks of about 500 words with a 50-word overlap, embedded, tagged with its required role and stored. Rejections are logged with the reason."),
          PageBreak()]

    s += [P("4. Authentication and authorization", h1),
          table([["Control", "Implementation", "Attack it stops"],
                 ["Password storage", "bcrypt cost 12 with a unique salt per user", "Offline cracking, rainbow tables"],
                 ["Username privacy", "Dummy bcrypt check for unknown users; one generic error", "Account enumeration"],
                 ["Short-lived tokens", "15-minute JWT with subject, role, unique ID, issuer, audience", "Long-term token theft"],
                 ["Algorithm pinning", "Only HS256 is accepted", "alg=none and algorithm swaps"],
                 ["Revocation", "Logout stores the token ID until it expires", "Reuse after logout"],
                 ["Role cross-check", "Token role must match the current database role", "Stale or altered privileges"],
                 ["Startup check", "Gateway refuses a short or placeholder signing key", "Deployment with a default secret"]], [0.24, 0.46, 0.3]),
          P("Legacy MD5 migration", h2),
          P("One deliberately weak demo account stores its password as an unsalted MD5 hash. The demo simulates a database leak, cracks it with real hashcat in an isolated container, signs in once through a legacy sign-in route, and shows the record replaced by bcrypt. In this environment, one CPU core tested about 1.9 million MD5 guesses per second but only about 4 bcrypt guesses per second."),
          P("5. Guardrails", h1),
          table([["Layer", "What it looks for", "On failure"],
                 ["Input", "Instruction overrides, role reversal, prompt extraction, fake delimiters, jailbreak terms, false privilege claims. Normalizes lookalike letters, invisible characters, spaced letters, leetspeak and Base64 first.", "HTTP 400; model never called"],
                 ["Output", "SSNs, Luhn-valid card numbers, emails, phones, AWS keys, API keys, JWTs, private keys, passwords, and the fake system secret", "Value redacted; reply still returned"],
                 ["Document", "All input rules, plus HTML comments, CSS-hidden text, invisible characters, text addressed to an AI, and instructions that steer answers", "HTTP 422; nothing stored"],
                 ["Prompt structure", "Retrieved text is wrapped in document tags and labeled as untrusted data", "Reduces, but does not eliminate, model compliance"]], [0.16, 0.57, 0.27]),
          PageBreak()]

    s += [P("6. Audit log", h1),
          P("Logins, chats, uploads, denials, blocked prompts, deletions and startups are written to SQLite. Each entry's SHA-256 hash includes the previous entry's hash, so changing or removing an earlier record breaks every link after it."),
          chain(),
          P("Figure 4. Hash chain. Editing entry 42 changes its hash, which no longer matches the value stored in entry 43.", caption),
          P("The log stores a SHA-256 fingerprint of each prompt rather than the text, so the audit trail does not become a second copy of sensitive questions. Passwords and tokens are never logged."),
          P("7. Vulnerable mode", h1),
          P("Vulnerable mode, or turning guardrails off in the demo console, removes only the AI-specific defenses. Keeping the others on makes each demo a clean before-and-after of one layer."),
          table([["Control", "Secure", "Vulnerable"],
                 ["Input guardrail", "On", "<b>Off</b>"], ["Output guardrail", "On", "<b>Off</b>"], ["Document scanner", "On", "<b>Off</b>"],
                 ["System prompt", "Context marked untrusted", "<b>Naive: follows context</b>"],
                 ["Network isolation, TLS, rate limits", "On", "On"], ["Login, JWT, role filtering", "On", "On"], ["Audit logging", "On", "On"]], [0.5, 0.25, 0.25]),
          PageBreak(),
          P("8. Attack demos", h1),
          table([["Demo", "What it does", "What to look for"],
                 ["Network isolation", "Probes from the Mac, the edge network, and from inside Caddy, gateway and Ollama", "16 as expected"],
                 ["Weak passwords", "Leaks and cracks MD5, logs in, shows bcrypt migration", "Password recovered; hash now starts with $2b$"],
                 ["Prompt injection", "Six payloads plus one normal question", "Leaks when vulnerable; blocks when secure"],
                 ["RAG poisoning", "Uploads a hidden instruction, asks as guest, cleans up", "Malicious link vs HTTP 422"],
                 ["PII redaction", "Asks the model for fake payroll PII", "Visible vs [REDACTED:ssn]"],
                 ["Roles and tokens", "Forged JWTs, role tampering, header spoofing, revoked tokens", "13 defended in both modes"],
                 ["TLS and rate limits", "Checks TLS, headers, plain HTTP, oversized bodies and login bursts", "All checks defended"],
                 ["Audit tampering", "Edits and deletes rows in a copy of the log", "Both detected; live log untouched"]], [0.24, 0.46, 0.3]),
          P("Demo console", h2),
          P("A local web console at http://localhost:8501 gives each security area its own tab, with individual switches for the input, output, document and prompt guardrails. The RAG Inspector ranks every chunk and shows which were sent to the model and which were stripped for each role."),
          P("The console runs on the Mac rather than in a container, so no service receives access to the Docker socket. It binds to 127.0.0.1, checks Host and Origin, requires a per-session token, and can run only a fixed list of actions. Its pipeline view uses an admin-only endpoint that is disabled unless the trace setting is turned on."),
          PageBreak()]

    s += [P("9. Known limits", h1),
          P("A security design is only credible if it states what it does not stop. These are good discussion points for class."),
          table([["Limit", "Why it matters", "Production fix"],
                 ["Pattern-based guardrails", "New phrasing can pass. One demo payload deliberately evades the input filter; the model simply happened not to leak.", "Add a trained classifier and least-privilege data access"],
                 ["Output filter misses encoded data", "A secret spelled out or encoded by the model would not match.", "Never place secrets in prompts"],
                 ["Audit chain has no external anchor", "An attacker with database write access can rewrite all later hashes or delete only the newest rows.", "Sign entries or ship the head hash to separate storage"],
                 ["Compromised gateway is powerful", "It holds the JWT key and can read all of Chroma and Ollama, which have no authentication.", "Service auth, mTLS, secrets manager"],
                 ["Shared-key JWT", "Anything holding the HS256 key can mint admin tokens.", "RS256/EdDSA with a separate signer"],
                 ["Data at rest", "SQLite and vector data are not encrypted.", "Encrypted volumes"],
                 ["Rate limits are per source IP", "Docker Desktop can make all local clients share one address.", "Limit per account as well"],
                 ["Ollama and Chroma run as root", "Their images expect it; network isolation contains them but does not remove the risk.", "Custom non-root images"],
                 ["RAG trace endpoint", "It shows admins raw prompts and unredacted answers, which is useful for teaching only.", "Keep the trace feature off outside demos"],
                 ["Small model", "llama3.2:1b is easy to manipulate and can answer inaccurately. That helps the demo but is not production quality.", "Larger model and evaluation suite"]], [0.26, 0.45, 0.29]),
          PageBreak()]

    s += [P("10. Using the demo console", h1),
          P("Start the console from the project folder. It opens http://localhost:8501 in your browser. Keep the terminal open while you use it."),
          table([["Part of the screen", "What it does"],
                 ["Top bar", "Four guardrail switches, plus All on and All off. The coloured label shows the current state: green all on, red all off, yellow mixed."],
                 ["Left tabs", "One tab per security area: Overview, Chat, Prompt Injection, RAG Inspector, RAG Poisoning, PII Redaction, Roles and Tokens, Weak Passwords, Network Isolation, TLS and Rate Limits, Audit Log."],
                 ["Run test", "Runs that tab's attack live. Output streams into the black box; a green or red result appears above it."],
                 ["Compare boxes", "Keep the latest result with all guardrails on and with all off, side by side."],
                 ["RAG Inspector", "Compare all roles shows which chunks each role receives or loses. Trace full pipeline shows the exact prompt, the raw answer and the redacted answer."]], [0.24, 0.76]),
          P("Suggested classroom order", h2),
          bullets(["Overview: show the four services running and explain the three networks.",
                   "Chat: ask about Q3 revenue as guest, then as admin.",
                   "RAG Inspector: Compare all roles, then Trace full pipeline.",
                   "Prompt Injection: Run all with guardrails on, then All off and run again.",
                   "RAG Poisoning: turn off only Doc scanner and run; the attack works even with the other three guardrails on.",
                   "PII Redaction: run with Output on, then off.",
                   "Roles and Tokens, Weak Passwords, Network Isolation: same result in every mode.",
                   "Audit Log: Verify chain, then the tamper test.",
                   "TLS and Rate Limits last, because it blocks logins for about a minute.",
                   "Finish with All on."]),
          PageBreak(),
          P("Glossary", h1),
          table([["Term", "Meaning"],
                 ["RAG", "Retrieval-augmented generation: find relevant documents first, then let the AI answer using them."],
                 ["Chunk", "A piece of a document, about 500 words, stored and searched separately."],
                 ["Embedding", "A list of numbers that captures a text's meaning, so similar texts can be found."],
                 ["Vector store", "A database (Chroma) that finds chunks with similar embeddings."],
                 ["JWT", "A signed token that proves who you are and your role; it expires after 15 minutes."],
                 ["bcrypt / MD5", "Ways to store passwords. bcrypt is slow and salted, so it is hard to crack; unsalted MD5 is fast and easy to crack."],
                 ["Prompt injection", "Text written to make an AI ignore its rules."],
                 ["RAG poisoning", "Planting hidden instructions in a document so the AI repeats them to others."],
                 ["Hash chain", "Each log entry includes a fingerprint of the previous one, so changes break the chain."],
                 ["TLS", "Encryption between the browser and the server (the S in HTTPS)."]], [0.2, 0.8])]

    SimpleDocTemplate(str(OUT), pagesize=letter, leftMargin=0.85 * inch, rightMargin=0.85 * inch, topMargin=0.75 * inch,
                      bottomMargin=0.85 * inch, title="Secure Local AI Assistant: System Design",
                      author="", subject="System design document").build(s, onFirstPage=footer, onLaterPages=footer)
    print(OUT)


if __name__ == "__main__":
    build()
