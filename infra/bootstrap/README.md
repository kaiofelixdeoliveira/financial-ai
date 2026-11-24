# Bootstrap — S3 State Bucket & OIDC Provider

One-time manual bootstrap that provisions the prerequisites for all other Terraform modules:

1. **S3 state bucket** — versioned, encrypted with a KMS CMK, fully private
2. **GitHub Actions OIDC Identity Provider** — enables keyless AWS authentication

This module is applied **once per environment** using AWS SSO temporary credentials. After the first apply, the bootstrap state itself is migrated into the bucket it created. All subsequent infrastructure changes go through the CI/CD pipeline (Story 6.7/6.8).

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Terraform >= 1.10 | `terraform -version` to verify |
| AWS CLI v2 | `aws --version` |
| AWS SSO configured | `aws configure sso` or existing SSO profile |
| Permissions | Must have admin-level permissions in the target account |

---

## Step-by-step: First Apply (dev)

### 1. Authenticate with AWS SSO

```bash
aws sso login --profile <your-sso-profile>
export AWS_PROFILE=<your-sso-profile>
```

Verify the correct account is active:

```bash
aws sts get-caller-identity
```

### 2. Initialise Terraform (local backend for first apply)

```bash
terraform -chdir=infra/bootstrap init
```

Terraform will use a local state file (`terraform.tfstate`) for this first apply.

### 3. Apply

```bash
terraform -chdir=infra/bootstrap apply \
  -var="environment=dev" \
  -var="aws_region=us-east-1"
```

Review the plan. It should show **8 resources to add**:
- `aws_kms_key.terraform_state`
- `aws_kms_alias.terraform_state`
- `aws_s3_bucket.terraform_state`
- `aws_s3_bucket_versioning.terraform_state`
- `aws_s3_bucket_server_side_encryption_configuration.terraform_state`
- `aws_s3_bucket_public_access_block.terraform_state`
- `aws_s3_bucket_lifecycle_configuration.terraform_state`
- `aws_iam_openid_connect_provider.github_actions`

Type `yes` to confirm.

### 4. Capture outputs

```bash
terraform -chdir=infra/bootstrap output -json
```

Note the values of `state_bucket_name`, `kms_key_arn`, and `oidc_provider_arn`.

### 5. Update the backend HCL file

Edit `infra/environments/dev/backend-dev.hcl` and replace **all three** `FILL_IN_AFTER_APPLY` placeholders:

```hcl
bucket      = "<state_bucket_name output>"
region      = "<aws_region you used at apply time, e.g. us-east-1>"
kms_key_id  = "<kms_key_arn output>"
```

### 6. Migrate state to S3

```bash
terraform -chdir=infra/bootstrap init \
  -backend-config=../environments/dev/backend-dev.hcl \
  -migrate-state
```

Type `yes` when prompted to copy existing state. Terraform will upload the local state to S3. Verify the local `terraform.tfstate` is no longer used (delete it or leave it — it is ignored after migration).

### 7. Verify migration

```bash
terraform -chdir=infra/bootstrap plan \
  -backend-config=../environments/dev/backend-dev.hcl \
  -var="environment=dev" \
  -var="aws_region=us-east-1"
```

Expected: `No changes. Your infrastructure matches the configuration.`

---

## Step-by-step: First Apply (prod)

Repeat the same steps as dev, substituting:
- `-var="environment=prod"`
- `-backend-config=../environments/prod/backend-prod.hcl`
- Update `infra/environments/prod/backend-prod.hcl` with the prod bucket and KMS ARN

---

## Post-bootstrap Verification

```bash
# Verify OIDC provider exists
aws iam list-open-id-connect-providers

# Verify bucket settings
aws s3api get-bucket-versioning --bucket <bucket-name>
aws s3api get-bucket-encryption --bucket <bucket-name>
aws s3api get-public-access-block --bucket <bucket-name>
```

---

## Next Step: Story 6.2

After bootstrap completes for both environments, proceed to `infra/modules/iam/` (Story 6.2) to create the three IAM roles using the `oidc_provider_arn` output from this module.

---

## Important Notes

- **Never run `terraform destroy`** on the bootstrap module in production — it would delete the state bucket containing all infrastructure state.
- The state bucket has `prevent_destroy = true` in the Terraform lifecycle block, making accidental destruction via `terraform destroy` impossible without first editing the code.
- If you need to recover a previous state version: `aws s3api list-object-versions --bucket <bucket> --prefix <key>` then `aws s3api get-object --bucket <bucket> --key <key> --version-id <id> terraform.tfstate.recovered`
