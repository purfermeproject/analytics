-- Meta exports attribution settings such as "7-day click, 1-day view or 1-day engaged view" (46 chars)
ALTER TABLE ad_performance ALTER COLUMN attribution_window TYPE VARCHAR(200);
