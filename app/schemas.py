"""Pydantic schemas for API requests and responses. Monetary amounts are whole paise (int)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, StrictInt


class CreateUserRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    phone: str = Field(min_length=5, max_length=32)
    kyc_status: Literal["PENDING", "VERIFIED", "REJECTED"] = "VERIFIED"


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    phone: str
    kyc_status: str
    created_at: datetime


class CreateWalletRequest(BaseModel):
    wallet_type: Literal["MAIN", "SAVINGS"] = "MAIN"
    label: str = Field(default="Main Wallet", min_length=1, max_length=100)


class WalletResponse(BaseModel):
    id: int
    user_id: int
    account_kind: str
    wallet_type: str
    label: str
    currency: str
    balance: int
    status: str
    created_at: datetime


class BalanceResponse(BaseModel):
    wallet_id: int
    user_id: int
    currency: str
    balance: int
    status: str


class StatementEntry(BaseModel):
    entry_id: int
    transfer_id: int
    transfer_type: str
    transfer_status: str
    direction: Literal["DEBIT", "CREDIT"]
    amount: int
    note: str | None
    created_at: datetime


class StatementResponse(BaseModel):
    wallet_id: int
    items: list[StatementEntry]
    limit: int
    offset: int
    next_cursor: str | None = None


class StatementAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class StatementAskResponse(BaseModel):
    supported: bool
    query_type: int | None
    answer: str
    value_paise: int | None
    count: int | None
    transfer_ids: list[int]


class TopupRequest(BaseModel):
    wallet_id: int
    amount: StrictInt = Field(gt=0)
    note: str | None = Field(default=None, max_length=500)


class PeerTransferRequest(BaseModel):
    from_wallet_id: int
    to_wallet_id: int
    amount: StrictInt = Field(gt=0)
    note: str | None = Field(default=None, max_length=500)


class WithdrawRequest(BaseModel):
    wallet_id: int
    amount: StrictInt = Field(gt=0)
    note: str | None = Field(default=None, max_length=500)


class ReverseTransferRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class TransferResponse(BaseModel):
    id: int
    type: str
    status: str
    amount: int
    currency: str
    source_account_id: int
    destination_account_id: int
    parent_transfer_id: int | None
    initiated_by_user_id: int | None
    note: str | None
    created_at: datetime


class LedgerEntryItem(BaseModel):
    id: int
    transfer_id: int
    account_id: int
    direction: str
    amount: int
    created_at: datetime


class StatusLogItem(BaseModel):
    id: int
    transfer_id: int
    from_status: str | None
    to_status: str
    changed_by: str
    reason: str | None
    changed_at: datetime


class TransferDetailResponse(BaseModel):
    transfer: TransferResponse
    entries: list[LedgerEntryItem]
    status_history: list[StatusLogItem]
