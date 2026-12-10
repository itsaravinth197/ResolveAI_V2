"""PDF case report (ReportLab). Reports only real evidence/investigations; simulations are listed separately as hypothetical."""
from __future__ import annotations
import io, os
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

NAVY, BLUE, GREY = colors.HexColor("#0B1B33"), colors.HexColor("#2563EB"), colors.HexColor("#64748B")
FONT, BOLD, RUPEE = "Helvetica", "Helvetica-Bold", False
for reg, bold in [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                  ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"), ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
                  ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf")]:
    if os.path.exists(reg) and os.path.exists(bold):
        try:
            pdfmetrics.registerFont(TTFont("RAI", reg)); pdfmetrics.registerFont(TTFont("RAI-B", bold)); FONT, BOLD, RUPEE = "RAI", "RAI-B", True; break
        except Exception:
            pass


def tri(v):
    return "not recorded" if v is None else ("present" if v else "absent")


def T(s):  # text safe for Paragraph, rupee-safe
    s = escape(str(s if s is not None else ""))
    for tag in ("b", "i"):
        s = s.replace(f"&lt;{tag}&gt;", f"<{tag}>").replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    return s if RUPEE else s.replace("₹", "Rs. ")


def build_pdf(case_view: dict, docs: list[dict], audit: list[dict], verify: dict, sims: list[dict]) -> bytes:
    buf = io.BytesIO(); c, inv = case_view["case"], case_view["investigation"]
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18*mm, rightMargin=18*mm, topMargin=16*mm, bottomMargin=16*mm, title=f"ResolveAI report {case_view['id']}", author="ResolveAI")
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName=FONT, fontSize=9, leading=12.5)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=10, textColor=GREY)
    h1 = ParagraphStyle("h1", parent=body, fontName=BOLD, fontSize=19, leading=23, textColor=NAVY)
    h2 = ParagraphStyle("h2", parent=body, fontName=BOLD, fontSize=11.5, leading=15, textColor=NAVY, spaceBefore=10, spaceAfter=4)
    P = lambda t, s=body: Paragraph(T(t), s)
    def table(rows, widths, head=True):
        t = Table([[P(x, small if False else body) if not hasattr(x, "wrap") else x for x in r] for r in rows], colWidths=widths, repeatRows=1 if head else 0)
        st = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
        if head: st += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF9"))]
        t.setStyle(TableStyle(st)); return t
    W = A4[0] - 36*mm
    S = []
    S += [P("ResolveAI — Dispute Investigation Report", h1), P(f"Case {case_view['id']} · generated {inv['generated_at'] if inv else ''} · status {case_view['status'].replace('_', ' ')}", small), Spacer(1, 6)]
    if not inv:
        S += [P("No investigation has been run for this case yet.")]; doc.build(S); return buf.getvalue()
    rec = inv["recommendation"]; suff = rec["sufficiency"]
    S += [P("1. Case summary", h2), table([["Title", c["title"]], ["Customer", f"{c['customer'].get('name','')} ({c['customer'].get('email','')})"], ["Order", f"{c['order']['order_id']} · {c['order'].get('item','')} · seller {c['order'].get('seller','')}"],
                                         ["Disputed amount", f"₹{c['order']['amount']:,.2f}"], ["Complaint type (rule-based)", inv["primary_claim"].replace("_", " ")]], [40*mm, W-40*mm], head=False)]
    S += [P("2. Claims from both parties", h2), P("<b>Customer:</b> " + c["customer_claim"] + (f" (dated {c['claim_date']})" if c.get("claim_date") else "")), Spacer(1, 3),
          P("<b>Seller:</b> " + (c.get("seller_response") or "No seller response recorded."))]
    S += [P("Claim verification", h2), table([["Claim", "Party", "Status", "Basis"]] + [[x["text"], x["party"], x["status"], x["basis"]] for x in inv["claims"]], [58*mm, 18*mm, 24*mm, W-100*mm])]
    ev_rows = [["Type", "Source", "Description", "Origin"]]
    for p in c.get("payments", []): ev_rows.append(["Payment", "gateway", f"{p['txn_id']} · ₹{p['amount']:,.2f} · {p['status']}" + ("" if p.get("gateway_confirmation") else " · unconfirmed"), "submitted"])
    d = c.get("delivery")
    if d: ev_rows.append(["Delivery record", d.get("courier") or "courier", f"{d.get('tracking_id','')} · status {d.get('status')} · OTP {tri(d.get('otp_verified'))} · signature {tri(d.get('signature'))} · photo {tri(d.get('photo'))}", "submitted"])
    for e in c.get("evidence", []): ev_rows.append([e["type"].replace("_", " "), e.get("source", ""), e.get("description", ""), "submitted"])
    for dc in docs: ev_rows.append([f"Document ({dc['kind']})", "upload", f"{dc['filename']} · SHA-256 {dc['sha256'][:16]}…", "uploaded"])
    S += [P("3. Evidence reviewed", h2), table(ev_rows, [30*mm, 22*mm, W-72*mm, 20*mm])]
    S += [P("4. Agent findings", h2)]
    for n in [k for k in ("payment", "fulfilment", "policy", "consistency") if k in inv["agents"]]:
        a = inv["agents"][n]
        S += [KeepTogether([P(f"<b>{a['title']}</b> — stance toward the customer's claim: <b>{a['stance'].replace('_', ' ')}</b> ({a['stance_reason']})"), P(a["summary"], small)])]
        S += [table([["Finding", "Kind", "Detail"]] + [[f["title"], f["kind"], f["detail"]] for f in a["findings"]], [48*mm, 18*mm, W-66*mm]), Spacer(1, 4)]
    ex = inv.get("explainability") or {}
    if ex:
        S += [P("Agent explainability (confidence is a rule-derived label, not a probability)", h2),
              table([["Agent", "Ran / reused", "Rules evaluated", "Missing", "Confidence"]] +
                    [[v["agent"], "reused" if v.get("reused") else "ran", str(len(v.get("rules_applied", []))),
                      ", ".join(m["code"] for m in v.get("missing", [])) or "none", v.get("confidence", "")] for v in ex.values()],
                    [42*mm, 22*mm, 24*mm, W-118*mm, 30*mm])]
    S += [P("5. Contradictions", h2)]
    S += [table([["Contradiction", "Between", "Status"]] + [[x["title"] + " — " + x["description"], " vs ".join(f"{b[0]}: {b[1]}" for b in x["between"]), x["resolution"].replace("_", " ") + ". " + x["resolution_note"]] for x in inv["contradictions"]], [62*mm, 56*mm, W-118*mm])] if inv["contradictions"] else [P("None detected.")]
    da = inv.get("document_analysis") or {}
    if da.get("documents"):
        S += [P("Document analysis", h2), P(f"{da['documents']} document(s), {da['facts']} fact(s) extracted with page/line provenance. {da.get('method', '')}", small)]
        if da.get("conflicts"):
            S += [table([["Document conflict", "Detail", "Source (page/line)"]] + [[x["title"], x["detail"], "; ".join(f"{z.get('filename','')} p.{z['page']} l.{z['line']}" for z in x["sources"])] for x in da["conflicts"]], [44*mm, W-94*mm, 50*mm])]
        if da.get("duplicates"):
            S += [P("Possible duplicates: " + "; ".join(f"{' / '.join(x['filenames'])} ({x['kind']}, {x['similarity']:.0%})" for x in da["duplicates"]))]
        if da.get("missing"):
            S += [P("Documents commonly needed but not supplied: " + ", ".join(m["label"] for m in da["missing"]))]
    S += [P("6. Missing information and evidence requests", h2)]
    S += [table([["Evidence requested", "From", "Why it is necessary"]] + [[r["title"], r["from"], r["why"]] for r in inv["evidence_requests"]], [48*mm, 20*mm, W-68*mm])] if inv["evidence_requests"] else [P("No further evidence is requested.")]
    S += [P("7. Applicable policy clauses", h2)]
    S += [table([["Clause", "Text (verbatim from supplied policy)", "Verdict / conditions"]] + [[b["label"], b["text"], b["verdict"] + ". " + " ".join(f"[{x['status']}] {x['text']} ({x['basis']})" for x in b["conditions"])] for b in rec["policy_basis"]], [20*mm, 70*mm, W-90*mm])] if rec["policy_basis"] else [P("No relevant clause was identified or no policy was supplied. No clause is cited.")]
    S += [P("8. Recommendation", h2), P(f"<b>{rec['headline']}</b>"), P(rec["rationale"]), P("<b>Next action:</b> " + rec["next_action"])]
    if rec.get("recommended_amount"): S += [P(f"Indicative amount: ₹{rec['recommended_amount']:,.2f}")]
    S += [P("<b>Supporting:</b> " + ("; ".join(s["text"] for s in rec["supporting"]) or "none recorded")), P("<b>Contradicting / unresolved:</b> " + ("; ".join(s["text"] for s in rec["contradicting"]) or "none recorded"))]
    if rec["disagreements"]: S += [P("<b>Agent disagreement:</b> " + rec["disagreements"][0]["text"])]
    S += [P(f"<b>Evidence sufficiency: {suff['level']}</b> (coverage {suff['coverage']}). {suff['method']} <i>Limitation:</i> {suff['limitations']}")]
    S += [table([["Requirement", "Critical", "Met"]] + [[r["label"], "yes" if r["critical"] else "no", "yes" if r["satisfied"] else "NO"] for r in suff["requirements"]], [W-40*mm, 20*mm, 20*mm])]
    r = c.get("review", {})
    S += [P("9. Human review status", h2), P(f"Status: <b>{r.get('status', 'pending')}</b>" + (f" · {r.get('reviewer')} · {r.get('at')} · {r.get('note')}" if r.get("reviewer") else " — no reviewer decision recorded. This report is a recommendation, not a decision."))]
    if sims: S += [P("Simulations run (hypothetical, excluded from findings above)", h2), table([["When", "Hypothetical evidence", "Result"]] + [[s["created_at"], s["label"], s["outcome"]] for s in sims], [38*mm, W-90*mm, 52*mm])]
    S += [P("10. Audit information", h2), P(f"Audit chain: <b>{'VALID' if verify['valid'] else 'BROKEN'}</b> · {verify['events']} events · head hash {verify['head'][:32]}…"), P(verify["scope"], small), Spacer(1, 3)]
    S += [table([["#", "Time (UTC)", "Actor", "Event", "Hash"]] + [[str(e["seq"]), e["ts"], e["actor"], e["event_type"], e["hash"][:16] + "…"] for e in audit], [8*mm, 40*mm, 28*mm, 48*mm, W-124*mm])]
    S += [Spacer(1, 6), P("Decisions in this report come from deterministic rule-based agents. " + (rec and inv["narrative"]["note"]), small)]
    def foot(cv, d):
        cv.saveState(); cv.setFont(FONT, 7); cv.setFillColor(GREY); cv.drawString(18*mm, 9*mm, f"ResolveAI · Case {case_view['id']} · fictional/demo data may be present"); cv.drawRightString(A4[0]-18*mm, 9*mm, f"Page {d.page}"); cv.restoreState()
    doc.build(S, onFirstPage=foot, onLaterPages=foot)
    return buf.getvalue()
