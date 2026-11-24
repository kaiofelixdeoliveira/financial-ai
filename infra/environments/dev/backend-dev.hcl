# S3 backend configuration for the dev environment.
#
# After running `terraform apply` in infra/bootstrap/ for the first time,
# fill in the actual values from `terraform output`:
#
#   bucket      = <state_bucket_name output>
#   kms_key_id  = <kms_key_arn output>
#
# Then run:
#   terraform -chdir=infra/bootstrap init \
#     -backend-config=../environments/dev/backend-dev.hcl \
#     -migrate-state
#
# to move the bootstrap state from local into S3.

bucket       = "FILL_IN_AFTER_APPLY"  # state_bucket_name output
key          = "dev/bootstrap/terraform.tfstate"
region       = "FILL_IN_AFTER_APPLY"  # aws_region var used at apply time
encrypt      = true
kms_key_id   = "FILL_IN_AFTER_APPLY"  # kms_key_arn output
use_lockfile = true
