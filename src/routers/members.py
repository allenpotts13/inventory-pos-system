"""
Member management API endpoints.

Handles member CRUD operations, account balances,
payments, and member account activity.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request

from src.rate_limit import DELETE_LIMIT, READ_LIMIT, TRANSACTION_LIMIT, WRITE_LIMIT, limiter

from src.auth import get_api_key
from src.database import run_query, transaction
from src.models.members import (
    Member,
    MemberAccount,
    MemberPayment,
    NewMember,
)

router = APIRouter(
    prefix="/members",
    tags=["Members"],
    dependencies=[Depends(get_api_key)],
)

# Member Management Endpoints

@router.get("", response_model=List[Member])
@limiter.limit(READ_LIMIT)
async def get_members(request: Request):
    """Get all active members"""
    try:
        rows = run_query(
            "SELECT * FROM member WHERE active = true ORDER BY last_name, first_name",
            fetchall=True
        ) or []
        
        members = []
        for row in rows:
            members.append(Member(
                id=row["id"],
                first_name=row["first_name"],
                last_name=row["last_name"],
                membership_type=row["membership_type"],
                road_name=row["road_name"],
                phone=row["phone"],
                email=row["email"],
                active=bool(row["active"])
            ))
        
        return members
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/accounts", response_model=List[MemberAccount])
@limiter.limit(READ_LIMIT)
async def get_member_accounts(request: Request):
    """Get all member account balances"""
    try:
        rows = run_query("SELECT * FROM vw_member_accounts", fetchall=True) or []
        
        accounts = []
        for row in rows:
            accounts.append(MemberAccount(
                member_id=row["id"],
                member_name=row["display_name"],
                current_balance=float(row["current_balance"]),
                credit_limit=float(row["credit_limit"]),
                account_status=row["account_status"]
            ))
        
        return accounts
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{member_id}")
@limiter.limit(READ_LIMIT)
async def get_member(request: Request, member_id: int):
    """Get specific member by ID"""
    try:
        row = run_query(
            "SELECT * FROM member WHERE id = %s AND active = true",
            (member_id,),
            fetchone=True
        )
        if not row:
            raise HTTPException(status_code=404, detail="Member not found")
        
        return Member(
            id=row["id"],
            first_name=row["first_name"],
            last_name=row["last_name"],
            membership_type=row["membership_type"],
            road_name=row["road_name"],
            phone=row["phone"],
            email=row["email"],
            active=bool(row["active"])
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{member_id}/account")
@limiter.limit(READ_LIMIT)
async def get_member_account(request: Request, member_id: int):
    """Get specific member account details"""
    try:
        row = run_query(
            "SELECT * FROM vw_member_accounts WHERE id = %s", 
            (member_id,), 
            fetchone=True
        )
        if not row:
            raise HTTPException(status_code=404, detail="Member not found")
        
        return {
            "member_id": row["id"],
            "member_name": row["display_name"],
            "current_balance": float(row["current_balance"]),
            "credit_limit": float(row["credit_limit"]),
            "account_status": row["account_status"],
            "last_payment": row["last_payment"]
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@router.post("/{member_id}/payment")
@limiter.limit(TRANSACTION_LIMIT)
async def record_member_payment(
    request: Request,
    member_id: int,
    payment: MemberPayment,
):
    if payment.member_id != member_id:
        raise HTTPException(
            status_code=400,
            detail="member_id mismatch",
        )

    if payment.payment_amount <= 0:
        raise HTTPException(
            status_code=400,
            detail="Payment amount must be greater than zero",
        )

    try:
        with transaction() as (conn, cursor):
            # Lock this member account while the payment is processed
            cursor.execute(
                """
                SELECT
                    m.first_name,
                    m.last_name,
                    ma.current_balance
                FROM member m
                JOIN member_account ma
                    ON ma.member_id = m.id
                WHERE m.id = %s
                FOR UPDATE
                """,
                (member_id,),
            )

            member = cursor.fetchone()

            if not member:
                raise HTTPException(
                    status_code=404,
                    detail="Member account not found",
                )

            member_name = (
                f"{member['first_name']} "
                f"{member['last_name']}"
            )

            # Positive balance = member owes money
            # Negative balance = member has credit
            cursor.execute(
                """
                UPDATE member_account
                SET
                    current_balance =
                        current_balance - %s,
                    last_payment = NOW()
                WHERE member_id = %s
                RETURNING current_balance
                """,
                (
                    payment.payment_amount,
                    member_id,
                ),
            )

            updated = cursor.fetchone()

            if not updated:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to update member balance",
                )

            cursor.execute(
                """
                INSERT INTO member_payments (
                    member_id,
                    amount,
                    note,
                    ts
                )
                VALUES (%s, %s, %s, NOW())
                RETURNING id
                """,
                (
                    member_id,
                    payment.payment_amount,
                    payment.note
                    or (
                        f"Payment - "
                        f"${payment.payment_amount:.2f}"
                    ),
                ),
            )

            payment_row = cursor.fetchone()

            if not payment_row:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to record payment",
                )

        return {
            "success": True,
            "member_name": member_name,
            "member_id": member_id,
            "payment_id": payment_row["id"],
            "payment_amount": float(
                payment.payment_amount
            ),
            "new_balance": float(
                updated["current_balance"]
            ),
            "message": "Payment recorded",
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to record payment: {str(e)}",
        )
    
@router.post("")
@limiter.limit(WRITE_LIMIT)
async def create_member(request: Request, member: NewMember):
    """Create a new member and associated account atomically."""

    try:
        first_name = member.first_name
        last_name = member.last_name

        if member.name and not (first_name or last_name):
            name_parts = member.name.strip().split(None, 1)

            first_name = name_parts[0]
            last_name = (
                name_parts[1]
                if len(name_parts) > 1
                else ""
            )

        if not first_name:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Either 'name' or 'first_name' "
                    "is required"
                ),
            )

        with transaction() as (conn, cursor):
            cursor.execute(
                """
                INSERT INTO member (
                    first_name,
                    last_name,
                    membership_type,
                    road_name,
                    phone,
                    email,
                    active,
                    created_at
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    true,
                    NOW()
                )
                RETURNING id
                """,
                (
                    first_name,
                    last_name,
                    member.membership_type,
                    member.road_name,
                    member.phone,
                    member.email,
                ),
            )

            member_row = cursor.fetchone()

            if not member_row:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to create member",
                )

            member_id = member_row["id"]

            cursor.execute(
                """
                INSERT INTO member_account (
                    member_id,
                    current_balance,
                    credit_limit,
                    created_at
                )
                VALUES (
                    %s,
                    0.00,
                    %s,
                    NOW()
                )
                """,
                (
                    member_id,
                    member.initial_credit_limit,
                ),
            )

        return {
            "success": True,
            "member_id": member_id,
            "message": (
                f"Member {first_name} "
                f"{last_name} created successfully"
            ),
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create member: {str(e)}",
        )

@router.put("/{member_id}")
@limiter.limit(WRITE_LIMIT)
async def update_member(
    request: Request,
    member_id: int,
    member: NewMember,
):
    """Update member details and account settings atomically."""

    try:
        with transaction() as (conn, cursor):
            cursor.execute(
                """
                SELECT
                    m.id,
                    ma.member_id AS account_member_id
                FROM member m
                LEFT JOIN member_account ma
                    ON ma.member_id = m.id
                WHERE m.id = %s
                FOR UPDATE OF m
                """,
                (member_id,),
            )

            existing = cursor.fetchone()

            if not existing:
                raise HTTPException(
                    status_code=404,
                    detail="Member not found",
                )

            if existing["account_member_id"] is None:
                raise HTTPException(
                    status_code=404,
                    detail="Member account not found",
                )

            cursor.execute(
                """
                UPDATE member
                SET
                    first_name = %s,
                    last_name = %s,
                    membership_type = %s,
                    road_name = %s,
                    phone = %s,
                    email = %s,
                    updated_at = NOW()
                WHERE id = %s
                """,
                (
                    member.first_name,
                    member.last_name,
                    member.membership_type,
                    member.road_name,
                    member.phone,
                    member.email,
                    member_id,
                ),
            )

            cursor.execute(
                """
                UPDATE member_account
                SET credit_limit = %s
                WHERE member_id = %s
                """,
                (
                    member.initial_credit_limit,
                    member_id,
                ),
            )

        return {
            "success": True,
            "message": (
                f"Member {member.first_name} "
                f"{member.last_name} "
                "updated successfully"
            ),
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update member: {str(e)}",
        )

@router.patch("/{member_id}/status")
@limiter.limit(WRITE_LIMIT)
async def toggle_member_status(
    request: Request, 
    member_id: int, 
    active: bool = True
):
    """Activate or deactivate a member"""
    try:
        # Check if member exists
        existing = run_query("SELECT id FROM member WHERE id = %s", (member_id,), fetchone=True)
        if not existing:
            raise HTTPException(status_code=404, detail="Member not found")
        
        # Update member status
        run_query("UPDATE member SET active = %s, updated_at = NOW() WHERE id = %s", (active, member_id))
        
        status_text = "activated" if active else "deactivated"
        return {
            "success": True,
            "message": f"Member {status_text} successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update member status: {str(e)}")

@router.delete("/{member_id}")
@limiter.limit(DELETE_LIMIT)
async def delete_member(request: Request, member_id: int):
    """Delete a member and account atomically."""

    try:
        with transaction() as (conn, cursor):
            cursor.execute(
                """
                SELECT
                    m.first_name,
                    m.last_name,
                    ma.current_balance
                FROM member m
                LEFT JOIN member_account ma
                    ON ma.member_id = m.id
                WHERE m.id = %s
                FOR UPDATE OF m
                """,
                (member_id,),
            )

            existing = cursor.fetchone()

            if not existing:
                raise HTTPException(
                    status_code=404,
                    detail="Member not found",
                )

            member_name = (
                f"{existing['first_name']} "
                f"{existing['last_name']}"
            )

            current_balance = (
                existing["current_balance"]
                if existing["current_balance"] is not None
                else 0
            )

            if current_balance != 0:
                balance_description = (
                    f"owes ${float(current_balance):.2f}"
                    if current_balance > 0
                    else (
                        f"has a "
                        f"${abs(float(current_balance)):.2f} credit"
                    )
                )

                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Cannot delete member "
                        f"{member_name}: account "
                        f"{balance_description}"
                    ),
                )

            cursor.execute(
                """
                DELETE FROM member_account
                WHERE member_id = %s
                """,
                (member_id,),
            )

            cursor.execute(
                """
                DELETE FROM member
                WHERE id = %s
                RETURNING id
                """,
                (member_id,),
            )

            deleted = cursor.fetchone()

            if not deleted:
                raise HTTPException(
                    status_code=404,
                    detail="Member not found",
                )

        return {
            "success": True,
            "message": (
                f"Member {member_name} "
                "deleted successfully"
            ),
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete member: {str(e)}",
        )