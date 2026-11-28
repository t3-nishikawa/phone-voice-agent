resource "aws_s3_bucket" "artifacts" {
  bucket        = local.bucket
  force_destroy = true # holds only release tarballs that git archive can rebuild
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket                  = aws_s3_bucket.artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  rule {
    id     = "expire-releases"
    status = "Enabled"
    filter {
      prefix = "releases/"
    }
    expiration {
      days = 7
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# Values Terraform owns. infra/ops/stack.sh secrets writes the rest under the same paths.
resource "aws_ssm_parameter" "origin_secret" {
  name  = "${local.param_prefix}/relay/ORIGIN_SECRET"
  type  = "SecureString"
  value = random_password.origin_secret.result
}

resource "aws_ssm_parameter" "relay_public_url" {
  name  = "${local.param_prefix}/relay/RELAY_PUBLIC_URL"
  type  = "String"
  value = "https://${aws_cloudfront_distribution.relay.domain_name}"
}

resource "aws_ssm_parameter" "relay_bridge_url" {
  name  = "${local.param_prefix}/voice/RELAY_BRIDGE_URL"
  type  = "String"
  value = "wss://${aws_cloudfront_distribution.relay.domain_name}/bridge"
}
