import io, pytest
from helpers import fresh_db, sample_case
from app import evidence_intel as ei, documents, service

INVOICE = "TAX INVOICE\nInvoice No: INV-881\nBill to: Aarav Menon\nOrder ORD-24817\nTotal: ₹45,000.00\nDate: 2026-11-09\n\fPage two\nPayment ref TXN-90311 on 09/11/2026\n"


def test_facts_have_page_and_line_provenance():
    facts = ei.extract_facts(INVOICE.split("\f"), "DOC-1", "inv.txt")
    by = {(f["type"], f["normalized"]): f for f in facts}
    assert by[("order_id", "ORD-24817")]["source"] == dict(document_id="DOC-1", filename="inv.txt", page=1, line=4, snippet="Order ORD-24817")
    assert by[("amount", 45000.0)]["source"]["line"] == 5
    assert by[("txn_id", "TXN-90311")]["source"]["page"] == 2
    assert ("date", "2026-11-09") in by                         # ISO and 09/11/2026 (day-first) both normalise
    assert sum(1 for f in facts if f["type"] == "date" and f["normalized"] == "2026-11-09") == 2


def test_dates_text_form_and_invalid_dates_not_invented():
    facts = ei.extract_facts(["Delivered on 14 November 2026. Bad: 2026-02-31 and 31/02/2026"])
    assert [f["normalized"] for f in facts if f["type"] == "date"] == ["2026-11-14"]


def test_no_facts_from_empty_text():
    assert ei.extract_facts([""]) == [] and ei.extract_facts([]) == []


def test_classification_is_labelled_heuristic():
    c = ei.classify(INVOICE, "invoice.txt")
    assert c["kind"] == "invoice" and c["strength"] in ("moderate", "strong") and "heuristic" in c["method"]
    assert ei.classify("hello world")["kind"] == "other"


def test_duplicate_detection_exact_and_near():
    a = dict(id="A", filename="a.txt", sha256="1", text=INVOICE)
    b = dict(id="B", filename="b.txt", sha256="1", text=INVOICE)
    c = dict(id="C", filename="c.txt", sha256="2", text=INVOICE + " extra")
    d = dict(id="D", filename="d.txt", sha256="3", text="completely different courier report about AWB-1 and a hub")
    kinds = {(tuple(x["documents"]), x["kind"]) for x in ei.find_duplicates([a, b, c, d])}
    assert (("A", "B"), "exact") in kinds and (("A", "C"), "near") in kinds
    assert not any("D" in docs for docs, _ in kinds)


def test_cross_document_conflicts():
    case, _ = sample_case("S1")
    good = dict(id="G", filename="good.txt", kind="invoice", extracted=dict(facts=ei.extract_facts([INVOICE], "G", "good.txt")))
    bad_text = "Invoice for ORD-99999 total ₹52,000 ref TXN-00000 courier AWB-11111"
    bad = dict(id="B", filename="bad.txt", kind="invoice", extracted=dict(facts=ei.extract_facts([bad_text], "B", "bad.txt")))
    codes = {x["code"] for x in ei.find_conflicts(case, [good])}
    assert codes == set()
    codes = {x["code"] for x in ei.find_conflicts(case, [bad])}
    # order-id / txn-id / invoice amount are the Consistency Agent's job (decision-affecting); not duplicated here
    assert codes == {"tracking_mismatch"}
    stmt = dict(id="S", filename="stmt.txt", kind="bank_statement", extracted=dict(facts=ei.extract_facts(["Debit ₹52,000 UPI"], "S", "stmt.txt")))
    found = ei.find_conflicts(case, [good, stmt])
    assert {x["code"] for x in found} == {"amount_mismatch", "cross_document_amount"}
    for x in found:
        assert all(s["page"] == 1 and s["document_id"] in ("G", "S") for s in x["sources"])


