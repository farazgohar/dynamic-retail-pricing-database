-- 03_auto_deals.sql  (run in pgAdmin as the postgres user on retail_pricing)
-- 1) apply_flash_sale: creating a deal checks the floor, but the price changes only when the deal is live.
CREATE OR REPLACE PROCEDURE apply_flash_sale(
  p_product_id INT, p_discount NUMERIC, p_start TIMESTAMP, p_end TIMESTAMP)
LANGUAGE plpgsql AS $$
DECLARE
  v_base NUMERIC; v_cost NUMERIC; v_margin NUMERIC; v_new NUMERIC;
BEGIN
  SELECT base_price, cost_price, min_margin_pct INTO v_base, v_cost, v_margin
  FROM products WHERE product_id = p_product_id;
  IF v_base IS NULL THEN
    RAISE EXCEPTION 'Product % not found', p_product_id;
  END IF;

  v_new := ROUND(v_base * (1 - p_discount / 100), 2);
  IF v_new < ROUND(v_cost * (1 + v_margin / 100), 2) THEN
    RAISE EXCEPTION 'Price cannot go below the floor (cost price plus minimum margin).'
      USING ERRCODE = '45000';
  END IF;

  INSERT INTO flash_sales (product_id, discount_pct, start_time, end_time)
  VALUES (p_product_id, p_discount, p_start, p_end);

  -- If the deal is already live, apply the price now. Future deals wait for refresh_flash_prices().
  IF LOCALTIMESTAMP BETWEEN p_start AND p_end THEN
    UPDATE products SET current_price = v_new WHERE product_id = p_product_id;
  END IF;
END;
$$;

-- 2) refresh_flash_prices: run every minute by jobs/refresh_deals.py
CREATE OR REPLACE PROCEDURE refresh_flash_prices()
LANGUAGE plpgsql AS $$
BEGIN
  -- a) Restore the base price where the last sale has ended and no sale is live now.
  UPDATE products p
  SET current_price = p.base_price
  FROM (
    SELECT DISTINCT ON (product_id) product_id, discount_pct
    FROM flash_sales
    WHERE end_time <= LOCALTIMESTAMP
    ORDER BY product_id, end_time DESC
  ) f
  WHERE p.product_id = f.product_id
    AND p.current_price = ROUND(p.base_price * (1 - f.discount_pct / 100), 2)
    AND NOT EXISTS (
      SELECT 1 FROM flash_sales x
      WHERE x.product_id = p.product_id AND LOCALTIMESTAMP BETWEEN x.start_time AND x.end_time);

  -- b) Apply the discount where a sale is live and the price is not set yet.
  UPDATE products p
  SET current_price = ROUND(p.base_price * (1 - f.discount_pct / 100), 2)
  FROM flash_sales f
  WHERE f.product_id = p.product_id
    AND LOCALTIMESTAMP BETWEEN f.start_time AND f.end_time
    AND p.current_price <> ROUND(p.base_price * (1 - f.discount_pct / 100), 2)
    AND ROUND(p.base_price * (1 - f.discount_pct / 100), 2) >= ROUND(p.cost_price * (1 + p.min_margin_pct / 100), 2);
END;
$$;

-- Test it once:
CALL refresh_flash_prices();
