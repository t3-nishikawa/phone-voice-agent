data "aws_cloudfront_cache_policy" "caching_disabled" {
  name = "Managed-CachingDisabled"
}

resource "aws_cloudfront_origin_request_policy" "relay" {
  name = local.name

  cookies_config {
    cookie_behavior = "none"
  }

  headers_config {
    header_behavior = "whitelist"
    headers {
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

resource "aws_cloudfront_vpc_origin" "relay" {
  vpc_origin_endpoint_config {
    name                   = "${local.name}-${var.lb_type}"
    arn                    = aws_lb.relay.arn
    http_port              = 80
    https_port             = 443
    origin_protocol_policy = "http-only"

    origin_ssl_protocols {
      items    = ["TLSv1.2"]
      quantity = 1
    }
  }

  depends_on = [
    aws_internet_gateway.verify,
    aws_lb_listener.relay,
  ]
}

resource "aws_cloudfront_distribution" "relay" {
  enabled             = true
  comment             = local.name
  wait_for_deployment = true

  origin {
    origin_id   = "relay"
    domain_name = aws_lb.relay.dns_name

    vpc_origin_config {
      vpc_origin_id = aws_cloudfront_vpc_origin.relay.id
    }

    custom_header {
      name  = "X-Origin-Secret"
      value = random_password.relay["ORIGIN_SECRET"].result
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
