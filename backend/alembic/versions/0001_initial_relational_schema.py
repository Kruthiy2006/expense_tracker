"""initial relational schema

Revision ID: 0001
Revises: None
Create Date: 2026-11-27 15:42:40.342532
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'products',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('comparison_key', sa.String(length=120), nullable=False),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('base_unit', sa.Enum('GRAM', 'MILLILITER', 'EACH', name='productunit', native_enum=False, create_constraint=True), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_products')),
        sa.UniqueConstraint('comparison_key', name=op.f('uq_products_comparison_key')),
    )
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('city', sa.String(length=120), nullable=False),
        sa.Column('monthly_income', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('length(currency) = 3 AND currency = upper(currency)', name=op.f('ck_users_currency_format')),
        sa.CheckConstraint('monthly_income BETWEEN 0 AND 999999999999.99 AND monthly_income = round(monthly_income, 2)', name=op.f('ck_users_monthly_income_valid')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    )
    op.create_table(
        'ai_insights',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('insight_type', sa.String(length=80), nullable=False),
        sa.Column('severity', sa.String(length=40), nullable=False),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('potential_savings', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('action_payload_json', sa.JSON(none_as_null=True), nullable=True),
        sa.Column('is_dismissed', sa.Boolean(create_constraint=True, name='is_dismissed_bool'), server_default=sa.false(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('potential_savings BETWEEN 0 AND 999999999999.99 AND potential_savings = round(potential_savings, 2)', name=op.f('ck_ai_insights_potential_savings_valid')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_ai_insights_user_id_users'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_insights')),
    )
    op.create_index(op.f('ix_ai_insights_user_id_is_dismissed_created_at'), 'ai_insights', ['user_id', 'is_dismissed', 'created_at'], unique=False)
    op.create_table(
        'budget_allocations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('category', sa.String(length=80), nullable=False),
        sa.Column('allocated_amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('auto_calibrated_amount', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('weekly_cap_amount', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('allocated_amount BETWEEN 0 AND 999999999999.99 AND allocated_amount = round(allocated_amount, 2)', name=op.f('ck_budget_allocations_allocated_amount_valid')),
        sa.CheckConstraint('auto_calibrated_amount BETWEEN 0 AND 999999999999.99 AND auto_calibrated_amount = round(auto_calibrated_amount, 2)', name=op.f('ck_budget_allocations_auto_calibrated_amount_valid')),
        sa.CheckConstraint('weekly_cap_amount BETWEEN 0 AND 999999999999.99 AND weekly_cap_amount = round(weekly_cap_amount, 2)', name=op.f('ck_budget_allocations_weekly_cap_amount_valid')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_budget_allocations_user_id_users'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_budget_allocations')),
        sa.UniqueConstraint('user_id', 'category', name=op.f('uq_budget_allocations_user_id_category')),
    )
    op.create_table(
        'product_skus',
        sa.Column('sku_code', sa.String(length=80), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('item_name', sa.String(length=160), nullable=False),
        sa.Column('brand', sa.String(length=120), nullable=False),
        sa.Column('package_quantity', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.CheckConstraint('package_quantity > 0 AND package_quantity <= 999999999.999 AND package_quantity = round(package_quantity, 3)', name=op.f('ck_product_skus_package_quantity_valid')),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], name=op.f('fk_product_skus_product_id_products'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('sku_code', name=op.f('pk_product_skus')),
        sa.UniqueConstraint('sku_code', 'product_id', name=op.f('uq_product_skus_sku_code_product_id')),
    )
    op.create_index(op.f('ix_product_skus_product_id_brand_package_quantity'), 'product_skus', ['product_id', 'brand', 'package_quantity'], unique=False)
    op.create_table(
        'smart_cart_orders',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.Enum('DRAFT', 'APPROVED', name='smartcartstatus', native_enum=False, create_constraint=True), server_default='DRAFT', nullable=False),
        sa.Column('selected_platform', sa.String(length=80), nullable=True),
        sa.Column('total_amount', sa.Numeric(precision=14, scale=2), server_default='0', nullable=False),
        sa.Column('total_savings', sa.Numeric(precision=14, scale=2), server_default='0', nullable=False),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("(status = 'DRAFT' AND approved_at IS NULL) OR (status = 'APPROVED' AND approved_at IS NOT NULL)", name=op.f('ck_smart_cart_orders_approval_consistency')),
        sa.CheckConstraint('total_amount BETWEEN 0 AND 999999999999.99 AND total_amount = round(total_amount, 2)', name=op.f('ck_smart_cart_orders_total_amount_valid')),
        sa.CheckConstraint('total_savings BETWEEN 0 AND 999999999999.99 AND total_savings = round(total_savings, 2)', name=op.f('ck_smart_cart_orders_total_savings_valid')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_smart_cart_orders_user_id_users'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_smart_cart_orders')),
    )
    op.create_index(op.f('ix_smart_cart_orders_user_id_status_created_at'), 'smart_cart_orders', ['user_id', 'status', 'created_at'], unique=False)
    op.create_table(
        'transactions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('merchant', sa.String(length=160), nullable=False),
        sa.Column('platform', sa.String(length=80), nullable=True),
        sa.Column('category', sa.String(length=80), nullable=False),
        sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('transaction_type', sa.Enum('CONSUMPTION_EXPENSE', 'INVESTMENT_CONTRIBUTION', 'INCOME', name='transactiontype', native_enum=False, create_constraint=True), nullable=False),
        sa.Column('is_essential', sa.Boolean(create_constraint=True, name='is_essential_bool'), server_default=sa.false(), nullable=False),
        sa.Column('order_meal_slot', sa.String(length=40), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.CheckConstraint('amount BETWEEN 0 AND 999999999999.99 AND amount = round(amount, 2)', name=op.f('ck_transactions_amount_valid')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_transactions_user_id_users'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_transactions')),
    )
    op.create_index(op.f('ix_transactions_user_id_date'), 'transactions', ['user_id', 'date'], unique=False)
    op.create_table(
        'receipt_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('transaction_id', sa.Integer(), nullable=False),
        sa.Column('sku_code', sa.String(length=80), nullable=True),
        sa.Column('item_name', sa.String(length=160), nullable=False),
        sa.Column('brand', sa.String(length=120), nullable=True),
        sa.Column('category', sa.String(length=80), nullable=False),
        sa.Column('quantity', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column('unit', sa.String(length=40), nullable=False),
        sa.Column('unit_price', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('total_price', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.CheckConstraint('quantity > 0 AND quantity <= 999999999.999 AND quantity = round(quantity, 3)', name=op.f('ck_receipt_items_quantity_valid')),
        sa.CheckConstraint('total_price BETWEEN 0 AND 999999999999.99 AND total_price = round(total_price, 2)', name=op.f('ck_receipt_items_total_price_valid')),
        sa.CheckConstraint('unit_price BETWEEN 0 AND 999999999999.99 AND unit_price = round(unit_price, 2)', name=op.f('ck_receipt_items_unit_price_valid')),
        sa.ForeignKeyConstraint(['sku_code'], ['product_skus.sku_code'], name=op.f('fk_receipt_items_sku_code_product_skus'), ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['transaction_id'], ['transactions.id'], name=op.f('fk_receipt_items_transaction_id_transactions'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_receipt_items')),
    )
    op.create_index(op.f('ix_receipt_items_sku_code'), 'receipt_items', ['sku_code'], unique=False)
    op.create_index(op.f('ix_receipt_items_transaction_id'), 'receipt_items', ['transaction_id'], unique=False)
    op.create_table(
        'sku_cadence_profiles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('sku_code', sa.String(length=80), nullable=False),
        sa.Column('item_name', sa.String(length=160), nullable=False),
        sa.Column('median_interval_days', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('std_dev_days', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('last_purchased_date', sa.Date(), nullable=False),
        sa.Column('next_predicted_due_date', sa.Date(), nullable=False),
        sa.Column('confidence_score', sa.Numeric(precision=5, scale=4), nullable=False),
        sa.CheckConstraint('confidence_score BETWEEN 0 AND 1', name=op.f('ck_sku_cadence_profiles_confidence_valid')),
        sa.CheckConstraint('median_interval_days BETWEEN 0 AND 99999999.99', name=op.f('ck_sku_cadence_profiles_median_interval_valid')),
        sa.CheckConstraint('next_predicted_due_date >= last_purchased_date', name=op.f('ck_sku_cadence_profiles_dates_ordered')),
        sa.CheckConstraint('std_dev_days BETWEEN 0 AND 99999999.99', name=op.f('ck_sku_cadence_profiles_std_dev_valid')),
        sa.ForeignKeyConstraint(['sku_code'], ['product_skus.sku_code'], name=op.f('fk_sku_cadence_profiles_sku_code_product_skus'), ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_sku_cadence_profiles_user_id_users'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_sku_cadence_profiles')),
        sa.UniqueConstraint('user_id', 'sku_code', name=op.f('uq_sku_cadence_profiles_user_id_sku_code')),
    )
    op.create_index(op.f('ix_sku_cadence_profiles_sku_code'), 'sku_cadence_profiles', ['sku_code'], unique=False)
    op.create_index(op.f('ix_sku_cadence_profiles_user_id_next_predicted_due_date'), 'sku_cadence_profiles', ['user_id', 'next_predicted_due_date'], unique=False)
    op.create_table(
        'sku_catalog_prices',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sku_code', sa.String(length=80), nullable=False),
        sa.Column('item_name', sa.String(length=160), nullable=False),
        sa.Column('platform', sa.String(length=80), nullable=False),
        sa.Column('brand', sa.String(length=120), nullable=False),
        sa.Column('unit', sa.String(length=40), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('price', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('delivery_fee', sa.Numeric(precision=14, scale=2), server_default='0', nullable=False),
        sa.Column('in_stock', sa.Boolean(create_constraint=True, name='in_stock_bool'), server_default=sa.false(), nullable=False),
        sa.CheckConstraint('delivery_fee BETWEEN 0 AND 999999999999.99 AND delivery_fee = round(delivery_fee, 2)', name=op.f('ck_sku_catalog_prices_delivery_fee_valid')),
        sa.CheckConstraint('length(currency) = 3 AND currency = upper(currency)', name=op.f('ck_sku_catalog_prices_currency_format')),
        sa.CheckConstraint('price BETWEEN 0 AND 999999999999.99 AND price = round(price, 2)', name=op.f('ck_sku_catalog_prices_price_valid')),
        sa.ForeignKeyConstraint(['sku_code'], ['product_skus.sku_code'], name=op.f('fk_sku_catalog_prices_sku_code_product_skus'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_sku_catalog_prices')),
        sa.UniqueConstraint('sku_code', 'platform', 'currency', name=op.f('uq_sku_catalog_prices_sku_code_platform_currency')),
    )
    op.create_table(
        'smart_cart_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cart_id', sa.Integer(), nullable=False),
        sa.Column('sku_code', sa.String(length=80), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('item_name', sa.String(length=160), nullable=False),
        sa.Column('quantity', sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column('selected_price', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('alternative_sku_code', sa.String(length=80), nullable=True),
        sa.Column('alternative_brand', sa.String(length=120), nullable=True),
        sa.Column('alternative_price', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('is_included', sa.Boolean(create_constraint=True, name='is_included_bool'), server_default=sa.true(), nullable=False),
        sa.CheckConstraint('alternative_price BETWEEN 0 AND 999999999999.99 AND alternative_price = round(alternative_price, 2)', name=op.f('ck_smart_cart_items_alternative_price_valid')),
        sa.CheckConstraint('alternative_sku_code <> sku_code', name=op.f('ck_smart_cart_items_different_alternative_sku')),
        sa.CheckConstraint('quantity > 0 AND quantity <= 999999999.999 AND quantity = round(quantity, 3)', name=op.f('ck_smart_cart_items_quantity_valid')),
        sa.CheckConstraint('selected_price BETWEEN 0 AND 999999999999.99 AND selected_price = round(selected_price, 2)', name=op.f('ck_smart_cart_items_selected_price_valid')),
        sa.ForeignKeyConstraint(['alternative_sku_code', 'product_id'], ['product_skus.sku_code', 'product_skus.product_id'], name=op.f('fk_smart_cart_items_alternative_sku_code_product_id_product_skus'), ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['cart_id'], ['smart_cart_orders.id'], name=op.f('fk_smart_cart_items_cart_id_smart_cart_orders'), ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['sku_code', 'product_id'], ['product_skus.sku_code', 'product_skus.product_id'], name=op.f('fk_smart_cart_items_sku_code_product_id_product_skus'), ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_smart_cart_items')),
    )
    op.create_index(op.f('ix_smart_cart_items_alternative_sku_code'), 'smart_cart_items', ['alternative_sku_code'], unique=False)
    op.create_index(op.f('ix_smart_cart_items_cart_id'), 'smart_cart_items', ['cart_id'], unique=False)
    op.create_index(op.f('ix_smart_cart_items_sku_code'), 'smart_cart_items', ['sku_code'], unique=False)


def downgrade() -> None:
    op.drop_table('smart_cart_items')
    op.drop_table('sku_catalog_prices')
    op.drop_table('sku_cadence_profiles')
    op.drop_table('receipt_items')
    op.drop_table('transactions')
    op.drop_table('smart_cart_orders')
    op.drop_table('product_skus')
    op.drop_table('budget_allocations')
    op.drop_table('ai_insights')
    op.drop_table('users')
    op.drop_table('products')
