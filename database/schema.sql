-- SQLite schema generated from Alembic revisions 0001 through 0003.
-- Apply to an empty SQLite database. Runtime connections also enable foreign keys.

PRAGMA foreign_keys=ON;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001

CREATE TABLE products (
    id INTEGER NOT NULL,
    comparison_key VARCHAR(120) NOT NULL,
    name VARCHAR(160) NOT NULL,
    base_unit VARCHAR(10) NOT NULL,
    CONSTRAINT pk_products PRIMARY KEY (id),
    CONSTRAINT uq_products_comparison_key UNIQUE (comparison_key),
    CONSTRAINT ck_products_productunit CHECK (base_unit IN ('GRAM', 'MILLILITER', 'EACH'))
);

CREATE TABLE users (
    id INTEGER NOT NULL,
    name VARCHAR(120) NOT NULL,
    city VARCHAR(120) NOT NULL,
    monthly_income NUMERIC(14, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_users PRIMARY KEY (id),
    CONSTRAINT ck_users_currency_format CHECK (length(currency) = 3 AND currency = upper(currency)),
    CONSTRAINT ck_users_monthly_income_valid CHECK (monthly_income BETWEEN 0 AND 999999999999.99 AND monthly_income = round(monthly_income, 2))
);

CREATE TABLE ai_insights (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    insight_type VARCHAR(80) NOT NULL,
    severity VARCHAR(40) NOT NULL,
    title VARCHAR(160) NOT NULL,
    description TEXT NOT NULL,
    potential_savings NUMERIC(14, 2),
    action_payload_json JSON,
    is_dismissed BOOLEAN DEFAULT 0 NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_ai_insights PRIMARY KEY (id),
    CONSTRAINT ck_ai_insights_potential_savings_valid CHECK (potential_savings BETWEEN 0 AND 999999999999.99 AND potential_savings = round(potential_savings, 2)),
    CONSTRAINT fk_ai_insights_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_ai_insights_is_dismissed_bool CHECK (is_dismissed IN (0, 1))
);

CREATE INDEX ix_ai_insights_user_id_is_dismissed_created_at ON ai_insights (user_id, is_dismissed, created_at);

CREATE TABLE budget_allocations (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    category VARCHAR(80) NOT NULL,
    allocated_amount NUMERIC(14, 2) NOT NULL,
    auto_calibrated_amount NUMERIC(14, 2),
    weekly_cap_amount NUMERIC(14, 2),
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_budget_allocations PRIMARY KEY (id),
    CONSTRAINT ck_budget_allocations_allocated_amount_valid CHECK (allocated_amount BETWEEN 0 AND 999999999999.99 AND allocated_amount = round(allocated_amount, 2)),
    CONSTRAINT ck_budget_allocations_auto_calibrated_amount_valid CHECK (auto_calibrated_amount BETWEEN 0 AND 999999999999.99 AND auto_calibrated_amount = round(auto_calibrated_amount, 2)),
    CONSTRAINT ck_budget_allocations_weekly_cap_amount_valid CHECK (weekly_cap_amount BETWEEN 0 AND 999999999999.99 AND weekly_cap_amount = round(weekly_cap_amount, 2)),
    CONSTRAINT fk_budget_allocations_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT uq_budget_allocations_user_id_category UNIQUE (user_id, category)
);

CREATE TABLE product_skus (
    sku_code VARCHAR(80) NOT NULL,
    product_id INTEGER NOT NULL,
    item_name VARCHAR(160) NOT NULL,
    brand VARCHAR(120) NOT NULL,
    package_quantity NUMERIC(12, 3) NOT NULL,
    CONSTRAINT pk_product_skus PRIMARY KEY (sku_code),
    CONSTRAINT ck_product_skus_package_quantity_valid CHECK (package_quantity > 0 AND package_quantity <= 999999999.999 AND package_quantity = round(package_quantity, 3)),
    CONSTRAINT fk_product_skus_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE RESTRICT,
    CONSTRAINT uq_product_skus_sku_code_product_id UNIQUE (sku_code, product_id)
);

CREATE INDEX ix_product_skus_product_id_brand_package_quantity ON product_skus (product_id, brand, package_quantity);

CREATE TABLE smart_cart_orders (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    status VARCHAR(8) DEFAULT 'DRAFT' NOT NULL,
    selected_platform VARCHAR(80),
    total_amount NUMERIC(14, 2) DEFAULT '0' NOT NULL,
    total_savings NUMERIC(14, 2) DEFAULT '0' NOT NULL,
    approved_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_smart_cart_orders PRIMARY KEY (id),
    CONSTRAINT ck_smart_cart_orders_approval_consistency CHECK ((status = 'DRAFT' AND approved_at IS NULL) OR (status = 'APPROVED' AND approved_at IS NOT NULL)),
    CONSTRAINT ck_smart_cart_orders_total_amount_valid CHECK (total_amount BETWEEN 0 AND 999999999999.99 AND total_amount = round(total_amount, 2)),
    CONSTRAINT ck_smart_cart_orders_total_savings_valid CHECK (total_savings BETWEEN 0 AND 999999999999.99 AND total_savings = round(total_savings, 2)),
    CONSTRAINT fk_smart_cart_orders_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_smart_cart_orders_smartcartstatus CHECK (status IN ('DRAFT', 'APPROVED'))
);

CREATE INDEX ix_smart_cart_orders_user_id_status_created_at ON smart_cart_orders (user_id, status, created_at);

CREATE TABLE transactions (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    date DATE NOT NULL,
    merchant VARCHAR(160) NOT NULL,
    platform VARCHAR(80),
    category VARCHAR(80) NOT NULL,
    amount NUMERIC(14, 2) NOT NULL,
    transaction_type VARCHAR(23) NOT NULL,
    is_essential BOOLEAN DEFAULT 0 NOT NULL,
    order_meal_slot VARCHAR(40),
    notes TEXT,
    CONSTRAINT pk_transactions PRIMARY KEY (id),
    CONSTRAINT ck_transactions_amount_valid CHECK (amount BETWEEN 0 AND 999999999999.99 AND amount = round(amount, 2)),
    CONSTRAINT fk_transactions_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_transactions_transactiontype CHECK (transaction_type IN ('CONSUMPTION_EXPENSE', 'INVESTMENT_CONTRIBUTION', 'INCOME')),
    CONSTRAINT ck_transactions_is_essential_bool CHECK (is_essential IN (0, 1))
);

CREATE INDEX ix_transactions_user_id_date ON transactions (user_id, date);

CREATE TABLE receipt_items (
    id INTEGER NOT NULL,
    transaction_id INTEGER NOT NULL,
    sku_code VARCHAR(80),
    item_name VARCHAR(160) NOT NULL,
    brand VARCHAR(120),
    category VARCHAR(80) NOT NULL,
    quantity NUMERIC(12, 3) NOT NULL,
    unit VARCHAR(40) NOT NULL,
    unit_price NUMERIC(14, 2) NOT NULL,
    total_price NUMERIC(14, 2) NOT NULL,
    CONSTRAINT pk_receipt_items PRIMARY KEY (id),
    CONSTRAINT ck_receipt_items_quantity_valid CHECK (quantity > 0 AND quantity <= 999999999.999 AND quantity = round(quantity, 3)),
    CONSTRAINT ck_receipt_items_total_price_valid CHECK (total_price BETWEEN 0 AND 999999999999.99 AND total_price = round(total_price, 2)),
    CONSTRAINT ck_receipt_items_unit_price_valid CHECK (unit_price BETWEEN 0 AND 999999999999.99 AND unit_price = round(unit_price, 2)),
    CONSTRAINT fk_receipt_items_sku_code_product_skus FOREIGN KEY(sku_code) REFERENCES product_skus (sku_code) ON DELETE RESTRICT,
    CONSTRAINT fk_receipt_items_transaction_id_transactions FOREIGN KEY(transaction_id) REFERENCES transactions (id) ON DELETE RESTRICT
);

CREATE INDEX ix_receipt_items_sku_code ON receipt_items (sku_code);

CREATE INDEX ix_receipt_items_transaction_id ON receipt_items (transaction_id);

CREATE TABLE sku_cadence_profiles (
    id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    sku_code VARCHAR(80) NOT NULL,
    item_name VARCHAR(160) NOT NULL,
    median_interval_days NUMERIC(10, 2) NOT NULL,
    std_dev_days NUMERIC(10, 2) NOT NULL,
    last_purchased_date DATE NOT NULL,
    next_predicted_due_date DATE NOT NULL,
    confidence_score NUMERIC(5, 4) NOT NULL,
    CONSTRAINT pk_sku_cadence_profiles PRIMARY KEY (id),
    CONSTRAINT ck_sku_cadence_profiles_confidence_valid CHECK (confidence_score BETWEEN 0 AND 1),
    CONSTRAINT ck_sku_cadence_profiles_median_interval_valid CHECK (median_interval_days BETWEEN 0 AND 99999999.99),
    CONSTRAINT ck_sku_cadence_profiles_dates_ordered CHECK (next_predicted_due_date >= last_purchased_date),
    CONSTRAINT ck_sku_cadence_profiles_std_dev_valid CHECK (std_dev_days BETWEEN 0 AND 99999999.99),
    CONSTRAINT fk_sku_cadence_profiles_sku_code_product_skus FOREIGN KEY(sku_code) REFERENCES product_skus (sku_code) ON DELETE RESTRICT,
    CONSTRAINT fk_sku_cadence_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT uq_sku_cadence_profiles_user_id_sku_code UNIQUE (user_id, sku_code)
);

CREATE INDEX ix_sku_cadence_profiles_sku_code ON sku_cadence_profiles (sku_code);

CREATE INDEX ix_sku_cadence_profiles_user_id_next_predicted_due_date ON sku_cadence_profiles (user_id, next_predicted_due_date);

CREATE TABLE sku_catalog_prices (
    id INTEGER NOT NULL,
    sku_code VARCHAR(80) NOT NULL,
    item_name VARCHAR(160) NOT NULL,
    platform VARCHAR(80) NOT NULL,
    brand VARCHAR(120) NOT NULL,
    unit VARCHAR(40) NOT NULL,
    currency VARCHAR(3) NOT NULL,
    price NUMERIC(14, 2) NOT NULL,
    delivery_fee NUMERIC(14, 2) DEFAULT '0' NOT NULL,
    in_stock BOOLEAN DEFAULT 0 NOT NULL,
    CONSTRAINT pk_sku_catalog_prices PRIMARY KEY (id),
    CONSTRAINT ck_sku_catalog_prices_delivery_fee_valid CHECK (delivery_fee BETWEEN 0 AND 999999999999.99 AND delivery_fee = round(delivery_fee, 2)),
    CONSTRAINT ck_sku_catalog_prices_currency_format CHECK (length(currency) = 3 AND currency = upper(currency)),
    CONSTRAINT ck_sku_catalog_prices_price_valid CHECK (price BETWEEN 0 AND 999999999999.99 AND price = round(price, 2)),
    CONSTRAINT fk_sku_catalog_prices_sku_code_product_skus FOREIGN KEY(sku_code) REFERENCES product_skus (sku_code) ON DELETE RESTRICT,
    CONSTRAINT uq_sku_catalog_prices_sku_code_platform_currency UNIQUE (sku_code, platform, currency),
    CONSTRAINT ck_sku_catalog_prices_in_stock_bool CHECK (in_stock IN (0, 1))
);

CREATE TABLE smart_cart_items (
    id INTEGER NOT NULL,
    cart_id INTEGER NOT NULL,
    sku_code VARCHAR(80) NOT NULL,
    product_id INTEGER NOT NULL,
    item_name VARCHAR(160) NOT NULL,
    quantity NUMERIC(12, 3) NOT NULL,
    selected_price NUMERIC(14, 2) NOT NULL,
    alternative_sku_code VARCHAR(80),
    alternative_brand VARCHAR(120),
    alternative_price NUMERIC(14, 2),
    is_included BOOLEAN DEFAULT 1 NOT NULL,
    CONSTRAINT pk_smart_cart_items PRIMARY KEY (id),
    CONSTRAINT ck_smart_cart_items_alternative_price_valid CHECK (alternative_price BETWEEN 0 AND 999999999999.99 AND alternative_price = round(alternative_price, 2)),
    CONSTRAINT ck_smart_cart_items_different_alternative_sku CHECK (alternative_sku_code <> sku_code),
    CONSTRAINT ck_smart_cart_items_quantity_valid CHECK (quantity > 0 AND quantity <= 999999999.999 AND quantity = round(quantity, 3)),
    CONSTRAINT ck_smart_cart_items_selected_price_valid CHECK (selected_price BETWEEN 0 AND 999999999999.99 AND selected_price = round(selected_price, 2)),
    CONSTRAINT fk_smart_cart_items_alternative_sku_code_product_id_product_skus FOREIGN KEY(alternative_sku_code, product_id) REFERENCES product_skus (sku_code, product_id) ON DELETE RESTRICT,
    CONSTRAINT fk_smart_cart_items_cart_id_smart_cart_orders FOREIGN KEY(cart_id) REFERENCES smart_cart_orders (id) ON DELETE RESTRICT,
    CONSTRAINT fk_smart_cart_items_sku_code_product_id_product_skus FOREIGN KEY(sku_code, product_id) REFERENCES product_skus (sku_code, product_id) ON DELETE RESTRICT,
    CONSTRAINT ck_smart_cart_items_is_included_bool CHECK (is_included IN (0, 1))
);

CREATE INDEX ix_smart_cart_items_alternative_sku_code ON smart_cart_items (alternative_sku_code);

CREATE INDEX ix_smart_cart_items_cart_id ON smart_cart_items (cart_id);

CREATE INDEX ix_smart_cart_items_sku_code ON smart_cart_items (sku_code);

INSERT INTO alembic_version (version_num) VALUES ('0001') RETURNING version_num;

-- Running upgrade 0001 -> 0002

ALTER TABLE smart_cart_items ADD COLUMN use_best_equivalent BOOLEAN DEFAULT 1 NOT NULL;

CREATE TABLE smart_cart_approvals (
    cart_id INTEGER NOT NULL,
    transaction_id INTEGER NOT NULL,
    invoice JSON NOT NULL,
    CONSTRAINT pk_smart_cart_approvals PRIMARY KEY (cart_id),
    CONSTRAINT uq_smart_cart_approvals_transaction_id UNIQUE (transaction_id),
    CONSTRAINT fk_smart_cart_approvals_cart_id_smart_cart_orders FOREIGN KEY(cart_id) REFERENCES smart_cart_orders (id) ON DELETE RESTRICT,
    CONSTRAINT fk_smart_cart_approvals_transaction_id_transactions FOREIGN KEY(transaction_id) REFERENCES transactions (id) ON DELETE RESTRICT
);

UPDATE alembic_version SET version_num='0002' WHERE alembic_version.version_num = '0001';

-- Running upgrade 0002 -> 0003

ALTER TABLE ai_insights ADD COLUMN condition_key VARCHAR(200);

ALTER TABLE ai_insights ADD COLUMN calculation TEXT;

ALTER TABLE ai_insights ADD COLUMN resolved_at DATETIME;

ALTER TABLE ai_insights ADD COLUMN applied_at DATETIME;

CREATE UNIQUE INDEX uq_ai_insights_user_condition ON ai_insights (user_id, condition_key);

UPDATE alembic_version SET version_num='0003' WHERE alembic_version.version_num = '0002';
