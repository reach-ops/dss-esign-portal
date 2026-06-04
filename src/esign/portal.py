from __future__ import annotations

from datetime import date
from html import escape
import re

from models.signature_request import SignatureRequest


def render_signing_page(
    request: SignatureRequest,
    signing_url: str = "",
    agreement_pdf_url: str = "",
    agreement_text: str = "",
    animated_logo_url: str = "/assets/dss-logo.svg?v=20260604",
) -> str:
    today = date.today().isoformat()
    agreement_pdf_url = agreement_pdf_url or f"{signing_url.rstrip('/')}/agreement.pdf"
    agreement_markup = _agreement_markup(agreement_text, agreement_pdf_url)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sign Agreement | Diamond State Studios</title>
  <style>
    :root {{
      color-scheme: light;
      --ink: #111111;
      --muted: #606060;
      --line: #dddddd;
      --soft: #f6f6f4;
      --panel: #fbfbf8;
    }}
    body {{
      margin: 0;
      font-family: Arial, Helvetica, sans-serif;
      background: #ffffff;
      color: var(--ink);
    }}
    main {{
      width: min(900px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 32px 0 48px;
    }}
    header {{
      border-bottom: 1px solid var(--line);
      padding: 0 0 18px;
      margin-bottom: 24px;
    }}
    .brand {{
      display: inline-flex;
      align-items: center;
      gap: 12px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      font-size: 13px;
      margin-bottom: 14px;
    }}
    .brand-mark {{
      width: 92px;
      height: 52px;
      object-fit: contain;
      display: block;
    }}
    h1 {{
      font-size: clamp(24px, 5vw, 38px);
      line-height: 1.08;
      margin: 0 0 10px;
      letter-spacing: 0;
    }}
    .muted {{ color: var(--muted); }}
    .panel {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      margin: 16px 0;
      background: #fff;
    }}
    .pdf-link {{
      color: #111;
      font-weight: 700;
      text-decoration: none;
      border-bottom: 1px solid #111;
    }}
    .agreement-document {{
      margin: 22px 0 30px;
      padding-bottom: 22px;
      border-bottom: 1px solid var(--line);
    }}
    .agreement-topline {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 16px;
      flex-wrap: wrap;
      margin-bottom: 18px;
    }}
    .agreement-kicker {{
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--muted);
    }}
    .agreement-title {{
      font-size: 28px;
      line-height: 1.08;
      margin: 2px 0 4px;
      font-weight: 700;
    }}
    .agreement-subtitle {{
      margin: 0;
      color: var(--muted);
    }}
    .agreement-section {{
      padding: 15px 0;
      border-top: 1px solid #ededed;
    }}
    .agreement-section h2 {{
      font-size: 16px;
      line-height: 1.25;
      margin: 0 0 8px;
      letter-spacing: 0;
    }}
    .agreement-section p {{
      margin: 0 0 8px;
      line-height: 1.55;
      color: #222;
    }}
    .project-details {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px 18px;
      padding: 14px 0;
      border-top: 1px solid #ededed;
      border-bottom: 1px solid #ededed;
      margin: 12px 0 8px;
    }}
    .detail-item span {{
      display: block;
      font-size: 12px;
      font-weight: 700;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
      margin-bottom: 2px;
    }}
    .detail-item strong {{
      font-size: 14px;
      color: var(--ink);
    }}
    label {{
      display: block;
      font-weight: 700;
      margin-bottom: 8px;
    }}
    input[type="text"], input[type="date"] {{
      width: 100%;
      box-sizing: border-box;
      padding: 13px 12px;
      border: 1px solid var(--line);
      border-radius: 6px;
      font-size: 16px;
    }}
    .checkrow {{
      display: flex;
      gap: 10px;
      align-items: flex-start;
      font-weight: 400;
    }}
    .signature {{
      font-family: "Brush Script MT", "Segoe Script", cursive;
      font-size: 36px;
      min-height: 64px;
      border: 1px dashed #999;
      border-radius: 6px;
      padding: 12px;
      margin-top: 8px;
      overflow-wrap: anywhere;
    }}
    .signature-panel {{
      background: var(--panel);
    }}
    canvas {{
      width: 100%;
      height: 160px;
      border: 1px dashed #999;
      border-radius: 6px;
      touch-action: none;
      display: none;
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 16px;
    }}
    button {{
      border: 1px solid #111;
      background: #111;
      color: #fff;
      border-radius: 6px;
      padding: 12px 16px;
      font-size: 16px;
      cursor: pointer;
    }}
    button.secondary {{
      background: #fff;
      color: #111;
    }}
    .review-note {{
      margin: 0;
      font-size: 14px;
    }}
    @media (max-width: 680px) {{
      main {{ width: min(100% - 20px, 900px); padding-top: 18px; }}
      .project-details {{ grid-template-columns: 1fr; }}
      .agreement-title {{ font-size: 24px; }}
      .brand {{ gap: 9px; }}
      .brand-mark {{ width: 74px; height: 42px; }}
    }}
  </style>
