from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.models import Product, Shipment
from app.schemas.schemas import ProductOut, ReviewRequest, ShipmentCreate, ShipmentOut
from app.services import shipments

router = APIRouter()


@router.post("/shipments", response_model=ShipmentOut, status_code=201)
async def create_shipment(data: ShipmentCreate, db: AsyncSession = Depends(get_db)):
    shipment = await shipments.submit(data, db)
    await db.commit()
    return shipment


@router.get("/shipments", response_model=list[ShipmentOut])
async def list_shipments(
    status: Literal["approved", "review", "blocked", "rejected"] | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = select(Shipment).order_by(Shipment.created_at.desc(), Shipment.id)
    if status:
        query = query.where(Shipment.status == status)
    return (await db.scalars(query.limit(limit).offset(offset))).all()


@router.post("/shipments/{shipment_id}/review", response_model=ShipmentOut)
async def review_shipment(
    shipment_id: str, data: ReviewRequest, db: AsyncSession = Depends(get_db)
):
    # Row lock: two reviewers cannot decide the same shipment.
    shipment = await db.get(Shipment, shipment_id, with_for_update=True)
    if shipment is None:
        raise HTTPException(404, "Shipment not found")
    try:
        await shipments.review(shipment, data, db)
    except shipments.ReviewConflict as conflict:
        raise HTTPException(409, {
            "message": conflict.message,
            "findings": [f.model_dump() for f in conflict.findings],
        }) from conflict
    await db.commit()
    return shipment


@router.get("/products", response_model=list[ProductOut])
async def list_products(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = select(Product).order_by(Product.confirmed_at.desc(), Product.id)
    return (await db.scalars(query.limit(limit).offset(offset))).all()


@router.delete("/products/{product_id}", status_code=204)
async def revoke_product(product_id: str, db: AsyncSession = Depends(get_db)):
    """Withdraw a confirmation: the next shipment of this product is reviewed again."""
    product = await db.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "Product not found")
    await db.delete(product)
    await db.commit()
