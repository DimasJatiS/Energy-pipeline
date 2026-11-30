-- =============================================================================
-- One-time Snowflake setup (run in a worksheet as ACCOUNTADMIN on your trial).
-- Replace the three <PLACEHOLDERS> first. Safe to re-run (IF NOT EXISTS).
--   <BUCKET>              your S3 bucket name, e.g. dimas-energy-raw
--   <AWS_ACCOUNT_ID>      12-digit AWS account id
--   <RSA_PUBLIC_KEY>      body of rsa_key.pub (no BEGIN/END lines)
-- =============================================================================
use role accountadmin;

-- 1. Compute: smallest warehouse, suspends after 60s idle -> trial credits last.
create warehouse if not exists energy_wh
  warehouse_size = xsmall auto_suspend = 60 auto_resume = true initially_suspended = true;

-- Hard spend cap: suspend the warehouse before the trial credits are gone.
create resource monitor if not exists energy_rm with credit_quota = 20
  triggers on 75 percent do notify
           on 100 percent do suspend;
alter warehouse energy_wh set resource_monitor = energy_rm;

-- 2. Storage: RAW (landing, written by loader) and ANALYTICS (written by dbt).
create database if not exists energy_db;
create schema if not exists energy_db.raw;
create schema if not exists energy_db.analytics;

-- 3. Least-privilege role + service user (key-pair auth, no password).
create role if not exists energy_pipeline_role;
grant usage on warehouse energy_wh to role energy_pipeline_role;
grant usage on database energy_db to role energy_pipeline_role;
grant usage, create table, create view, create stage, create file format
  on schema energy_db.raw to role energy_pipeline_role;
grant usage, create table, create view on schema energy_db.analytics to role energy_pipeline_role;
grant role energy_pipeline_role to role sysadmin;

create user if not exists energy_pipeline_svc
  type = service
  default_role = energy_pipeline_role
  default_warehouse = energy_wh
  rsa_public_key = '<RSA_PUBLIC_KEY>';
grant role energy_pipeline_role to user energy_pipeline_svc;

-- 4. S3 access via storage integration (no AWS keys stored in Snowflake).
create storage integration if not exists s3_energy_raw
  type = external_stage
  storage_provider = 's3'
  enabled = true
  storage_aws_role_arn = 'arn:aws:iam::<AWS_ACCOUNT_ID>:role/snowflake-energy-raw-reader'
  storage_allowed_locations = ('s3://<BUCKET>/raw/');

-- Copy STORAGE_AWS_IAM_USER_ARN and STORAGE_AWS_EXTERNAL_ID from this output
-- into infra/aws/snowflake-trust-policy.json, then update the IAM role.
desc integration s3_energy_raw;

grant usage on integration s3_energy_raw to role energy_pipeline_role;

-- 5. File format + external stage, owned by the pipeline role.
use role energy_pipeline_role;
use warehouse energy_wh;
use schema energy_db.raw;
create file format if not exists ndjson_format type = json strip_outer_array = false;
create stage if not exists s3_raw_stage
  url = 's3://<BUCKET>/raw/'
  storage_integration = s3_energy_raw
  file_format = ndjson_format;

-- 4b/5b. Backblaze B2 instead of AWS S3: skip sections 4 and 5 above and run this.
-- s3compat stages don't support storage integrations, so use a separate
-- READ-ONLY B2 application key here (not the pipeline's write key).
-- use role energy_pipeline_role; use warehouse energy_wh; use schema energy_db.raw;
-- create file format if not exists ndjson_format type = json strip_outer_array = false;
-- create stage if not exists s3_raw_stage
--   url = 's3compat://<BUCKET>/raw/'
--   endpoint = 's3.<B2_REGION>.backblazeb2.com'
--   credentials = (aws_key_id = '<B2_READ_KEY_ID>' aws_secret_key = '<B2_READ_APP_KEY>')
--   file_format = ndjson_format;

-- 6. Smoke test: should list the files written by the ingestion step.
list @s3_raw_stage/ember/;
