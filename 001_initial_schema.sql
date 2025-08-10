-- GroupGrow MVP Database Schema
-- Migration 001: Initial Schema

-- Users table for both advertisers and earners
CREATE TABLE users (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username VARCHAR(255),
    first_name VARCHAR(255),
    last_name VARCHAR(255),
    user_type VARCHAR(20) NOT NULL CHECK (user_type IN ('advertiser', 'earner')),
    is_active BOOLEAN DEFAULT true,
    is_banned BOOLEAN DEFAULT false,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Coin packages for purchase
CREATE TABLE coin_packages (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    coins INTEGER NOT NULL,
    price_usd DECIMAL(10,2) NOT NULL,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Campaigns created by advertisers
CREATE TABLE campaigns (
    id BIGSERIAL PRIMARY KEY,
    advertiser_id BIGINT NOT NULL REFERENCES users(id),
    title VARCHAR(255) NOT NULL,
    description TEXT,
    telegram_group_id BIGINT NOT NULL,
    telegram_group_username VARCHAR(255),
    reward_per_join INTEGER NOT NULL, -- coins per successful join
    minimum_stay_days INTEGER DEFAULT 7,
    total_budget INTEGER NOT NULL, -- total coins allocated
    spent_budget INTEGER DEFAULT 0,
    max_participants INTEGER,
    current_participants INTEGER DEFAULT 0,
    status VARCHAR(20) DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'paused', 'completed', 'cancelled')),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Ledger-based transactions table (source of truth for coin balances)
CREATE TABLE transactions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    transaction_type VARCHAR(30) NOT NULL CHECK (transaction_type IN (
        'coin_purchase', 'campaign_spend', 'join_reward', 'withdrawal', 
        'refund', 'admin_adjustment', 'fraud_penalty'
    )),
    amount INTEGER NOT NULL, -- positive for credits, negative for debits
    reference_id BIGINT, -- references campaign_id, payment_id, etc.
    reference_type VARCHAR(30), -- 'campaign', 'payment', 'withdrawal', etc.
    description TEXT,
    status VARCHAR(20) DEFAULT 'completed' CHECK (status IN ('pending', 'completed', 'failed', 'cancelled')),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Payment records for coin purchases
CREATE TABLE payments (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    coin_package_id BIGINT NOT NULL REFERENCES coin_packages(id),
    payment_provider VARCHAR(20) NOT NULL CHECK (payment_provider IN ('stripe', 'paypal', 'coinbase')),
    provider_payment_id VARCHAR(255) UNIQUE,
    amount_usd DECIMAL(10,2) NOT NULL,
    coins_purchased INTEGER NOT NULL,
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'failed', 'refunded')),
    webhook_data JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Join tasks and verification
CREATE TABLE join_tasks (
    id BIGSERIAL PRIMARY KEY,
    campaign_id BIGINT NOT NULL REFERENCES campaigns(id),
    earner_id BIGINT NOT NULL REFERENCES users(id),
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'joined', 'verified', 'left', 'fraud')),
    joined_at TIMESTAMP WITH TIME ZONE,
    left_at TIMESTAMP WITH TIME ZONE,
    payout_eligible_at TIMESTAMP WITH TIME ZONE,
    payout_released_at TIMESTAMP WITH TIME ZONE,
    fraud_flags JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(campaign_id, earner_id)
);

-- Withdrawal requests
CREATE TABLE withdrawals (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    amount_coins INTEGER NOT NULL,
    amount_usd DECIMAL(10,2) NOT NULL,
    withdrawal_method VARCHAR(20) NOT NULL CHECK (withdrawal_method IN ('paypal', 'bank_transfer', 'crypto')),
    withdrawal_details JSONB NOT NULL, -- payment method details
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'completed', 'failed', 'cancelled')),
    processed_at TIMESTAMP WITH TIME ZONE,
    failure_reason TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Fraud detection logs
CREATE TABLE fraud_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    fraud_type VARCHAR(30) NOT NULL,
    description TEXT,
    severity VARCHAR(10) CHECK (severity IN ('low', 'medium', 'high')),
    data JSONB,
    action_taken VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Admin actions log
CREATE TABLE admin_actions (
    id BIGSERIAL PRIMARY KEY,
    admin_user_id BIGINT NOT NULL REFERENCES users(id),
    target_user_id BIGINT REFERENCES users(id),
    action_type VARCHAR(30) NOT NULL,
    description TEXT,
    data JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_users_telegram_id ON users(telegram_id);
CREATE INDEX idx_users_user_type ON users(user_type);
CREATE INDEX idx_campaigns_advertiser_id ON campaigns(advertiser_id);
CREATE INDEX idx_campaigns_status ON campaigns(status);
CREATE INDEX idx_transactions_user_id ON transactions(user_id);
CREATE INDEX idx_transactions_type ON transactions(transaction_type);
CREATE INDEX idx_transactions_created_at ON transactions(created_at);
CREATE INDEX idx_payments_user_id ON payments(user_id);
CREATE INDEX idx_payments_provider_payment_id ON payments(provider_payment_id);
CREATE INDEX idx_join_tasks_campaign_id ON join_tasks(campaign_id);
CREATE INDEX idx_join_tasks_earner_id ON join_tasks(earner_id);
CREATE INDEX idx_join_tasks_status ON join_tasks(status);
CREATE INDEX idx_withdrawals_user_id ON withdrawals(user_id);
CREATE INDEX idx_withdrawals_status ON withdrawals(status);
CREATE INDEX idx_fraud_logs_user_id ON fraud_logs(user_id);

-- Function to calculate user coin balance
CREATE OR REPLACE FUNCTION get_user_coin_balance(user_id_param BIGINT)
RETURNS INTEGER AS $$
BEGIN
    RETURN COALESCE(
        (SELECT SUM(amount) 
         FROM transactions 
         WHERE user_id = user_id_param 
         AND status = 'completed'), 
        0
    );
END;
$$ LANGUAGE plpgsql;

-- Trigger to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply updated_at triggers
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_campaigns_updated_at BEFORE UPDATE ON campaigns FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_payments_updated_at BEFORE UPDATE ON payments FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_join_tasks_updated_at BEFORE UPDATE ON join_tasks FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_withdrawals_updated_at BEFORE UPDATE ON withdrawals FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Insert default coin packages
INSERT INTO coin_packages (name, coins, price_usd) VALUES
('Starter Pack', 100, 9.99),
('Growth Pack', 500, 39.99),
('Pro Pack', 1000, 69.99),
('Enterprise Pack', 5000, 299.99);

