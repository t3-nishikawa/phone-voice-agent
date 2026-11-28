resource "random_password" "origin_secret" {
  length  = 48
  special = false
}

locals {
  # While the relay is stopped its old public IP may belong to someone else, so CloudFront
  # points at our own private bucket instead, which answers 403.
  stopped_origin = "${local.bucket}.s3.ap-northeast-1.amazonaws.com"
  origin_domain  = var.power == "on" ? data.aws_instance.relay[0].public_dns : local.stopped_origin
}

data "aws_cloudfront_cache_policy" "caching_disabled" {
  name = "Managed-CachingDisabled"
}

resource "aws_cloudfront_origin_request_policy" "relay" {
  name    = "${local.name}-relay"
  comment = "What the relay reads: bridge token, Twilio signature, WebSocket handshake, query string"

  cookies_config {
    cookie_behavior = "none"
  }

  headers_config {
    header_behavior = "whitelist"
    headers {
      # CloudFront strips Authorization from GET requests unless a policy names it, and the
      # bridge's WebSocket upgrade to /bridge is a GET carrying its Bearer token.
      items = [
        "Authorization",
        "X-Twilio-Signature",
        "Sec-WebSocket-Key",
        "Sec-WebSocket-Version",
        "Sec-WebSocket-Protocol",
        "Sec-WebSocket-Extensions",
      ]
    }
  }

  query_strings_config {
    query_string_behavior = "all"
  }
}

resource "aws_cloudfront_distribution" "relay" {
  enabled     = true
  comment     = "phone-voice-agent relay"
  price_class = "PriceClass_200"
  # infra/ops/stack.sh up waits for the deployment; down does not need to.
  wait_for_deployment = false

  origin {
    origin_id   = "relay"
    domain_name = local.origin_domain

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60
    }

    custom_header {
      name  = "X-Origin-Secret"
      value = random_password.origin_secret.result
    }
  }

  default_cache_behavior {
    target_origin_id         = "relay"
    viewer_protocol_policy   = "https-only"
    allowed_methods          = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = data.aws_cloudfront_cache_policy.caching_disabled.id
    origin_request_policy_id = aws_cloudfront_origin_request_policy.relay.id
    compress                 = false
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }
}
