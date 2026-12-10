"""Pydantic models for API input validation."""
from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field


class Customer(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""


class Order(BaseModel):
    order_id: str = Field(..., min_length=1)
    item: str = ""
    seller: str = ""
    amount: float = Field(0, ge=0)
    currency: str = "INR"
    order_date: str = ""
    shipping_address: str = ""
    promised_dispatch_by: str = ""
    promised_delivery: str = ""
    serial_number: str = ""          # seller-recorded serial, if any


class Payment(BaseModel):
    txn_id: str
    order_ref: str = ""
    amount: float = Field(0, ge=0)
    status: str = "success"          # success | pending | failed | reversed
    gateway_confirmation: bool = True
    timestamp: str = ""
    settlement_id: str = ""
    method: str = ""


class Scan(BaseModel):
    ts: str = ""
    status: str = ""
    location: str = ""


class Delivery(BaseModel):
    tracking_id: str = ""
    order_ref: str = ""
    courier: str = ""
    status: str = "unknown"          # delivered | in_transit | out_for_delivery | pending | not_dispatched | returned | lost
    dispatched_at: str = ""
    delivered_at: str = ""
    delivered_address: str = ""
    otp_verified: bool | None = None
    signature: bool | None = None
    photo: bool | None = None
    scans: list[Scan] = []


class EvidenceItem(BaseModel):
    id: str = ""
    type: str
    description: str = ""
    source: str = ""                 # customer | seller | courier | gateway | reviewer
    data: dict[str, Any] = {}
    simulated: bool = False
    submitted_at: str = ""


class CaseIn(BaseModel):
    title: str = Field(..., min_length=1)
    category: str = "auto"
    customer: Customer = Customer()
    order: Order
    customer_claim: str = Field(..., min_length=1)
    claim_date: str = ""
    seller_response: str = ""
    payments: list[Payment] = []
    delivery: Delivery | None = None
    policy_text: str = ""
    evidence: list[EvidenceItem] = []
    as_of: str = ""                  # optional fixed "today" for reproducible runs


class ReviewIn(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|modify|request_evidence)$")
    reviewer: str = Field("Reviewer", min_length=1)
    note: str = ""


class WhatIfIn(BaseModel):
    items: list[EvidenceItem] = Field(..., min_length=1)
