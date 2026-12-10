"""What-If templates. Each template becomes hypothetical evidence (always flagged simulated)."""
TEMPLATES = [
 dict(id="otp", label="Courier provides a delivery OTP confirmation", group="Delivery", applies=["not_delivered"], type="delivery_otp", data={}, params=[],
      description="The courier produces an OTP entered at hand-over."),
 dict(id="signature", label="Courier provides a recipient signature", group="Delivery", applies=["not_delivered"], type="recipient_signature", data={}, params=[], description="A signed hand-over receipt is produced."),
 dict(id="photo", label="Courier provides a delivery photograph", group="Delivery", applies=["not_delivered"], type="delivery_photo", data={}, params=[], description="A timestamped drop-point photo is produced."),
 dict(id="other_address", label="Courier confirms delivery to a different address", group="Delivery", applies=["not_delivered"], type="courier_report",
      data=dict(finding="delivered_other_address"), params=[dict(key="address", label="Address the parcel went to", default="Plot 12, Sector 9, Noida 201301")],
      description="A courier investigation finds the parcel was handed over elsewhere."),
 dict(id="lost", label="Courier confirms the parcel was lost", group="Delivery", applies=["not_delivered"], type="courier_report", data=dict(finding="lost"), params=[], description="A courier investigation reports the parcel as lost."),
 dict(id="dispatch_proof", label="Seller provides a dispatch manifest / AWB", group="Delivery", applies=["not_dispatched"], type="seller_dispatch_proof",
      data={}, params=[dict(key="dispatched_at", label="Dispatch date", default="2026-11-20T10:00:00")], description="The seller shows the parcel was handed to a carrier."),
 dict(id="second_settlement", label="Gateway identifies a second successful settlement", group="Payment", applies=["duplicate_payment", "not_delivered", "damaged"], type="duplicate_settlement",
      data={}, params=[dict(key="settlement_id", label="Second settlement ID", default="SET-SIM-002")], description="A second confirmed payment with a distinct settlement exists."),
 dict(id="reversal", label="Gateway shows the extra charge was reversed", group="Payment", applies=["duplicate_payment"], type="gateway_reversal", data={}, params=[], description="A reversal equal to the order value is on record."),
 dict(id="courier_damaged", label="Courier note records the package as damaged at hand-over", group="Condition", applies=["damaged"], type="courier_condition_note", data=dict(condition="damaged"), params=[], description="Independent condition record supports the customer."),
 dict(id="courier_intact", label="Courier note records the package as intact at hand-over", group="Condition", applies=["damaged"], type="courier_condition_note", data=dict(condition="intact"), params=[], description="Independent condition record supports the seller."),
 dict(id="unboxing_damage", label="Unboxing video shows the damage", group="Condition", applies=["damaged"], type="unboxing_video", data=dict(shows_damage=True), params=[], description="Continuous video shows damage on opening."),
 dict(id="serial_match", label="Serial check matches the unit sold", group="Condition", applies=["damaged"], type="serial_verification", data=dict(match=True), params=[], description="The photographed unit is the unit sold."),
 dict(id="serial_mismatch", label="Serial check shows a different unit", group="Condition", applies=["damaged"], type="serial_verification", data=dict(match=False), params=[], description="The photographed unit is not the unit sold."),
 dict(id="ruling_exclude", label="Policy owner rules a clause does not apply", group="Policy", applies=["refund_rejected", "damaged"], type="policy_ruling", data=dict(applies=False),
      params=[dict(key="clause", label="Clause number that does not apply", default="2.4")], description="Resolves a conflict between clauses by excluding one."),
 dict(id="customer_photo", label="Customer supplies photographs", group="Condition", applies=["damaged", "refund_rejected"], type="customer_photo", data={}, params=[], description="Photographs of the item are submitted."),
 dict(id="gateway_confirm", label="Gateway confirms an unconfirmed payment", group="Payment", applies=["duplicate_payment", "not_delivered", "not_dispatched"], type="gateway_confirmation", data={}, params=[], description="Gateway confirmation arrives."),
]


def build_items(selections: list[dict], order_amount: float):
    by = {t["id"]: t for t in TEMPLATES}
    items = []
    for s in selections:
        t = by[s["template"]]
        data = dict(t["data"]); data.update({k: v for k, v in (s.get("params") or {}).items() if v not in (None, "")})
        if t["type"] in ("duplicate_settlement", "gateway_reversal"): data.setdefault("amount", order_amount)
        items.append(dict(type=t["type"], description=t["label"], source="simulation", data=data, simulated=True))
    return items