def test_missing_documents_by_dispute_type():
    m = {x["kind"] for x in ei.missing_documents("not_delivered", [], set())}
    assert m == {"invoice", "delivery_proof", "courier_report"}
    assert "courier_report" not in {x["kind"] for x in ei.missing_documents("not_delivered", [], {"courier_report"})}


def test_upload_validation_magic_bytes_and_size():
    with pytest.raises(ValueError): documents.process_upload("evil.pdf", b"MZ\x90\x00 this is an exe")
    with pytest.raises(ValueError): documents.process_upload("fake.png", b"GIF89a....")
    with pytest.raises(ValueError): documents.process_upload("bin.txt", b"abc\x00def")
    with pytest.raises(ValueError): documents.process_upload("x.exe", b"hello")
    with pytest.raises(ValueError): documents.process_upload("empty.txt", b"")
    with pytest.raises(ValueError): documents.process_upload("big.txt", b"a" * (documents.MAX_BYTES + 1))


def test_truncated_pdf_is_stored_with_warning():
    r = documents.process_upload("broken.pdf", b"%PDF-1.4\n garbage, not a real pdf")
    assert r["warnings"] and r["mime"] == "application/pdf"


def test_real_pdf_extraction_with_page_provenance():
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); cv = canvas.Canvas(buf)
    cv.drawString(72, 750, "Order ORD-24817 amount INR 45000"); cv.showPage()
    cv.drawString(72, 750, "Courier AWB-77120 delivered 2026-11-14"); cv.save()
    r = documents.process_upload("inv.pdf", buf.getvalue())
    facts = r["extracted"]["facts"]
    assert r["extracted"]["pages"] == 2
    assert {(f["type"], f["source"]["page"]) for f in facts} >= {("order_id", 1), ("amount", 1), ("tracking_id", 2), ("date", 2)}


def test_upload_through_service_links_facts_to_document_and_investigation():
    fresh_db()
    case, _ = sample_case("S1")
    cid = service.create_case(case)["id"]
    service.run_investigation(cid)
    v = service.add_document(cid, "invoice.txt", "Invoice ORD-24817 total ₹45,000 ref TXN-90311".encode(), "invoice")
    v = service.add_document(cid, "copy.txt", "Invoice ORD-24817 total ₹45,000 ref TXN-90311".encode(), "invoice")
    da = v["investigation"]["document_analysis"]
    assert da["documents"] == 2 and da["duplicates"][0]["kind"] == "exact" and da["conflicts"] == []
    doc = service.docs_for(v["id"])[0]
    assert all(f["source"]["document_id"] == doc["id"] for f in doc["extracted"]["facts"])
    v = service.add_document(cid, "statement.txt", "Bank statement debit ₹52,000 ORD-24817".encode(), "bank_statement")
    assert any(c["code"] == "amount_mismatch" for c in v["investigation"]["document_analysis"]["conflicts"])
    assert any(n["kind"] == "doc_conflict" for n in v["investigation"]["graph"]["nodes"])


def test_case_delete_removes_files():
    d = fresh_db()
    case, _ = sample_case("S2")
    cid = service.create_case(case)["id"]
    service.add_document(cid, "x.txt", b"hello ORD-31102", "other")
    from app import db
    assert (db.UPLOAD_DIR / cid).is_dir()
    service.delete_case(cid)
    assert not (db.UPLOAD_DIR / cid).exists()


def test_agent_contradictions_get_page_line_provenance():
    fresh_db()
    case, _ = sample_case("S1")
    cid = service.create_case(case)["id"]; service.run_investigation(cid)
    v = service.add_document(cid, "inv.txt", "Line one\nInvoice for ORD-99999 total ₹54,000 ref TXN-ZZZ999".encode(), "invoice")
    contras = {c["type"]: c for c in v["investigation"]["contradictions"] if any(r.startswith("DOC:") for r in c["refs"])}
    assert {"identifier_mismatch", "amount_mismatch"} <= set(contras)
    for c in contras.values():
        assert c["provenance"] and all(p["line"] == 2 and p["page"] == 1 for p in c["provenance"])
