from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    BigInteger,
    Numeric,
    Text,
    UniqueConstraint,
    desc,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = ({"schema": "public"},)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    firebase_uid: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    email: Mapped[str | None] = mapped_column(Text, unique=True)
    is_guest: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Commodity(Base):
    __tablename__ = "commodities"
    __table_args__ = (
        CheckConstraint(
            "category IN ('pokok', 'protein', 'sayur', 'bumbu', 'pelengkap')",
            name="ck_commodities_category",
        ),
        CheckConstraint(
            "default_price_idr IS NULL OR default_price_idr > 0",
            name="ck_commodities_default_price_pos",
        ),
        {"schema": "public"},
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    siskaperbapo_name: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    market_unit: Mapped[str] = mapped_column(Text, nullable=False)
    min_buy_qty: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, server_default=text("1")
    )
    min_buy_unit: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'unit'")
    )
    allergen_tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    default_price_idr: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IngredientUnit(Base):
    __tablename__ = "ingredient_units"
    __table_args__ = (
        UniqueConstraint("commodity_id", "recipe_unit", name="uq_ingredient_units_pair"),
        CheckConstraint("market_unit_factor > 0", name="ck_ingredient_units_factor_pos"),
        {"schema": "public"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    commodity_id: Mapped[str] = mapped_column(
        Text, ForeignKey("public.commodities.id", ondelete="CASCADE"), nullable=False
    )
    recipe_unit: Mapped[str] = mapped_column(Text, nullable=False)
    market_unit_factor: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)


class DailyPrice(Base):
    __tablename__ = "daily_prices"
    __table_args__ = (
        UniqueConstraint(
            "commodity_id", "price_date", "region_slug", name="uq_daily_prices_key"
        ),
        CheckConstraint("price_idr > 0", name="ck_daily_prices_pos"),
        Index("idx_daily_prices_lookup", "commodity_id", "region_slug", desc("price_date")),
        {"schema": "public"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    commodity_id: Mapped[str] = mapped_column(
        Text, ForeignKey("public.commodities.id", ondelete="CASCADE"), nullable=False
    )
    price_date: Mapped[date] = mapped_column(Date, nullable=False)
    region_slug: Mapped[str] = mapped_column(Text, nullable=False)
    price_idr: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'kaggle_pihps'")
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PriceForecast(Base):
    __tablename__ = "price_forecasts"
    __table_args__ = (
        UniqueConstraint(
            "commodity_id",
            "region_slug",
            "forecast_date",
            "target_horizon_days",
            name="uq_price_forecasts_key",
        ),
        CheckConstraint("predicted_price_idr > 0", name="ck_price_forecasts_pos"),
        {"schema": "public"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    commodity_id: Mapped[str] = mapped_column(
        Text, ForeignKey("public.commodities.id", ondelete="CASCADE"), nullable=False
    )
    region_slug: Mapped[str] = mapped_column(Text, nullable=False)
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_horizon_days: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("7")
    )
    predicted_delta_pct: Mapped[Decimal] = mapped_column(Numeric(7, 4), nullable=False)
    predicted_price_idr: Mapped[int] = mapped_column(Integer, nullable=False)
    model_version: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class UserProfile(Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint("daily_budget_idr > 0", name="ck_user_profiles_budget_pos"),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    display_name: Mapped[str | None] = mapped_column(Text)
    daily_budget_idr: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("25000")
    )
    allergens: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    cooking_tools: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{rice_cooker}'::text[]")
    )
    region_slug: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'jatim_provinsi'")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ShoppingListItem(Base):
    __tablename__ = "shopping_list_items"
    __table_args__ = (
        CheckConstraint("estimated_cost_idr >= 0", name="ck_shopping_cost_nonneg"),
        Index("idx_shopping_list_user", "user_id", desc("created_at")),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.users.id", ondelete="CASCADE"),
        nullable=False,
    )
    recipe_title: Mapped[str] = mapped_column(Text, nullable=False)
    commodity_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("public.commodities.id", ondelete="SET NULL")
    )
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_cost_idr: Mapped[int] = mapped_column(Integer, nullable=False)
    is_in_fridge: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    is_checked_bought: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AiReport(Base):
    __tablename__ = "ai_reports"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('takaran_tidak_akurat', 'alergen_lolos', 'harga_tidak_wajar', "
            "'konten_tidak_pantas', 'lainnya')",
            name="ck_ai_reports_reason",
        ),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("public.users.id", ondelete="SET NULL")
    )
    recipe_title: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    recipe_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )