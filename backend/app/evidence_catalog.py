"""Catalogue of evidence types: who can supply them and why they matter.

The rationale text is what the Dynamic Evidence Request Engine shows to reviewers."""

CATALOG = {
    "delivery_otp": ("Delivery OTP confirmation", "courier",
                     "An OTP entered by the recipient is recipient-level proof that the parcel reached the person who placed the order. A 'delivered' scan alone only shows what the courier agent recorded."),
    "recipient_signature": ("Recipient signature", "courier",
                            "A signature ties the hand-over to a named recipient and lets the customer's identity claim be checked."),
    "delivery_photo": ("Delivery photograph", "courier",
                       "A geotagged or timestamped photo at the drop point shows where the parcel was left and can be compared with the shipping address."),
    "courier_report": ("Courier investigation report", "courier",
                       "A formal courier investigation resolves a 'delivered' scan that the customer disputes, including GPS trail and agent statement."),
    "gateway_confirmation": ("Payment gateway confirmation", "gateway",
                             "A successful transaction without gateway confirmation may not be settled; the refund amount cannot be verified without it."),
    "settlement_report": ("Gateway settlement report", "gateway",
                          "Two records can share one settlement, which means a duplicated record rather than a double charge. Settlement IDs distinguish the two."),
    "bank_statement": ("Customer bank or card statement", "customer",
                       "The gateway shows a single successful charge; the customer's statement would show whether a second debit really exists."),
    "seller_dispatch_proof": ("Seller dispatch proof (manifest or AWB)", "seller",
                              "A courier manifest or airway bill proves the parcel was handed to a carrier; without it dispatch is only a statement."),
    "customer_photo": ("Customer photographs of the item and packaging", "customer",
                       "Photographs are the primary evidence for a condition claim and are usually required by refund policies."),
    "unboxing_video": ("Unboxing video", "customer",
                       "A continuous unboxing video shows the packaging and item condition at opening and helps resolve conflicting photo evidence."),
    "seller_pre_dispatch_photo": ("Seller pre-dispatch photos with serial number", "seller",
                                  "Photos taken at packing show the unit's condition and serial number before it left the seller."),
    "courier_condition_note": ("Courier condition-at-delivery note", "courier",
                               "An independent note on package condition at hand-over is the only third-party record of condition."),
    "policy_document": ("Refund / return policy document", "seller",
                        "Without the policy text no clause can be cited, and the system will not infer policy terms."),
    "policy_ruling": ("Reviewer ruling on clause applicability", "reviewer",
                      "Two clauses conflict; a human policy owner must decide which one governs this product category."),
    "serial_verification": ("Serial number verification", "seller", "Matching the photographed unit's serial to the unit sold shows whether the damage claim concerns the right device."),
    "dispatch_date": ("Order dispatch date", "seller", "Needed to test dispatch timelines against the policy and promised date."),
}


def request_for(code: str, extra: str = "") -> dict:
    label, source, why = CATALOG.get(code, (code.replace("_", " ").title(), "reviewer", "Required to complete the investigation."))
    return {"code": code, "title": label, "from": source, "why": (why + (" " + extra if extra else "")).strip()}