</head>
<body>
  <main>
    <header>
      <div class="brand">
        <img class="brand-mark" src="{escape(animated_logo_url)}" alt="Diamond State Studios logo">
        <span>Diamond State Studios</span>
      </div>
      <h1>Review and sign your agreement</h1>
      <div class="muted">{escape(request.document_title)}</div>
    </header>

    <section class="panel">
      <strong>Client</strong>
      <div>{escape(request.client_name)}</div>
      <div class="muted">{escape(request.client_email)}</div>
    </section>

    <form method="post" action="{escape(signing_url)}">
      {agreement_markup}

      <section class="panel">
        <label class="checkrow">
          <input type="checkbox" name="consent_to_electronic_records" required>
          <span>I agree to use electronic records and signatures for this agreement.</span>
        </label>
      </section>

      <section class="panel">
        <label for="signed_date">Date</label>
        <input id="signed_date" name="signed_date" type="date" value="{today}" required>
      </section>

      <section class="panel signature-panel">
        <label for="signer_typed_name">Signer name</label>
        <input id="signer_typed_name" name="signer_typed_name" type="text" value="{escape(request.client_name)}" required>
        <div id="typed_signature" class="signature">{escape(request.client_name)}</div>
        <canvas id="draw_canvas" width="720" height="220"></canvas>
        <input id="signature_method" name="signature_method" type="hidden" value="typed">
        <input id="signature_image_data_url" name="signature_image_data_url" type="hidden" value="">
      </section>

      <div class="actions">
        <button type="button" class="secondary" id="typed_btn">Use typed signature</button>
        <button type="button" class="secondary" id="draw_btn">Draw signature</button>
        <button type="button" class="secondary" id="clear_btn">Clear</button>
        <button type="submit">Finish Signing</button>
      </div>
    </form>
  </main>
  <script>
    const nameInput = document.getElementById('signer_typed_name');
    const typedSignature = document.getElementById('typed_signature');
    const method = document.getElementById('signature_method');
    const dataUrl = document.getElementById('signature_image_data_url');
    const canvas = document.getElementById('draw_canvas');
    const ctx = canvas.getContext('2d');
    let drawing = false;

    nameInput.addEventListener('input', () => typedSignature.textContent = nameInput.value);
    document.getElementById('typed_btn').addEventListener('click', () => {{
      method.value = 'typed';
      canvas.style.display = 'none';
      typedSignature.style.display = 'block';
      dataUrl.value = '';
    }});
    document.getElementById('draw_btn').addEventListener('click', () => {{
      method.value = 'drawn';
      canvas.style.display = 'block';
      typedSignature.style.display = 'none';
    }});
    document.getElementById('clear_btn').addEventListener('click', () => {{
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      dataUrl.value = '';
    }});
    function point(e) {{
      const rect = canvas.getBoundingClientRect();
      const source = e.touches ? e.touches[0] : e;
      return {{
        x: (source.clientX - rect.left) * canvas.width / rect.width,
        y: (source.clientY - rect.top) * canvas.height / rect.height
      }};
    }}
    function start(e) {{ drawing = true; const p = point(e); ctx.beginPath(); ctx.moveTo(p.x, p.y); e.preventDefault(); }}
    function move(e) {{ if (!drawing) return; const p = point(e); ctx.lineTo(p.x, p.y); ctx.lineWidth = 3; ctx.lineCap = 'round'; ctx.stroke(); dataUrl.value = canvas.toDataURL('image/png'); e.preventDefault(); }}
    function end() {{ drawing = false; dataUrl.value = canvas.toDataURL('image/png'); }}
    canvas.addEventListener('mousedown', start);
    canvas.addEventListener('mousemove', move);
    canvas.addEventListener('mouseup', end);
    canvas.addEventListener('mouseleave', end);
    canvas.addEventListener('touchstart', start);
    canvas.addEventListener('touchmove', move);
    canvas.addEventListener('touchend', end);
  </script>
</body>
</html>"""


def render_success_page(request: SignatureRequest) -> str:
    return f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Signed</title></head>
<body style="font-family: Arial, Helvetica, sans-serif; max-width: 720px; margin: 48px auto; padding: 0 18px;">
  <h1>Agreement signed</h1>
  <p>Thank you, {escape(request.client_name)}. Diamond State Studios has received your signed agreement.</p>
</body>
</html>"""


def _agreement_markup(agreement_text: str, agreement_pdf_url: str) -> str:
    if not agreement_text.strip():
        return f"""<article class="agreement-document" aria-label="Agreement">
      <div class="agreement-topline">
        <div>
          <div class="agreement-kicker">Agreement</div>
          <h2 class="agreement-title">Review the agreement</h2>
          <p class="agreement-subtitle">Use the full PDF link to review the official agreement before signing.</p>
        </div>
        <a class="pdf-link" href="{escape(agreement_pdf_url)}" target="_blank" rel="noopener">Open full PDF</a>
      </div>
    </article>"""
    lines = [line.strip() for line in agreement_text.splitlines()]
    nonempty = [line for line in lines if line]
    title = "Video Services Agreement"
    subtitle = ""
    if "VIDEO SERVICES AGREEMENT" in nonempty:
        title = "Video Services Agreement"
    if "Project details" in nonempty:
        project_index = nonempty.index("Project details")
        subtitle = _detail_value(nonempty[project_index + 1 :], "Project") or ""
    details = _project_details(nonempty)
    sections = _sections(nonempty)
    detail_html = "".join(
        f"""<div class="detail-item"><span>{escape(label)}</span><strong>{escape(value)}</strong></div>"""
        for label, value in details
        if value
    )
    section_html = "".join(
        f"""<section class="agreement-section"><h2>{escape(heading)}</h2>{_paragraphs(body)}</section>"""
        for heading, body in sections
    )
    return f"""<article class="agreement-document" aria-label="Agreement">
      <div class="agreement-topline">
        <div>
          <div class="agreement-kicker">Diamond State Studios LLC</div>
          <h2 class="agreement-title">{escape(title)}</h2>
          <p class="agreement-subtitle">{escape(subtitle)}</p>
        </div>
        <a class="pdf-link" href="{escape(agreement_pdf_url)}" target="_blank" rel="noopener">Open full PDF</a>
      </div>
      <div class="project-details">{detail_html}</div>
      {section_html}
    </article>"""


def _project_details(lines: list[str]) -> list[tuple[str, str]]:
    wanted = ["Client", "Client email", "Project", "Category", "Date", "Location", "Address", "Total contract amount"]
    return [(label, _detail_value(lines, label)) for label in wanted]


def _detail_value(lines: list[str], label: str) -> str:
    prefix = f"{label}:"
    for line in lines:
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    return ""


def _sections(lines: list[str]) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_body: list[str] = []
    heading_re = re.compile(r"^\d+\.\s+")
    for line in lines:
        if heading_re.match(line):
            if current_heading:
                sections.append((current_heading, current_body))
            current_heading = line
            current_body = []
            continue
        if current_heading:
            current_body.append(line)
    if current_heading:
        sections.append((current_heading, current_body))
    return sections


def _paragraphs(lines: list[str]) -> str:
    paragraphs = [line for line in lines if line]
    if not paragraphs:
        return "<p>TBD</p>"
    return "".join(f"<p>{escape(line)}</p>" for line in paragraphs)
